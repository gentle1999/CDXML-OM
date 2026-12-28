"""One solve per dependent branch, including preview amendments and saved envelopes."""

from collections import Counter
from contextlib import contextmanager
from functools import wraps

import pytest
from lxml import etree
from tools.svg_compare import svg_without_cdxml_ids as ink

from cdxml_om.canvas import Canvas, Group, Rectangle, Stroke
from cdxml_om.geometry.operations import Composition
from cdxml_om.geometry.page.resolve import PagePlan
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.engine.frames import Frame
from cdxml_om.layout.engine.solver import Solver
from cdxml_om.layout.scene.store import Scene


@contextmanager
def _work(monkeypatch):
    counts = Counter()
    visits = Counter()

    def record(cls, name, key=None):
        original = getattr(cls, name)

        @wraps(original)
        def observe(*args, **kwargs):
            counts[name] += 1
            if key is not None:
                visits[name, key(*args)] += 1
            return original(*args, **kwargs)

        hooks.setattr(cls, name, observe)

    with monkeypatch.context() as hooks:
        record(Composition, "visit")
        record(Solver, "_publish")
        record(Scene, "publish", lambda _, owner, field, *a: (owner, field))
        record(Frame, "update", lambda frame, *a: frame.owner)
        record(PagePlan, "_compute", lambda _, item, *a: item)
        record(Network, "_edge", lambda _, bond, *a: bond)
        record(Network, "_endpoint", lambda _, bond, node, *a: (bond, node))
        yield counts
        assert not {key: n for key, n in visits.items() if n > 1}


def _assert_stable(board, drawing):
    expected = ink(drawing.to_svg())
    assert board.flush() is drawing
    assert ink(board.rebuild().to_svg()) == expected
    assert ink(Canvas.from_string(drawing.to_cdxml()).to_svg()) == expected


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize("siblings", [1, 128])
@pytest.mark.parametrize("case", ["parent", "simultaneous", "amend"])
def test_placing_a_child_does_not_expand_the_parent_translation(
    monkeypatch, reopen, siblings, case
):
    board = Canvas(unit="pt")
    group = board.add_page(width=500, height=380).group(at=(10, 12))
    box = group.rectangle(at=(20, 20), size=(75, 35))
    for i in range(siblings):
        group.line((5, i), (40, 20 + i))
    if reopen:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        (group,) = board.find(Group)
        (box,) = board.find(Rectangle)
    board.to_svg()
    with board.transaction() as tx:
        if case != "parent":
            box.translate(4, 3)
            box.size = (1e-12, 35)
        if case == "amend":
            tx.flush()
        with _work(monkeypatch) as counts:
            group.translate(3, 4)
            drawing = tx.flush()
            assert tx.flush() is drawing
        if case == "parent":
            assert not counts
        else:
            assert counts == {"_publish": 1, "publish": 4}
    _assert_stable(board, drawing)


def _branch(key, kind):
    x = 40 + 7 * (key - 10)
    if kind == "network":
        body = (
            f'<fragment id="{key + 1}" BoundingBox="{x - 6} 52 {x + 40} 70">'
            f'<n id="{key + 2}" p="{x} 60" Element="8">'
            f'<t id="{key + 6}" p="{x - 4} 64" BoundingBox="{x - 4} 55 {x + 4} 68">'
            '<s size="10">O</s></t></n>'
            f'<n id="{key + 3}" p="{x + 32} 66"/><b id="{key + 4}" B="{key + 2}" E="{key + 3}"/>'
            "</fragment>"
        )
    elif kind == "caption":
        body = (
            f'<graphic id="{key + 2}" GraphicType="Line" BoundingBox="{x + 32} 66 {x} 60">'
            f'<t id="{key + 8}" p="{x + 6} 96" BoundingBox="{x + 6} 85 {x + 33} 99">'
            '<s size="10">A</s></t></graphic>'
        )
    else:
        body = f'<graphic id="{key + 2}" GraphicType="Rectangle" BoundingBox="{x} 60 {x + 32} 70"/>'
    return f'<group id="{key}" BoundingBox="{x - 8} 46 {x + 54} 105">{body}</group>'


