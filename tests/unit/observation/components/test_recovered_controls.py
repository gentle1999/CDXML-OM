"""Public-only acceptance cases. Run from the checkout with no generated evidence."""

from __future__ import annotations

from dataclasses import astuple
from xml.etree import ElementTree as ET

import pytest
from tests.unit.observation.drawings import checked_pair, open_canvas, svg

from cdxml_om import Graphic, ObjectTag
from cdxml_om.canvas import Canvas, Rectangle


@pytest.mark.parametrize("alignment", ["Center", "Right", "Left"])
def test_text_positioned_by_box_keeps_initial_anchor(alignment):
    canvas = open_canvas(
        f'<t id="2" BoundingBox="35 36 117 48" Justification="{alignment}">'
        '<s size="10">test</s></t>'
    )
    checked_pair(canvas)


@pytest.mark.parametrize("explicit", [False, True], ids=["box", "baseline"])
def test_size_edit_matches_logical_and_reopened_baseline(explicit):
    position = 'p="35 44"' if explicit else ""
    canvas = open_canvas(
        f'<t id="2" {position} BoundingBox="35 36 117 48"><s size="10">test</s></t>'
    )
    assert svg(canvas.layout()) == svg(canvas.rebuild())
    label = canvas.get(2)
    assert label.page_position == pytest.approx((35, 44))
    label.size = 24
    current, fresh = checked_pair(canvas)
    reopened = Canvas.from_string(current.to_cdxml(), unit="pt")

    def y(drawing):
        return float(ET.fromstring(svg(drawing)).find(".//{*}text").get("y"))

    assert (y(current), y(fresh), reopened.get(2).page_position[1]) == pytest.approx(
        (label.page_position[1],) * 3
    )


@pytest.mark.parametrize("minor_y", [10, 100])
def test_explicit_rectangle_minor_axis_direction_is_recoverable(minor_y):
    canvas = open_canvas(
        '<graphic id="2" GraphicType="Rectangle" BoundingBox="10 10 90 100" '
        'Center3D="50 55 7" MajorAxisEnd3D="90 55 9" '
        f'MinorAxisEnd3D="50 {minor_y} 8"/>'
    )
    assert isinstance(canvas.get(2), Rectangle)
    for drawing in checked_pair(canvas):
        (graphic,) = drawing.to_document().find(Graphic)
        assert astuple(graphic.minor_axis_end_3d) == pytest.approx((50, minor_y, 8))


@pytest.mark.parametrize("layer", [0, 2])
def test_overlapping_tag_keeps_relative_paint_order(layer):
    canvas = open_canvas(
        '<objecttag Name="t"><t id="2" p="40 40" Z="0"><s size="16" color="1">A</s></t></objecttag>'
        f'<graphic id="3" GraphicType="Line" Z="{layer}" BoundingBox="20 36 90 36" '
        'LineWidth="10"/>'
    )
    current, _ = checked_pair(canvas)
    content = svg(current)
    assert content.find("<text") < content.find("<line")


@pytest.mark.parametrize(
    "prefix", ['<s size="14"/>', '<s size="14">\n</s>'], ids=["empty", "break"]
)
@pytest.mark.parametrize("gesture", ["turn", "group", "resize"])
def test_box_only_baseline_excludes_empty_or_break_only_runs(prefix, gesture):
    board = open_canvas(
        '<group id="3"><t id="2" BoundingBox="48 42 80 55" Justification="Center">'
        f'{prefix}<s size="10">Xyz</s></t></group>'
    )
    label = board.get(2)
    assert label.page_position == pytest.approx((48, 50))
    assert svg(board.layout()) == svg(board.rebuild())
    if gesture == "turn":
        label.rotate(47)
    elif gesture == "group":
        board.get(3).rotate(31, origin=(20, 32))
        board.get(3).scale(1.4, origin=(52, 33))
        board.get(3).translate(4, 7)
    else:
        label.size = 21
    checked_pair(board)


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
    board = open_canvas(f'<group id="9">{rows}</group>' if grouped else rows)
    expected = ["objecttag", "graphic", "objecttag", "objecttag", "graphic", "objecttag"]
    for drawing in checked_pair(board):
        doc = drawing.to_document()
        owner = doc.pages[0].groups[0] if grouped else doc.pages[0]
        layers = [c for c in owner.iter_children() if isinstance(c, (Graphic, ObjectTag))]
        assert [type(child).__name__.lower() for child in layers] == expected
        assert all(line.z == 0 for line in owner.graphics)
        assert all(tag.texts[0].z == 0 for tag in owner.object_tags)
    assert svg(board.layout()) == svg(board.rebuild())


@pytest.mark.parametrize("minor", [(50, 10), (77, 19), (23, 91)])
def test_rectangle_minor_axis_survives_resize_turn_and_readback(minor):
    # (27, -36) is a skewed handle with the same length as (0, -45).
    x, y = minor
    board = open_canvas(
        '<graphic id="2" GraphicType="Rectangle" BoundingBox="10 10 90 100" '
        'Center3D="50 55 7" MajorAxisEnd3D="90 55 9" '
        f'MinorAxisEnd3D="{x} {y} 8"/>'
    )
    box = board.get(2)
    box.size = (80, 180)
    box.rotate(90, origin=(10, 10))
    expected = (10 - (90 + 2 * (y - 55)), 10 + 40 + 2 * (x - 50), 8)
    for drawing in checked_pair(board):
        (graphic,) = drawing.to_document().find(Graphic)
        assert astuple(graphic.minor_axis_end_3d) == pytest.approx(expected)


@pytest.mark.parametrize("height", [22, 28, 32])
@pytest.mark.parametrize("gesture", ["unchanged", "resize", "restore", "right-to-left"])
def test_frame_placement_does_not_invent_auto_pitch_or_lose_the_only_anchor(height, gesture):
    from dataclasses import replace

    from cdxml_om.canvas import Align

    board = open_canvas(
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
        intermediate, _ = checked_pair(board)
        assert intermediate.to_document().texts[0].position is not None
        title.lettering = original

    for drawing in checked_pair(board):
        native = drawing.to_document().texts[0]
        assert native.position is None and native.bounding_box is not None
        baselines = [float(t.get("y")) for t in ET.fromstring(svg(drawing)).findall(".//{*}text")]
        assert baselines == pytest.approx([50, 50 + 1.3 * title.size])
