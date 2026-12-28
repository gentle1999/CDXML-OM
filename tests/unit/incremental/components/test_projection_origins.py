"""Read boundaries must preserve authored frame offsets, axes and run spelling."""

from collections import Counter
from dataclasses import replace

import pytest
from lxml import etree
from tools.svg_compare import svg_without_cdxml_ids as ink

from cdxml_om.canvas import Align, Canvas, Group, Text
from cdxml_om.layout.engine.frames import Frame
from cdxml_om.layout.engine.solver import Solver

_LINE = (
    '<graphic id="3" GraphicType="Line" BoundingBox="21 30 104 81" Head3D="100 51 7" '
    'Tail3D="24 51 -2" LineType="Dashed" MajorAxisEnd3D="58 61 9" Center3D="45 31 2"/>'
)
_ARROW = (
    '<arrow id="3" BoundingBox="21.011 40 104 83" Head3D="100 51 7" Tail3D="24 51 -2" '
    'Center3D="48 55 1" MajorAxisEnd3D="58 61 4" MinorAxisEnd3D="43 69 -4" AngularSize="0"/>'
)
_ARC = _ARROW.replace('AngularSize="0"', 'ArrowheadHead="Full" AngularSize="-77.3"')
_FRAME = (
    '<t id="3" BoundingBox="16.38 40.07 99.322 58.82" Justification="Right">'
    '<s font="2" size="9">abc</s></t>'
)


def _source(owner):
    return Canvas.from_string(
        '<CDXML LineWidth="0.80" LabelFont="2" CaptionFont="2">'
        '<fonttable><font id="2" name="Arial"/></fonttable>'
        '<page id="1" Width="500" Height="300">'
        f'<group id="2" BoundingBox="20 42 105 69">{owner}</group>'
        '</page><page id="5" Width="350" Height="200">'
        '<graphic id="6" GraphicType="Line" BoundingBox="127 25 52 25"/>'
        "</page></CDXML>",
        unit="pt",
    )


def _result(board):
    raw = board.to_cdxml()
    fields = [
        (node.tag, {k: v for k, v in node.attrib.items() if k != "id"}, node.text)
        for node in etree.fromstring(raw.encode()).iter()
    ]
    svg = ink(board.to_svg())
    assert ink(Canvas.from_string(raw).to_svg()) == svg
    return fields, svg


def _compare(owner, changes, *, partial="s-ppf"):
    def render(mode):
        board = _source(owner)
        snapshots = []
        with board.begin() as tx:
            for i, _ in enumerate(changes(board.get(2), board.get(3))):
                query = mode[i % len(mode)]
                if query == "f":
                    preview = tx.flush()
                    assert preview is tx.flush()
                    snapshots.append((preview, preview.to_cdxml()))
                elif query == "s":
                    board.to_svg(page=1)
                elif query == "p":
                    board.to_svg(page=2)
        assert all(saved.to_cdxml() == xml for saved, xml in snapshots)
        return _result(board)

    expected = render("-")
    assert render("f") == expected
    assert render(partial) == expected
    return expected[0]


@pytest.mark.parametrize("owner", [_LINE, _ARROW, _ARC], ids=["line", "straight", "curve"])
def test_reverting_endpoint_under_a_rotated_frame_keeps_signed_margins(owner):
    def changes(group, stroke):
        original = stroke.end
        group.rotate(15)
        yield
        stroke.translate(4, 3)
        yield
        stroke.translate(-4, -3)
        yield
        group.translate(5, 6)
        yield
        stroke.end = (98, 48)
        yield
        stroke.end = original
        yield

    fields = _compare(owner, changes)
    shaft = next(attrs for _, attrs, _ in fields if "Tail3D" in attrs)
    assert shaft["Tail3D"].split()[-1] == "-2"
    assert shaft["Head3D"].split()[-1] == "7"


