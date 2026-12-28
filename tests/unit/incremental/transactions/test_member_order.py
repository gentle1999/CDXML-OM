"""Intermediate flushes must preserve authored member order and typed references."""

from itertools import product

import pytest
from lxml import etree
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas, EnergyProfile, Group, Molecule


def _output(board):
    root = etree.fromstring(board.to_cdxml().encode())
    # Compare every node and its links in document order. IDs can be reserved
    # in a different sequence when a preview has exposed some of the objects.
    objects = [node for node in root.iter() if "id" in node.attrib and node.tag != "font"]
    ids = {node.get("id"): str(i) for i, node in enumerate(objects, 1)}
    assert len(ids) == len(objects)
    for node in objects:
        for field in ("id", "B", "E", "CrossingBonds"):
            if field in node.attrib:
                node.set(field, " ".join(ids[key] for key in node.get(field).split()))
    return etree.tostring(root, method="c14n"), svg_without_cdxml_ids(board.to_svg())


def _add(item, i):
    x = i * 45
    if isinstance(item, Group):
        item.line((x, 0), (x + 22, 10))
    elif isinstance(item, Molecule):
        a = item.atom("C", at=(x, 0))
        item.bond(a, item.atom("N", at=(x + 18, 0)))
    else:
        previous = item.levels[-1] if item.levels else None
        level = item.level(at=(x, (i % 2) * 20))
        if previous:
            item.path(previous, level)


def _draw(kind, source, preview):
    board = Canvas(unit="pt")
    page = board.add_page(width=340, height=150)
    point = (30, 50)
    if kind is Group:
        item = page.group(at=point)
    elif kind is Molecule:
        item = page.molecule(at=point)
    else:
        item = page.energy_profile(at=point, width=20)

    if source != "new":
        _add(item, 0)
        root = etree.fromstring(board.to_cdxml().encode())
        if source == "unmarked":
            for hint in root.iter("annotation"):
                hint.getparent().remove(hint)
        board = Canvas.from_string(etree.tostring(root, encoding="unicode"), unit="pt")
        (item,) = board.find(kind)

    history = []
    with board.begin() as tx:
        if source == "unmarked":
            item.rotate(17)
        if preview:
            with board.begin_nested() as child:
                _add(item, 5)
                view = child.flush()
                history.append((view, view.to_cdxml()))
                child.rollback()
        for i in (1, 2, 3):
            _add(item, i)
            if preview:
                view = tx.flush()
                history.append((view, view.to_cdxml()))
    for view, snapshot in history:
        assert view.to_cdxml() == snapshot
    assert not board.to_document().validate().errors
    return _output(board)


@pytest.mark.parametrize(
    ("kind", "source"),
    [
        (Group, "new"),
        (Group, "reopened"),
        (Group, "unmarked"),
        (Molecule, "new"),
        (Molecule, "reopened"),
        (Molecule, "unmarked"),
        (EnergyProfile, "new"),
        (EnergyProfile, "reopened"),
    ],
)
def test_observing_each_addition_keeps_the_same_member_order(kind, source):
    assert _draw(kind, source, True) == _draw(kind, source, False)


def test_a_later_transaction_does_not_sort_preexisting_atoms_bonds_or_annotations():
    board = Canvas(unit="pt")
    molecule = board.add_page(width=320, height=160).molecule(at=(30, 50))
    _add(molecule, 0)
    data = board.to_cdxml()
    root = etree.fromstring(data.encode())
    graph = root.find(".//fragment")
    assert [part.tag for part in graph][:3] == ["n", "n", "b"]
    saved = [(part.tag, part.get("id")) for part in graph]
    board = Canvas.from_string(data, unit="pt")
    (molecule,) = board.find(Molecule)
    with board.begin() as tx:
        _add(molecule, 1)
        tx.flush()
        _add(molecule, 2)
    final = etree.fromstring(board.to_cdxml().encode()).find(".//fragment")
    assert [(part.tag, part.get("id")) for part in final[: len(saved)]] == saved
    assert [part.tag for part in final[len(saved) :]] == ["n", "n", "n", "n", "b", "b"]


def _crossing(preview):
    board = Canvas(unit="pt")
    page = board.add_page(width=320, height=200)
    with board.begin() as tx:
        profile = page.energy_profile(width=30)
        a = profile.level(at=(30, 40))
        b = profile.level(at=(180, 150))
        if preview[0]:
            tx.flush()
        profile.path(a, b)
        if preview[1]:
            tx.flush()
        c = profile.level(at=(30, 150))
        if preview[2]:
            tx.flush()
        d = profile.level(at=(180, 40))
        if preview[3]:
            tx.flush()
        profile.path(c, d)
        if preview[4]:
            tx.flush()
        e = profile.level(at=(95, 170))
        profile.path(a, e, d)
    assert not board.to_document().validate().errors
    xml, svg = _output(board)
    assert b"CrossingBonds" in xml
    assert svg == svg_without_cdxml_ids(board.rebuild().to_svg())
    return xml, svg


def test_crossing_paths_keep_level_arms_before_segments_at_every_flush_boundary():
    runs = product((False, True), repeat=5)
    direct = _crossing(next(runs))
    for preview in runs:
        assert _crossing(preview) == direct, preview