@pytest.mark.parametrize(
    ("kind", "mode"),
    [
        ("rectangle", "mixed"),
        ("rectangle", "resize"),
        ("caption", "mixed"),
        ("caption", "resize"),
        ("network", "atoms"),
        ("network", "groups"),
    ],
)
def test_mixed_controls_on_siblings_share_one_frame_and_connection_pass(monkeypatch, kind, mode):
    branches = "".join(_branch(key, kind) for key in (10, 20, 30))
    if kind == "network":
        branches += '<b id="300" B="13" E="22"/><b id="301" B="23" E="32"/>'
    board = Canvas.from_string(
        '<CDXML LineWidth="0.80" CaptionFont="2" BoundingBox="5 10 300 155">'
        '<fonttable><font id="2" name="Arial"/></fonttable><page id="1" Width="340" Height="200">'
        '<group id="2" BoundingBox="11 15 294 150"><group id="3" BoundingBox="23 30 286 117">'
        f"{branches}</group></group></page></CDXML>",
        unit="pt",
    )
    board.to_svg()
    with board.transaction() as tx:
        for i, key in enumerate((10, 20, 30)):
            leaf = board.get(key + 2)
            if mode in ("groups", "resize") or (mode == "mixed" and i == 0):
                board.get(key).translate(3 + i, 1)
            if mode == "resize" or (mode == "mixed" and i == 1):
                if isinstance(leaf, Rectangle):
                    leaf.size = (55 + 6 * i, 28 + i)
                else:
                    assert isinstance(leaf, Stroke)
                    leaf.end = (62 + 6 * i, 32 + 4 * i)
            if mode == "mixed" and i == 2:
                leaf.translate(12, 3)
            if mode == "atoms":
                leaf.translate(3 + i, 3)
                board.get(key + 3).translate(3 + i, 4)
        with _work(monkeypatch) as counts:
            drawing = tx.flush()
            assert tx.flush() is drawing
        assert counts["_publish"] == 1
        assert counts["update"] >= 2
        if kind == "network":
            assert counts["_edge"] == 5
            assert counts["_endpoint"] == 10
    _assert_stable(board, drawing)


@pytest.mark.parametrize("preview", ["flush", "xml", "svg", "rollback", "release"])
@pytest.mark.parametrize("sibling", [False, True])
def test_amending_a_child_never_reinterprets_the_last_preview_as_manual_padding(preview, sibling):
    extra = '<graphic id="4" GraphicType="Line" BoundingBox="150 60 140 60"/>' if sibling else ""
    source = (
        '<CDXML><page BoundingBox="0 0 300 200"><group id="1" BoundingBox="10 10 178 144">'
        '<group id="2" BoundingBox="10 10 178 144">'
        '<graphic id="3" GraphicType="Line" BoundingBox="110 45 22 45"/>'
        f"</group>{extra}</group></page></CDXML>"
    )

    def draw(mode):
        board = Canvas.from_string(source, unit="pt")
        group = board.get(2)
        with board.transaction() as tx:
            group.rotate(12)
            if sibling:
                board.get(4).translate(72, 0)
            if mode == "flush":
                tx.flush()
            elif mode == "xml":
                board.to_cdxml()
            elif mode == "svg":
                board.to_svg()
            elif mode in ("rollback", "release"):
                prior = tx.flush()
                before = prior.to_cdxml()
                with board.begin_nested() as child:
                    if mode == "rollback":
                        group.rotate(59)
                        group.translate(-30, 87)
                        candidate = child.flush()
                        assert candidate.to_cdxml() != before
                        child.rollback()
                    else:
                        child.flush()
                assert tx.flush().to_cdxml() == before
                assert prior.to_cdxml() == before
            group.translate(4, -2)
            drawing = tx.flush()
        _assert_stable(board, drawing)
        return tuple(
            float(value)
            for node in etree.fromstring(drawing.to_cdxml().encode()).iter("group")
            for value in node.get("BoundingBox").split()
        )

    direct = draw(None)
    assert direct[0] == pytest.approx(1.9055182536)
    if sibling:
        assert direct[2] > 222
    assert draw(preview) == pytest.approx(direct, abs=1e-9)


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize("control", ["dashed", "radius", "stroke_width"])
def test_an_independent_paint_edit_does_not_round_the_rotated_corners(reopen, control):
    def draw(preview):
        board = Canvas(unit="pt")
        page = board.add_page(width=300, height=200)
        arrow = page.arrow((25, 60), (85, 60), sweep=35)
        box = page.rectangle(at=(26, 93), size=(67, 25), radius=3)
        board.layout()
        if reopen:
            board = Canvas.from_string(board.to_cdxml(), unit="pt")
            (arrow,) = board.find(Stroke)
            (box,) = board.find(Rectangle)
        with board.transaction() as tx:
            box.rotate(-15)
            box.size = (64, 25)
            if preview:
                tx.flush()
            arrow.scale(1.2)
            setattr(box, control, {"dashed": True, "radius": 2, "stroke_width": 1.2}[control])
            result = tx.flush()
        _assert_stable(board, result)
        return (result.to_document().get(board.object_id(box)).bounding_box, ink(result.to_svg()))

    assert draw(False) == draw(True)