@pytest.mark.parametrize("owner", [_LINE, _ARROW], ids=["line", "arrow"])
def test_high_precision_endpoint_withdrawal_reuses_the_original_frame(owner):
    source = owner.replace("100 51", "100.12345678901237 51.00000000000049")
    source = source.replace("24 51", "24.000000000000217 51.00000000000049")

    def render(preview):
        board = _source(source)
        group, stroke = board.get(2), board.get(3)
        original = stroke.end
        with board.begin() as tx:
            group.rotate(15)
            if preview:
                board.to_svg(page=1)
            group.translate(5, 6)
            stroke.end = (98, 48)
            if preview:
                tx.flush()
            stroke.end = original
        fields, svg = _result(board)
        return [attrs["BoundingBox"] for _, attrs, _ in fields if "BoundingBox" in attrs], svg

    assert render(True) == render(False)


@pytest.mark.parametrize("owner", [_LINE, _ARROW, _ARC], ids=["line", "straight", "curve"])
def test_a_pen_change_and_inherited_translation_refit_the_group_once(owner, monkeypatch):
    board = _source(owner)
    group, stroke = board.get(2), board.get(3)
    counts = Counter()
    fit, publish = Frame.update, Solver._publish

    def track(frame, *args, **kwargs):
        counts[frame.owner.id] += 1
        return fit(frame, *args, **kwargs)

    def solve(*args, **kwargs):
        counts["publish"] += 1
        return publish(*args, **kwargs)

    with board.begin() as tx, monkeypatch.context() as hooks:
        group.translate(5, 6)
        stroke.stroke_width = 1.25
        hooks.setattr(Frame, "update", track)
        hooks.setattr(Solver, "_publish", solve)
        assert tx.flush() is tx.flush()
        assert counts == {2: 1, "publish": 1}

    def changes(group, stroke):
        original = stroke.position
        group.translate(5, 6)
        yield
        stroke.rotate(25)
        yield
        stroke.move_to((33, 77))
        yield
        stroke.move_to(original)
        yield
        stroke.stroke_width = 1.25
        yield
        stroke.rotate(-25)
        yield

    assert _compare(owner, changes) == _result(board)[0]


@pytest.mark.parametrize("align", [False, True])
def test_frame_only_text_uses_the_final_anchor_after_a_parent_turn(align):
    def changes(group, text):
        group.rotate(15)
        yield
        text.translate(4, 3)
        yield
        text.translate(-4, -3)
        yield
        if align:
            text.lettering = replace(text.lettering, align=Align.RIGHT)
            yield
        group.translate(5, 6)
        yield
        group.translate(-5, -6)
        yield

    fields = _compare(_FRAME, changes)
    text = next(attrs for tag, attrs, _ in fields if tag == "t")
    assert ("p" in text) is align
    assert text["Justification"] == "Right"


@pytest.mark.parametrize(
    "runs",
    ['<s font="2" size="9">abc</s>', '<s font="2" size="7">a</s><s font="2" size="13">bc</s>'],
)
def test_run_dimensions_preserve_source_spelling_after_turn_and_resize(runs):
    owner = (
        '<t id="3" p="24.000000000000217 51" BoundingBox="16.38 40.07 99.322 58.82" '
        f'RotationAngle="2179072" Justification="Center">{runs}</t>'
    )

    def changes(group, text):
        style = text.lettering
        group.rotate(15)
        yield
        text.translate(4, 3)
        yield
        text.translate(8, -2)
        yield
        text.size = 14
        yield
        text.lettering = style
        yield
        group.rotate(-15)
        yield

    fields = _compare(owner, changes)
    assert [attrs["size"] for tag, attrs, _ in fields if tag == "s"] == [
        s.get("size") for s in etree.fromstring(owner.encode()).iter("s")
    ]


