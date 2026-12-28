"""Public-only acceptance cases. Run from the checkout with no generated evidence."""

from __future__ import annotations

from dataclasses import astuple
from xml.etree import ElementTree as ET

import pytest
from tests.exports import marked_cdxml
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import CDXMLDocument, Graphic, ObjectTag
from cdxml_om.canvas import Canvas, Rectangle


def _svg(source):
    return svg_without_cdxml_ids(source.to_svg(frame="page", padding=0, strict=True))


def _words(source):
    return tuple(node.text for node in ET.fromstring(_svg(source)).findall(".//{*}tspan"))


def _open(body):
    xml = f'<CDXML><page id="1" BoundingBox="0 0 280 170">{body}</page></CDXML>'
    source = CDXMLDocument.from_string(xml)
    assert not source.validate().errors
    canvas = Canvas.from_string(xml, unit="pt")
    assert canvas.layout().to_cdxml() == marked_cdxml(source)
    assert _svg(canvas.layout()) == _svg(source)
    return canvas


def _pair(canvas):
    fresh = canvas.rebuild()
    current = canvas.layout()
    assert _svg(fresh) == _svg(canvas.rebuild())
    for drawing in (current, fresh):
        native = drawing.to_document()
        assert not native.validate().errors
        assert _svg(native) == _svg(drawing)
        native.clear_geometry_cache()
        assert _svg(native) == _svg(drawing)
        assert _svg(Canvas.from_string(drawing.to_cdxml(), unit="pt").layout()) == _svg(drawing)
    return current, fresh


@pytest.mark.parametrize("alignment", ["Center", "Right", "Left"])
def test_text_positioned_by_box_keeps_initial_anchor(alignment):
    canvas = _open(
        f'<t id="2" BoundingBox="35 36 117 48" Justification="{alignment}">'
        '<s size="10">test</s></t>'
    )
    current, fresh = _pair(canvas)
    assert _svg(fresh) == _svg(current)


@pytest.mark.parametrize("explicit", [False, True], ids=["box", "baseline"])
def test_size_edit_matches_logical_and_reopened_baseline(explicit):
    position = 'p="35 44"' if explicit else ""
    canvas = _open(f'<t id="2" {position} BoundingBox="35 36 117 48"><s size="10">test</s></t>')
    assert _svg(canvas.layout()) == _svg(canvas.rebuild())
    label = canvas.get(2)
    assert label.page_position == pytest.approx((35, 44))
    label.size = 24
    current, fresh = _pair(canvas)
    reopened = Canvas.from_string(current.to_cdxml(), unit="pt")

    def y(drawing):
        return float(ET.fromstring(_svg(drawing)).find(".//{*}text").get("y"))

    assert (y(current), y(fresh), reopened.get(2).page_position[1]) == pytest.approx(
        (label.page_position[1],) * 3
    )
    assert _svg(fresh) == _svg(current)


@pytest.mark.parametrize("minor_y", [10, 100])
def test_explicit_rectangle_minor_axis_direction_is_recoverable(minor_y):
    canvas = _open(
        '<graphic id="2" GraphicType="Rectangle" BoundingBox="10 10 90 100" '
        'Center3D="50 55 7" MajorAxisEnd3D="90 55 9" '
        f'MinorAxisEnd3D="50 {minor_y} 8"/>'
    )
    assert isinstance(canvas.get(2), Rectangle)
    current, fresh = _pair(canvas)
    assert _svg(fresh) == _svg(current)
    for drawing in (current, fresh):
        (graphic,) = drawing.to_document().find(Graphic)
        assert astuple(graphic.minor_axis_end_3d) == pytest.approx((50, minor_y, 8))


@pytest.mark.parametrize("layer", [0, 2])
def test_overlapping_tag_keeps_relative_paint_order(layer):
    canvas = _open(
        '<objecttag Name="t"><t id="2" p="40 40" Z="0"><s size="16" color="1">A</s></t></objecttag>'
        f'<graphic id="3" GraphicType="Line" Z="{layer}" BoundingBox="20 36 90 36" '
        'LineWidth="10"/>'
    )
    current, fresh = _pair(canvas)
    assert _svg(current).find("<text") < _svg(current).find("<line")
    assert _svg(fresh) == _svg(current)


