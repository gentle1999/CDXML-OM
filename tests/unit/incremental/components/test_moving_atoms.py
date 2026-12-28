"""Atom labels, bond contacts and movement use one committed page graph."""

from __future__ import annotations

from collections import Counter

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Atom, Canvas
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.engine.solver import Solver
from cdxml_om.layout.scene.store import Scene


def _scene(opened, count=2):
    board = Canvas(unit="pt")
    group = board.add_page(width=720, height=310).group(at=(85, 64))
    molecule = group.molecule(at=(12, 20))
    atoms = []
    for i in range(count):
        current = molecule.atom(
            "O" if i % 2 == 0 else "Cl",
            at=(25 + i * 40, 35 + i % 3 * 9),
            align=("right", "center", "left")[i % 3],
        )
        if atoms:
            molecule.bond(atoms[-1], current)
        atoms.append(current)
    if opened:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        atoms = list(board.find(Atom))
    board.to_svg()
    return board, atoms


def _check(board):
    current = board.layout()
    assert not current.to_document().validate().errors
    image = svg_without_cdxml_ids(current.to_svg())
    assert image == svg_without_cdxml_ids(board.rebuild().to_svg())
    assert image == svg_without_cdxml_ids(Canvas.from_document(current.to_document()).to_svg())
    return image


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("gesture", ["still", "translate", "turn", "scale"])
def test_substituted_glyphs_and_connected_motion_publish_each_slot_once(
    opened, gesture, monkeypatch
):
    board, atoms = _scene(opened, 12)
    molecule = atoms[0].molecule
    keys = [board.object_id(a) for a in atoms]
    previous = board.to_document()
    captions = [previous.get(key).texts[0].id for key in keys]
    writes, calls, endpoints = Counter(), Counter(), Counter()
    publish, solve, resolve = Scene.publish, Solver._publish, Network._edge

    def watch(scene, owner, slot, rule, undo):
        if scene.get(owner, slot) != rule:
            writes[owner, slot] += 1
        return publish(scene, owner, slot, rule, undo)

    def record(*args, **kwargs):
        calls["publish"] += 1
        return solve(*args, **kwargs)

    def project(graph, bond, begin, end):
        endpoints[bond] += 1
        return resolve(graph, bond, begin, end)

    with monkeypatch.context() as hooks, board.transaction() as tx:
        hooks.setattr(Scene, "publish", watch)
        hooks.setattr(Solver, "_publish", record)
        hooks.setattr(Network, "_edge", project)
        if gesture == "turn":
            molecule.rotate(28, origin=(25, 35))
        elif gesture == "scale":
            molecule.scale(1.4)
        elif gesture == "translate":
            molecule.translate(4, -2)
        for i, atom in enumerate(atoms):
            atom.symbol = "Fe" if i % 2 == 0 else "N"
            if gesture != "still" and i % 3:
                atom.translate(i, 4)
        held = tx.flush()
        assert tx.flush() is held
        assert calls["publish"] == 1
        assert max(writes.values()) == 1
        if gesture == "still":
            # Only the three left-aligned, two-letter attachments change
            # endpoint indices. The other edges keep their geometry.
            bonds = previous.pages[0].groups[0].fragments[0].bonds
            assert {bond.id for bond in endpoints} == {bonds[i].id for i in (2, 5, 8)}
        else:
            assert len(endpoints) == len(atoms) - 1
        assert set(endpoints.values()) == {1}
    result = held.to_document()
    for i, key in enumerate(keys):
        assert board.get(key) is atoms[i]
        node = result.get(key)
        assert node.element == (26 if i % 2 == 0 else 7)
        assert node.texts[0].id == captions[i]
        assert node.texts[0].plain_text == atoms[i].symbol
        assert previous.get(key).texts[0].plain_text == ("O" if i % 2 == 0 else "Cl")
    _check(board)


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("interleaved", ["none", "neighbor", "parent", "size"])
def test_rebased_vertex_and_caption_use_the_same_before_position(opened, interleaved):
    def result(preview):
        board, (moving, other) = _scene(opened)
        with board.transaction() as tx:
            moving.translate(5, 1)
            if preview:
                saved = tx.flush()
                original = saved.to_cdxml()
            if interleaved == "neighbor":
                other.symbol = "Fe"
            elif interleaved == "parent":
                moving.molecule.rotate(7)
            elif interleaved == "size":
                moving.scale(0.875)
            if preview and interleaved != "none":
                tx.flush()
            moving.translate(-5, 2)
        if preview:
            assert saved.to_cdxml() == original
        return _check(board)

    assert result(True) == result(False)


@pytest.mark.parametrize("opened", [False, True])
def test_interrupted_relabel_after_chemical_writes_restores_the_outer_savepoint(
    opened, monkeypatch
):
    board, atoms = _scene(opened, 5)
    keys = [board.object_id(a) for a in atoms]
    original = Solver._publish
    calls = []

    def interrupted(*args, **kwargs):
        original(*args, **kwargs)
        calls.append(1)
        raise KeyboardInterrupt("interrupt after label placement")

    with board.transaction() as parent:
        atoms[0].translate(3, 4)
        pending = parent.flush()
        prior = pending.to_cdxml()
        with pytest.raises(KeyboardInterrupt, match="after label placement"):
            with board.begin_nested() as child, monkeypatch.context() as hooks:
                hooks.setattr(Solver, "_publish", interrupted)
                atoms[0].molecule.scale(1.25)
                for atom in atoms:
                    atom.symbol = "N"
                child.flush()
        assert calls == [1]
        assert parent.active and not child.active
        assert parent.flush().to_cdxml() == prior
        assert [board.get(key).symbol for key in keys] == ["O", "Cl", "O", "Cl", "O"]
        atoms[0].molecule.scale(1.25)
        for atom in atoms:
            atom.symbol = "N"
    assert pending.to_cdxml() == prior
    result = board.to_document()
    for key in keys:
        assert result.get(key).texts[0].plain_text == "N"
        assert result.get(key).element == 7
    _check(board)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("opened", [False, True])
def test_pivot_atom_glyph_change_refreshes_edges_even_without_position_change(opened, reverse):
    board = Canvas(unit="pt")
    molecule = board.add_page(width=320, height=280).molecule(at=(10, 20))
    pivot = molecule.atom("O", at=(58, 41))
    other = molecule.atom("N", at=(108, 41))
    edge = molecule.bond(other, pivot) if reverse else molecule.bond(pivot, other)
    if opened:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        pivot, other = board.find(Atom)
        edge = pivot.molecule.bonds[0]
    board.to_svg()

    def endpoint(doc):
        bond = doc.get(board.object_id(edge))
        graph = doc.__cdxml_drawing__(bond).page(bond).graph
        segment = graph.edges[bond]
        if reverse:
            return bond.end_attach, segment.b, graph.points[bond.end]
        return bond.begin_attach, segment.a, graph.points[bond.begin]

    with board.transaction() as tx:
        for symbol in ("Fe", "Br", "N"):
            pivot.rotate(19)
            pivot.symbol = symbol
            held = tx.flush()
            # Glyph clipping can hide a stale endpoint in the rendered SVG.
            # Compare the live graph to an independent graph decoded from XML.
            current = endpoint(board._session._ctx.doc)
            assert current == endpoint(held.to_document())
            attachment, point, center = current
            if symbol == "N":
                assert attachment is None and point == center
            else:
                assert attachment == 1 and point.x > center.x
    _check(board)