def test_reassigning_public_size_restores_the_exact_imported_control():
    board = Canvas(unit="pt")
    outer = board.add_page(width=500, height=300).group(at=(37, 23))
    parent = outer.group(at=(53, 44))
    label = parent.group(at=(10, 10)).text("abcd", at=(24, 51), size=12)
    outer.rotate(23)
    parent.scale(1.125)
    label.rotate(-19)
    raw = board.to_cdxml()

    def render(preview):
        board = Canvas.from_string(raw, unit="pt")
        group = board.find(Group)[-1]
        (text,) = board.find(Text)
        original = text.lettering
        with board.begin():
            group.rotate(-15)
            text.translate(4, 3)
            if preview:
                board.to_cdxml()
            size = text.size
            text.size = 15
            text.translate(4, 3)
            text.move_to((33, 77))
            text.size = size
            assert text.lettering == original
        return _result(board)

    assert render(True) == render(False)


_RECTANGLES = [
    '<graphic id="3" GraphicType="Rectangle" BoundingBox="24 51 100 65"/>',
    '<graphic id="3" GraphicType="Rectangle" BoundingBox="100 51 24 65" Center3D="62 58 11"/>',
    # The axes describe the ink. The saved corners also carry an independent offset.
    '<graphic id="3" GraphicType="Rectangle" BoundingBox="24 51 100 65" Center3D="62 59 11" '
    'MajorAxisEnd3D="100 59 2" MinorAxisEnd3D="62 65 1" '
    'RectangleType="RoundEdge" CornerRadius="128"/>',
]


@pytest.mark.parametrize("owner", _RECTANGLES, ids=["corners", "partial", "independent"])
@pytest.mark.parametrize("driver", ["self", "group"])
@pytest.mark.parametrize("motion", ["rotate", "scale"])
def test_returning_to_an_imported_frame_after_a_resize(owner, driver, motion):
    def changes(group, shape):
        original = shape.size
        target = group if driver == "group" else shape
        shape.size = (79, 18)
        yield
        shape.translate(4, 3)
        yield
        if motion == "scale":
            target.scale(2)
        else:
            target.rotate(25)
        yield
        shape.size = original
        yield
        if motion == "scale":
            target.scale(0.5)
        else:
            target.rotate(-25)
        yield

    fields = _compare(owner, changes, partial="-pf")
    graphic = next(attrs for tag, attrs, _ in fields if tag == "graphic")
    source = etree.fromstring(owner.encode())
    assert graphic.keys() == set(source.attrib) - {"id"}
    assert [float(v) for v in graphic["BoundingBox"].split()] == [
        float(n) + amount
        for n, amount in zip(source.get("BoundingBox").split(), (4, 3, 4, 3), strict=True)
    ]


@pytest.mark.parametrize("owner", _RECTANGLES, ids=["corners", "partial", "independent"])
def test_reverting_size_and_scale_together_keeps_the_authored_pen(owner):
    def changes(group, shape):
        original = shape.size
        shape.size = (79, 18)
        yield
        shape.stroke_width = 1.25
        yield
        shape.scale(2)
        yield
        shape.scale(0.5)
        yield
        shape.size = original
        yield

    fields = _compare(owner, changes, partial="-pf")
    graphic = next(attrs for tag, attrs, _ in fields if tag == "graphic")
    assert float(graphic["LineWidth"]) == 1.25
    assert graphic["BoundingBox"] == etree.fromstring(owner.encode()).get("BoundingBox")


@pytest.mark.parametrize("owner", [_LINE, _ARROW], ids=["line", "arrow"])
def test_reverting_only_an_endpoint_refits_the_surviving_pen(owner):
    owner = owner.replace('Head3D="100 51 ', 'Head3D="100.12345678901237 51.00000000000049 ')

    def changes(group, stroke):
        original = stroke.end
        stroke.end = (98, 48)
        yield
        stroke.stroke_width = 1.25
        yield
        stroke.scale(2)
        yield
        stroke.scale(0.5)
        yield
        stroke.end = original
        yield

    fields = _compare(owner, changes, partial="-pf")
    graphic = next(attrs for tag, attrs, _ in fields if tag in {"graphic", "arrow"})
    source = etree.fromstring(owner.encode())
    assert graphic["Head3D"] == source.get("Head3D")
    assert graphic["BoundingBox"] != source.get("BoundingBox")
    assert float(graphic["LineWidth"]) == 1.25


