"""One molecular neighborhood per committed motion, including secondary glyphs."""

from __future__ import annotations

from collections import Counter
from xml.etree import ElementTree as ET

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om._generated.models import Bond
from cdxml_om.canvas import Canvas
from cdxml_om.geometry.page import PagePlan
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.engine.frames import Frame
from cdxml_om.layout.engine.solver import Solver


def _drawing(imported=True, *, reverse=False, wedge=False):
    board = Canvas(unit="pt")
    page = board.add_page(width=630, height=340)
    outer = page.group(at=(21, 34))
    group = outer.group(at=(17, 13))
    molecule = group.molecule(at=(35, 53))
    left = molecule.atom("Cl", at=(10, 14), align="left")
    right = molecule.atom("O", at=(51, 14))
    bond = molecule.bond(right, left) if reverse else molecule.bond(left, right)
    profile = group.energy_profile(width=24, at=(172, 83))
    lo, hi = profile.level(at=(21, 75)), profile.level(at=(151, 34))
    profile.path(lo, hi)
    spare = page.group(at=(370, 120))
    spare.line((18, 9), (122, 11))
    board.layout()
    ids = [board.object_id(x) for x in (left, right, bond, lo, hi, outer, group, spare)]
    if imported:
        root = ET.fromstring(board.to_cdxml())
        for key in ids[-3:]:
            root.find(f".//group[@id='{key}']").set("BoundingBox", "8 16 470 306")
        if wedge:
            root.find(f".//b[@id='{ids[2]}']").set("Display", "WedgeEnd")
        board = Canvas.from_string(ET.tostring(root, encoding="unicode"), unit="pt")
    board.to_svg()
    return board, ids


def _observe(hooks):
    frames, marks, edges, visits = Counter(), Counter(), Counter(), Counter()
    measure, resolve, connect, publish = (
        Frame.update,
        PagePlan._compute,
        Network._edge,
        Solver._publish,
    )

    def update(self, *args, **kwargs):
        frames[self.owner.id] += 1
        return measure(self, *args, **kwargs)

    def compute(self, item):
        marks[item] += 1
        return resolve(self, item)

    def edge(self, bond, begin, end):
        edges[bond.id] += 1
        return connect(self, bond, begin, end)

    def submit(*args, **kwargs):
        visits["publish"] += 1
        return publish(*args, **kwargs)

    hooks.setattr(Frame, "update", update)
    hooks.setattr(PagePlan, "_compute", compute)
    hooks.setattr(Network, "_edge", edge)
    hooks.setattr(Solver, "_publish", submit)
    return frames, marks, edges, visits


def _check(board, held):
    doc = held.to_document()
    assert not doc.validate().errors

    def ink(view):
        return svg_without_cdxml_ids(view.to_svg())

    assert ink(board) == ink(held) == ink(board.rebuild()) == ink(Canvas.from_document(doc))


def _side(doc, key, reverse):
    bond = doc.get(key)
    network = doc.__cdxml_drawing__(bond).page(bond).graph
    side = network.edges[bond]
    if reverse:
        return bond.end_attach, side.b, network.points[bond.end]
    return bond.begin_attach, side.a, network.points[bond.begin]


@pytest.mark.parametrize(
    "action", ["color", "translate", "substitute", "turn", "scale", "combined"]
)
def test_contact_actions_do_not_split_independent_level_endpoints(action, monkeypatch):
    board, (a, _, edge, low, high, outer, inner, spare) = _drawing()
    left, lo, hi = (board.get(key) for key in (a, low, high))
    old = board.layout()
    source = old.to_cdxml()
    with board.transaction() as tx:
        if action in ("color", "combined"):
            left.color = "red"
        if action in ("substitute", "combined"):
            left.symbol = "O"
        if action in ("translate", "substitute", "combined"):
            left.translate(4, 2)
        if action in ("turn", "combined"):
            left.molecule.rotate(13)
        if action in ("scale", "combined"):
            left.molecule.scale(1.13)
        hi.width = 37
        lo.width = 28
        hi.translate(0, 4)
        with monkeypatch.context() as hooks:
            frames, marks, edges, visits = _observe(hooks)
            held = tx.flush()
            assert tx.flush() is held
            assert visits == {"publish": 1}
            assert frames == {outer: 1, inner: 1}
            assert spare not in frames
            assert len(edges) == (5 if action == "color" else 6)
            assert edges[edge] == (0 if action == "color" else 1)
            assert set(edges.values()) == set(marks.values()) == {1}
    assert old.to_cdxml() == source
    _check(board, held)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("imported", [False, True])