@pytest.mark.parametrize(
    "prefix", ['<s size="14"/>', '<s size="14">\n</s>'], ids=["empty", "break"]
)
@pytest.mark.parametrize("gesture", ["turn", "group", "resize"])
def test_box_only_baseline_excludes_empty_or_break_only_runs(prefix, gesture):
    board = _open(
        '<group id="3"><t id="2" BoundingBox="48 42 80 55" Justification="Center">'
        f'{prefix}<s size="10">Xyz</s></t></group>'
    )
    label = board.get(2)
    assert label.page_position == pytest.approx((48, 50))
    assert _svg(board.layout()) == _svg(board.rebuild())
    if gesture == "turn":
        label.rotate(47)
    elif gesture == "group":
        board.get(3).rotate(31, origin=(20, 32))
        board.get(3).scale(1.4, origin=(52, 33))
        board.get(3).translate(4, 7)
    else:
        label.size = 21
    saved, fresh = _pair(board)
    assert _svg(saved) == _svg(fresh)


@pytest.mark.parametrize("grouped", [False, True])
def test_multiple_tags_keep_their_equal_layer_slots_without_renumbering(grouped):
    def tag(text):
        return (
            '<objecttag Name="t"><t p="40 40" Z="0">'
            f'<s size="16" color="1">{text}</s></t></objecttag>'
        )

    def line(start):
        return f'<graphic GraphicType="Line" Z="0" BoundingBox="{start} 36 90 36" LineWidth="10"/>'

    rows = tag("A") + line(5) + tag("B") + tag("B") + line(20) + tag("C")
    board = _open(f'<group id="9">{rows}</group>' if grouped else rows)
    expected = ["objecttag", "graphic", "objecttag", "objecttag", "graphic", "objecttag"]
    for drawing in _pair(board):
        doc = drawing.to_document()
        owner = doc.pages[0].groups[0] if grouped else doc.pages[0]
        layers = [c for c in owner.iter_children() if isinstance(c, (Graphic, ObjectTag))]
        assert [type(child).__name__.lower() for child in layers] == expected
        assert all(line.z == 0 for line in owner.graphics)
        assert all(tag.texts[0].z == 0 for tag in owner.object_tags)
    assert _svg(board.layout()) == _svg(board.rebuild())


@pytest.mark.parametrize("minor", [(50, 10), (77, 19), (23, 91)])
def test_rectangle_minor_axis_survives_resize_turn_and_readback(minor):
    # (27, -36) is a skewed handle with the same length as (0, -45).
    x, y = minor
    board = _open(
        '<graphic id="2" GraphicType="Rectangle" BoundingBox="10 10 90 100" '
        'Center3D="50 55 7" MajorAxisEnd3D="90 55 9" '
        f'MinorAxisEnd3D="{x} {y} 8"/>'
    )
    box = board.get(2)
    box.size = (80, 180)
    box.rotate(90, origin=(10, 10))
    expected = (10 - (90 + 2 * (y - 55)), 10 + 40 + 2 * (x - 50), 8)
    saved, fresh = _pair(board)
    for drawing in (saved, fresh):
        (graphic,) = drawing.to_document().find(Graphic)
        assert astuple(graphic.minor_axis_end_3d) == pytest.approx(expected)
    assert _svg(saved) == _svg(fresh)


@pytest.mark.parametrize("height", [22, 28, 32])
@pytest.mark.parametrize("gesture", ["unchanged", "resize", "restore", "right-to-left"])
def test_frame_placement_does_not_invent_auto_pitch_or_lose_the_only_anchor(height, gesture):
    from dataclasses import replace

    from cdxml_om.canvas import Align

    board = _open(
        f'<t id="2" BoundingBox="48 42 80 {42 + height}" LineHeight="auto" Justification="Right">'
        '<s size="10">Xyz\nKq</s></t>'
    )
    title = board.get(2)
    original = title.lettering
    if gesture == "resize":
        title.size = 16
    elif gesture in ("restore", "right-to-left"):
        if gesture == "restore":
            title.lettering = replace(original, paragraph=replace(original.paragraph, margins=None))
        else:
            title.lettering = replace(original, align=Align.RIGHT)
        intermediate, rebuilt = _pair(board)
        assert intermediate.to_document().texts[0].position is not None
        assert _svg(intermediate) == _svg(rebuilt)
        title.lettering = original

    saved, rebuilt = _pair(board)
    for drawing in (saved, rebuilt):
        native = drawing.to_document().texts[0]
        assert native.position is None and native.bounding_box is not None
        baselines = [float(t.get("y")) for t in ET.fromstring(_svg(drawing)).findall(".//{*}text")]
        assert baselines == pytest.approx([50, 50 + 1.3 * title.size])
    assert _svg(saved) == _svg(rebuilt)