@pytest.mark.parametrize("preview", [False, True])
def test_reverting_an_arc_endpoint_restores_its_guides_unless_the_bend_changed(preview):
    board = _source(_ARC)
    arc = board.get(3)
    before = board.to_cdxml()
    edge = arc.end
    guide = arc.guide
    assert guide is not None
    with board.begin() as tx:
        arc.end = (98, 48)
        assert arc.guide is None
        if preview:
            tx.flush()
        arc.end = edge
    assert arc.guide == guide
    assert board.to_cdxml() == before
    with board.begin() as tx:
        arc.end = (98, 48)
        arc.sweep = -52
        if preview:
            tx.flush()
        arc.end = edge
    assert arc.guide is None
    assert arc.sweep == -52


@pytest.mark.parametrize("owner", [_LINE, _ARROW, _ARC], ids=["line", "straight", "curve"])
def test_endpoint_and_group_turn_cancel_in_different_intervals(owner):
    source = owner.replace('Head3D="100 51 ', 'Head3D="100.12345678901237 51.00000000000049 ')

    def changes(group, stroke):
        original = stroke.end
        group.translate(5, 6)
        yield
        stroke.end = (98, 48)
        yield
        group.rotate(15)
        yield
        stroke.end = original
        yield
        group.rotate(-15)
        yield

    fields = _compare(source, changes)
    graphic = next(attrs for tag, attrs, _ in fields if tag in {"graphic", "arrow"})
    assert list(map(float, graphic["Head3D"].split())) == [105.12345678901237, 57.00000000000049, 7]


@pytest.mark.parametrize(("unit", "length"), [("pt", 0.73), ("mm", 0.11), ("in", 0.19)])
def test_writing_back_public_values_does_not_leave_a_subunit_edit(unit, length):
    board = Canvas()
    page = board.add_page(width=24, height=14)
    group = page.group(at=(1, 1))
    rect = group.rectangle(at=(1, 1), size=(4 * length, 3 * length), radius=length)
    rect.stroke_width = length
    pair = group.equilibrium_arrow(at=(10, 4), length=length)
    level = group.energy_profile(at=(14, 4), width=length).level(at=(1, 1))
    original = board.to_cdxml()
    board.unit = unit
    with board.begin() as tx:
        size, radius = rect.size, rect.radius
        width, span, step = rect.stroke_width, pair.length, level.width
        rect.size = tuple(d * 2 for d in size)
        rect.radius = radius * 0.5
        rect.stroke_width = width * 0.5
        pair.length = span * 2
        level.width = step * 2
        snapshot = tx.flush()
        draft = snapshot.to_cdxml()
        rect.size, rect.radius = size, radius
        rect.stroke_width, pair.length, level.width = width, span, step
        assert not page.units.changes.pending(page)
    assert board.to_cdxml() == original
    assert snapshot.to_cdxml() == draft != original


@pytest.mark.parametrize("owner", _RECTANGLES, ids=["corners", "partial", "independent"])
@pytest.mark.parametrize("group_turn", [False, True])
def test_subgrid_corners_survive_later_pose_and_paint_edits(owner, group_turn):
    source = owner.replace("24 ", "24.000000000000217 ").replace("51 ", "51.00000000000049 ")

    def changes(group, shape):
        if group_turn:
            group.translate(5, 6)
            yield
            group.rotate(15)
            yield
        shape.translate(4, 3)
        yield
        if group_turn:
            group.rotate(-15)
        else:
            shape.filled = True
        yield
        shape.translate(8, -2)
        yield
        if group_turn:
            group.translate(-5, -6)
        else:
            shape.stroke_width = 1.25
            yield
            shape.translate(-8, 2)
        yield

    fields = _compare(source, changes, partial="-spfp")
    graphic = next(attrs for tag, attrs, _ in fields if tag == "graphic")
    offset = (12, 1) if group_turn else (4, 3)
    assert list(map(float, graphic["BoundingBox"].split())) == [
        float(n) + shift
        for n, shift in zip(
            etree.fromstring(source.encode()).get("BoundingBox").split(), offset * 2, strict=True
        )
    ]