@pytest.mark.parametrize("action", ["scale", "turn", "neighbor", "mixed"])
def test_graph_uses_final_attachment_direction_and_width_on_first_edge(
    imported, reverse, action, monkeypatch
):
    board, (a, c, edge, _, _, outer, inner, _) = _drawing(imported, reverse=reverse)
    left, right = board.get(a), board.get(c)
    before = board.to_document()
    assert _side(before, edge, reverse)[0] == 1
    # A motion of the enclosing group also carries the five energy-profile bonds.
    expected = Counter(bond.id for bond in before.find(Bond)) if action == "mixed" else {edge: 1}
    with board.transaction() as tx:
        if action == "scale":
            left.molecule.scale(0.85)
        if action == "turn":
            left.molecule.rotate(90)
        if action == "neighbor":
            right.translate(-39, 64)
        if action == "mixed":
            board.get(outer).scale(0.85)
            board.get(inner).rotate(-45)
            left.translate(4.00001, 2)
            right.translate(1, -3.00001)
        with monkeypatch.context() as hooks:
            frames, marks, edges, visits = _observe(hooks)
            held = tx.flush()
            assert tx.flush() is held
            assert visits == {"publish": 1}
            assert edges == expected
            if imported:
                assert frames == {outer: 1, inner: 1}
                assert set(marks.values()) == {1}
        live = _side(board._session._ctx.doc, edge, reverse)
        assert live == _side(held.to_document(), edge, reverse)
        index, point, center = live
        if action == "scale":
            assert index == 1 and point.x > center.x
        else:
            assert index is None and point == center
    _check(board, held)


@pytest.mark.parametrize("reverse", [False, True])
def test_reversed_wedge_substitution_and_savepoint_keep_physical_endpoints(reverse, monkeypatch):
    board, (a, _, edge, *_) = _drawing(reverse=reverse, wedge=True)
    left = board.get(a)
    with board.transaction() as tx:
        left.translate(1, 1)
        before = tx.flush()
        xml = before.to_cdxml()
        with board.begin_nested() as nested:
            left.symbol = "O"
            with monkeypatch.context() as hooks:
                _, _, edges, visits = _observe(hooks)
                child = nested.flush()
                assert visits == {"publish": 1}
                assert edges == {edge: 1}
            assert _side(child.to_document(), edge, reverse)[0] is None
            nested.rollback()
        assert tx.flush().to_cdxml() == xml
        assert _side(board._session._ctx.doc, edge, reverse) == _side(
            before.to_document(), edge, reverse
        )
        left.symbol = "O"
    assert before.to_cdxml() == xml
    assert _side(board.to_document(), edge, reverse)[0] is None
    _check(board, board.layout())


def _linked_groups(index):
    board = Canvas.from_string(
        f"""<CDXML><page id="1" BoundingBox="0 0 300 240">
        <fragment id="2"><n id="3" Element="17" p="40 40">
          <t id="4" p="36 43.9" BoundingBox="36 35 46 45" LabelAlignment="Left">
            <s size="10" face="96">Cl</s></t>
        </n></fragment>
        <group id="6"><fragment id="7"><n id="8" p="85 40"/></fragment></group>
        <group id="9"><b id="10" B="3" E="8" BeginAttach="{index}"/></group>
        </page></CDXML>""",
        unit="pt",
    )
    board.to_svg()
    return board


@pytest.mark.parametrize("index", [0, 1, 2])
def test_external_shift_moves_only_the_derived_end_of_a_stationary_pair(index, monkeypatch):
    board = _linked_groups(index)
    original = board.get(3).page_position
    for dy in (100, -105):
        with board.transaction() as tx:
            board.get(6).translate(0, dy)
            with monkeypatch.context() as hooks:
                _, _, edges, visits = _observe(hooks)
                held = tx.flush()
                assert visits == {"publish": 1}
                assert edges == {10: 1}
            saved = _side(held.to_document(), 10, False)
            assert _side(board._session._ctx.doc, 10, False) == saved
            effective, point, center = saved
            assert effective == (None if index == 1 and dy > 0 else index)
            assert point.x - center.x == (5 if effective == 1 else 0)
        assert board.get(3).page_position == original
        _check(board, held)


@pytest.mark.parametrize("driver", [6, 7, 8])
@pytest.mark.parametrize("last", [(0, -105), (-0.125, -94.994), (0, -100), (0, -100 + 1e-9)])
def test_active_external_contact_survives_repeated_drag_and_reversal(driver, last, monkeypatch):
    def author(preview):
        board = _linked_groups(1)
        with board.transaction() as tx:
            # Keep one independent draft alive when the drag cancels completely.
            board.get(3).color = "#CC2266"
            board.get(driver).translate(0, 100)
            if preview:
                old = tx.flush()
                source = old.to_cdxml()
                assert _side(old.to_document(), 10, False)[0] is None
            board.get(driver).translate(*last)
            with monkeypatch.context() as hooks:
                _, _, edges, visits = _observe(hooks)
                points, endpoints = set(), Counter()
                add, connect = Network.add_node, Network._endpoint

                def moved(graph, node, *args):
                    points.add(node.id)
                    return add(graph, node, *args)

                def projected(graph, node, bond, index):
                    endpoints[node.id, bond.id] += 1
                    return connect(graph, node, bond, index)

                hooks.setattr(Network, "add_node", moved)
                hooks.setattr(Network, "_endpoint", projected)
                held = tx.flush()
                assert tx.flush() is held
                if preview:
                    assert visits == {"publish": 1}
                    assert edges == {10: 1}
                    assert endpoints == {(3, 10): 1, (8, 10): 1}
                    assert points == {8}
            saved = _side(held.to_document(), 10, False)
            assert _side(board._session._ctx.doc, 10, False) == saved
            assert saved[0] == 1 and saved[1].x - saved[2].x == 5
            if preview:
                assert old.to_cdxml() == source
        _check(board, held)
        return board.to_cdxml()

    assert author(True) == author(False)