@pytest.mark.parametrize("dashed", [True, False])
@pytest.mark.parametrize(
    ("height", "expected"),
    [
        (60.546875, "60.54688"),
        (60.546875 - 1e-12, "60.54688"),
        (60.546885 + 1e-12, "60.54688"),
        (60.546875 - 1e-9, "60.54687"),
        (60.546885 + 1e-9, "60.54689"),
    ],
)
def test_a_measured_rectangle_only_resolves_ties_within_axis_projection_error(
    dashed, height, expected
):
    board = Canvas(unit="pt")
    page = board.add_page(width=380, height=200)
    box = page.rectangle(at=(38, 30), size=(70, height), dashed=dashed)
    box.rotate(30)
    drawing = board.flush()
    _assert_stable(board, drawing)
    (rect,) = etree.fromstring(drawing.to_svg().encode()).iter("{*}rect")
    assert rect.get("width" if dashed else "height") == expected


@pytest.mark.parametrize("pattern", ["shared-edge", "atom-overflow"])
@pytest.mark.parametrize("preview", ["flush", "nested", "svg", "xml"])
def test_temporary_overflow_keeps_the_authored_whitespace_when_siblings_share_an_edge(
    pattern, preview
):
    kind = "network" if pattern == "atom-overflow" else "caption"
    branches = "".join(_branch(key, kind) for key in (10, 20, 30))
    if kind == "network":
        branches = branches.replace(
            "</fragment></group>",
            '</fragment><t id="18" p="46 96" BoundingBox="46 85 73 99"><s>A</s></t></group>',
            1,
        )
    source = (
        '<CDXML LineWidth="0.8" BoundingBox="5 10 300 155">'
        '<page id="1" Width="340" Height="200">'
        '<group id="2" BoundingBox="11 15 294 150"><group id="3" BoundingBox="23 30 286 117">'
        f"{branches}</group></group></page></CDXML>"
    )

    def draw(mode):
        board = Canvas.from_string(source, unit="pt")
        board.to_svg()

        def move_atoms():
            board.get(12).translate(3, 3)
            board.get(13).translate(3, 4)

        def observe(tx):
            if mode == "nested":
                with board.begin_nested() as inner:
                    inner.flush()
            elif mode == "flush":
                tx.flush()
            elif mode == "svg":
                board.to_svg()
            elif mode == "xml":
                board.to_cdxml()

        with board.transaction() as tx:
            if kind == "network":
                move_atoms()
                move_atoms()
                observe(tx)
                move_atoms()
            else:
                for key in (10, 20):
                    board.get(key).scale(1.25, origin=(10, 10))
                    observe(tx)
                board.get(10).translate(6, 4)
                observe(tx)
                board.get(20).translate(7, 4)
            result = tx.flush()
        _assert_stable(board, result)
        document = result.to_document()
        frames = (document.root, *(document.get(i) for i in (2, 3, 10, 20, 30)))
        before = tuple(frame.bounding_box for frame in frames)
        document.clear_geometry_cache()
        assert before == tuple(frame.bounding_box for frame in frames)
        assert tuple(frame.top for frame in before[:3]) == (10, 15, 30)
        if kind == "network":
            assert before[3].top == 46
            assert document.get(11).bounding_box.bottom > 70
        return before, ink(result.to_svg())

    assert draw(preview) == draw(None)
