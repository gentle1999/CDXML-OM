"""Equilibrium captions use the final glyphs and retain hand-placed native geometry."""

from dataclasses import astuple

import pytest
from tests.exports import marked_cdxml

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas, EquilibriumArrow, Group, Text, sup


def scene():
    canvas = Canvas(unit="pt")
    group = canvas.add_page(width=900, height=720).group(at=(325.312, 315.31))
    arrow = group.equilibrium_arrow(at=(120, 20), angle=7, length=55)
    arrow.label("ΔG = 1.3", side="above", size=12.5, gap=3)
    arrow.label(sup("R", italic=True), " oxidation", side="left", size=14, gap=2.5)
    group.rotate(20)
    arrow.scale(1.28)
    return canvas


def observe(canvas, mode):
    if mode == "preview":
        canvas.to_svg()
    if mode == "reopen":
        return Canvas.from_string(canvas.to_cdxml(), unit="pt")
    if mode == "branch":
        return Canvas.from_document(canvas.to_document(), unit="pt")
    return canvas


def coordinates(canvas):
    doc = canvas.to_document()
    assert not doc.validate().errors
    native = doc.get(canvas.object_id(canvas.find(EquilibriumArrow)[0]))
    values = []
    for text in native.parent.texts:
        assert not text.rotation_angle
        values.extend(astuple(text.position))
        values.extend(astuple(text.bounding_box))
        values.extend(run.size for run in text.runs)
    return values


@pytest.mark.parametrize("mode", ["preview", "reopen", "branch"])
@pytest.mark.parametrize("checkpoint", ["before", "after", "both"])
def test_rotations_and_new_superscript_neighbors_agree_with_a_fresh_drawing(mode, checkpoint):
    def run(observation):
        canvas = scene()
        if checkpoint in ("before", "both"):
            canvas = observe(canvas, observation)
        group, arrow = canvas.find(Group)[0], canvas.find(EquilibriumArrow)[0]
        group.scale(1.25)
        group.rotate(33)
        arrow.rotate(-40)
        arrow.length = 136
        if checkpoint in ("after", "both"):
            canvas = observe(canvas, observation)
        group, arrow = canvas.find(Group)[0], canvas.find(EquilibriumArrow)[0]
        arrow.label("B", side="above", size=14, gap=8)
        group.rotate(-28)
        arrow.scale(0.72)
        arrow.translate(12, -34)
        arrow.length = 95
        group.rotate(31)
        arrow.rotate(-31)
        group.scale(1.2)
        arrow.label("ΔG", side="left", size=7.6)
        arrow.scale(1.11)
        arrow.rotate(-33)
        group.scale(0.96)
        return coordinates(canvas)

    assert run(mode) == pytest.approx(run("direct"), rel=0, abs=1e-7)


@pytest.mark.parametrize("mode", ["preview", "reopen"])
def test_repeated_inverse_turns_and_scales_do_not_accumulate_caption_width(mode):
    canvas = scene()
    canvas.find(EquilibriumArrow)[0].label("X", side="left", size=14)
    original = coordinates(canvas)
    svg = canvas.to_svg()
    for _ in range(10):
        for turn, factor in [(23.75, 1.25), (-23.75, 0.8)]:
            group = canvas.find(Group)[0]
            group.rotate(turn)
            group.scale(factor)
            canvas = observe(canvas, mode)
        assert coordinates(canvas) == pytest.approx(original, rel=0, abs=1e-7)
    assert canvas.to_svg() == svg


def source(attributes, side="above"):
    return (
        '<CDXML><page><group id="3">'
        '<arrow id="5" Tail3D="40 70 0" Head3D="140 70 0" '
        'ArrowheadHead="HalfLeft" ArrowheadTail="HalfLeft"/>'
        f'<t id="6" p="75 44" Justification="Center" CaptionSize="12" {attributes}>'
        '<s Vendor="keep">step</s><s size="6" face="64">1</s>'
        f'<annotation Keyword="cdxml-om.side" Content="{side}"/></t>'
        "</group></page></CDXML>"
    )


@pytest.mark.parametrize(
    "attributes",
    ["", 'BoundingBox="42 23 108 55"', 'BoundingBox="42 23 108 55" RotationAngle="327680"'],
)
def test_an_imported_hand_placed_caption_keeps_its_native_frame_and_run_sizes(attributes):
    original = source(attributes)
    canvas = Canvas.from_string(original, unit="pt")
    native = CDXMLDocument.from_string(original)
    assert canvas.to_cdxml() == marked_cdxml(native)
    arrow = canvas.get(5)
    assert isinstance(arrow, EquilibriumArrow)
    arrow.label("new", side="above", gap=4)
    doc = canvas.to_document()
    first, extra = doc.get(3).texts
    assert first.position == native.get(6).position
    assert first.bounding_box == native.get(6).bounding_box
    assert first.rotation_angle == native.get(6).rotation_angle
    assert first.geometry.bounds.top - extra.geometry.bounds.bottom == pytest.approx(4)
    assert canvas.get(6) is arrow

    saved = observe(canvas, "reopen")
    item = saved.get(5)
    item.rotate(25)
    item.scale(1.5)
    selection = native.geometry(native.get(5), native.get(6))
    selection.rotate(25, origin=(90, 70))
    selection.scale(1.5, origin=(90, 70))
    actual = saved.to_document()
    text = actual.get(6)
    assert text.position == native.get(6).position
    assert text.bounding_box == native.get(6).bounding_box
    assert text.rotation_angle == native.get(6).rotation_angle
    assert [run.size for run in text.runs] == [18, 9]
    assert 'Vendor="keep"' in actual.to_string()
    assert not actual.get(3).texts[1].rotation_angle


def test_moving_a_once_automatic_caption_off_center_preserves_the_new_offset():
    doc = scene().to_document()
    arrow = doc.pages[0].groups[0].groups[0].arrows[0]
    label = arrow.parent.texts[0]
    label.geometry.translate(8, 0)
    canvas = Canvas.from_document(doc, unit="pt")
    canvas.get(arrow.id).label("solvent", side="above", gap=4)
    revised = canvas.to_document().get(label.id)
    assert (revised.position, revised.bounding_box) == (label.position, label.bounding_box)


def test_unrecognized_side_leaves_the_group_and_caption_independent():
    canvas = Canvas.from_string(source("", side="custom"), unit="pt")
    assert isinstance(canvas.get(3), Group)
    text = canvas.get(6)
    assert isinstance(text, Text)
    text.position = (95, 50)
    assert observe(canvas, "reopen").get(6).position == pytest.approx((95, 50))
