"""Independent geometry projection across edits that change the meaning of native hints."""

from __future__ import annotations

from dataclasses import astuple

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Graphic, MutationError, Node, ObjectDeletionError, ObjectTag, Text
from cdxml_om.canvas import Canvas, Rectangle


def board(body: str) -> Canvas:
    return Canvas.from_string(
        '<CDXML><page id="1" BoundingBox="0 0 300 200">' + body + "</page></CDXML>",
        unit="pt",
    )


def image(drawing) -> str:
    return svg_without_cdxml_ids(drawing.to_svg(strict=True, frame="auto"))


def compare(canvas: Canvas):
    """Force a second independent projection on both sides of a retained commit."""
    independent = canvas.rebuild()
    saved = canvas.layout()
    assert not independent.to_document().validate().errors
    assert image(independent) == image(saved) == image(canvas.rebuild())
    assert image(Canvas.from_string(saved.to_cdxml()).rebuild()) == image(saved)
    return independent.to_document()


@pytest.mark.parametrize("reverse", [False, True])
def test_rectangle_corner_rounding_survives_resizing_and_carried_motion(reverse):
    box = "80.01 60 20 30" if reverse else "20 30 80.01 60"
    canvas = board(
        f'<group id="3"><graphic id="2" GraphicType="Rectangle" BoundingBox="{box}" '
        'Center3D="50 45 0" MajorAxisEnd3D="80 45 0" MinorAxisEnd3D="50 60 0"/></group>'
    )
    group, rectangle = canvas.get(3), canvas.get(2)

    def verify(right):
        native = compare(canvas).find(Graphic)[0]
        frame = native.bounding_box
        assert (frame.left if reverse else frame.right) == pytest.approx(right)

    verify(80.01)
    group.translate(2, 4)
    verify(82.01)
    rectangle.translate(5, 0)
    verify(87.01)
    rectangle.size = (68, 30)
    verify(95.01)
    group.rotate(37)
    compare(canvas)
    group.rotate(-37)
    compare(canvas)


def rounded_canvas() -> Canvas:
    canvas = Canvas(unit="pt")
    rectangle = canvas.add_page(width=300, height=180).rectangle(
        at=(20, 30), size=(60, 40), radius=3
    )
    rectangle.stroke_width = 1.4
    return canvas


def test_corner_percent_does_not_compound_rounding_over_multiple_reopens():
    canvas = rounded_canvas()
    assert canvas.to_document().find(Graphic)[0].corner_radius == 214
    for width in (1.4, 1.35, 0.6):
        canvas = Canvas.from_string(canvas.to_cdxml(), unit="pt")
        (rectangle,) = canvas.find(Rectangle)
        assert rectangle.radius == pytest.approx(3)
        rectangle.stroke_width = width
        rectangle.scale(1.25)
        compare(canvas)
    assert canvas.to_document().find(Graphic)[0].corner_radius == 500


@pytest.mark.parametrize(
    ("new_code", "new_width", "expected"),
    [(375, None, 5.25), (None, 1.5, 3.21), (107, 2.8, 2.996)],
)
def test_native_corner_and_width_edits_independently_invalidate_old_rounding(
    new_code, new_width, expected
):
    document = rounded_canvas().to_document()
    (graphic,) = document.find(Graphic)
    if new_code is not None:
        graphic.corner_radius = new_code
    if new_width is not None:
        graphic.line_width = new_width
    recovered = Canvas.from_document(document, unit="pt")
    (rectangle,) = recovered.find(Rectangle)
    assert rectangle.radius == pytest.approx(expected)
    compare(recovered)


@pytest.mark.parametrize("kind", ["Rectangle", "Line"])
def test_parent_gesture_rotates_both_offset_tag_vector_and_its_typesetting(kind):
    canvas = board(
        f'<graphic id="2" GraphicType="{kind}" BoundingBox="0 -10 50 10">'
        '<objecttag Name="T" Tracking="yes" PositioningType="offset" PositioningOffset="2 4">'
        '<t p="27 4" BoundingBox="27 -4 39 4"><s size="12">TS</s></t></objecttag></graphic>'
    )
    host = canvas.get(2)
    host.rotate(90, origin=(0, 0))
    compare(canvas)
    host.scale(1.5, origin=(0, 0))
    result = compare(canvas)
    tag, text = result.find(ObjectTag)[0], result.find(Text)[0]
    assert astuple(tag.positioning_offset) == pytest.approx((-6, 3))
    assert astuple(text.position) == pytest.approx((-6, 40.5))
    assert text.rotation_angle == 90 * 65536
    assert text.runs[0].size == 18


@pytest.mark.parametrize(
    ("kind", "expected"),
    [("Rectangle", (42, 9)), ("Line", (67, 24)), ("Arrow", (42, 14))],
)
@pytest.mark.parametrize("tracking", [True, False])
def test_host_resize_moves_only_tracked_captions_by_the_change_of_center(kind, expected, tracking):
    placement = 'PositioningType="offset" PositioningOffset="2 4"' if tracking else 'Tracking="no"'
    label = f'<objecttag Name="T" {placement}><t p="27 4"><s size="12">TS</s></t></objecttag>'
    canvas = board(
        f'<arrow id="2" Head3D="50 10 0" Tail3D="0 -10 0">{label}</arrow>'
        if kind == "Arrow"
        else f'<graphic id="2" GraphicType="{kind}" BoundingBox="0 -10 50 10">{label}</graphic>'
    )
    host = canvas.get(2)
    if isinstance(host, Rectangle):
        host.size = (80, 30)
    else:
        host.end = (80, 30)
    result = compare(canvas)
    assert astuple(result.find(Text)[0].position) == pytest.approx(
        expected if tracking else (27, 4)
    )
    host.rotate(33)
    if isinstance(host, Rectangle):
        host.size = (90, 40)
    else:
        host.end = (90, 40)
    compare(canvas)


def test_caption_without_its_own_baseline_can_still_inherit_host_motion():
    canvas = board(
        '<graphic id="2" GraphicType="Line" BoundingBox="0 0 50 20">'
        '<t><s size="12">A</s></t></graphic>'
    )
    canvas.get(2).rotate(37)
    canvas.get(2).scale(1.5)
    for drawing in (canvas.rebuild(), canvas.layout()):
        text = drawing.to_document().find(Text)[0]
        assert text.position is None and text.bounding_box is None
        assert text.rotation_angle == 37 * 65536
        assert text.runs[0].size == 18


@pytest.mark.parametrize(("key", "field"), [("Head3D", "head_3d"), ("Tail3D", "tail_3d")])
def test_a_single_inactive_handle_is_local_to_the_box_controlled_line(key, field):
    canvas = board(
        f'<graphic id="2" GraphicType="Line" {key}="15 23 4" '
        'BoundingBox="7 18 30 45" AngularSize="90"/>'
    )
    stroke = canvas.get(2)
    assert not stroke.directed_ends and not stroke.sweep
    stroke.rotate(90, origin=(0, 0))
    stroke.end = (37, 27)
    native = compare(canvas).find(Graphic)[0]
    assert astuple(getattr(native, field)) == pytest.approx((-23, 15, 4))
    assert native.angular_size == 90
    assert astuple(native.bounding_box) == pytest.approx((37, 27, -45, 30))


@pytest.mark.parametrize("initial", [0, -90, 90])
def test_directed_line_keeps_end_controls_through_refitting_and_straightening(initial):
    canvas = board(
        f'<graphic id="2" GraphicType="Line" AngularSize="{initial}" '
        'Head3D="170 80 9" Tail3D="50 80 8" ArrowType="FullHead"/>'
    )
    stroke = canvas.get(2)
    assert stroke.sweep == -initial
    assert compare(canvas).find(Graphic)[0].angular_size == initial
    for bend in (43, 0, -67):
        stroke.sweep = bend
        stroke.end = (stroke.end[0] + 12, stroke.end[1] - 7)
        native = compare(canvas).find(Graphic)[0]
        assert (native.angular_size or 0) == -bend
        assert native.head_3d.z == 9 and native.tail_3d.z == 8
        assert (native.center_3d is None) == (bend == 0)


@pytest.mark.parametrize(("field", "value"), [("face", 1), ("color", 1), ("content", "NNN")])
def test_styled_runs_take_priority_over_the_generated_atom_marker(field, value):
    canvas = Canvas(unit="pt")
    molecule = canvas.add_page(width=300, height=180).molecule()
    atom = molecule.atom("N", at=(24, 33))
    molecule.bond(atom, molecule.atom("C", at=(100, 33)))
    doc = canvas.to_document()
    text = doc.find(Node)[0].texts[0]
    setattr(text.runs[0], field, value)
    text.alpha = 0.5
    text.rotation_angle = -30 * 65536
    imported = Canvas.from_string(doc.to_string(), unit="pt")
    compare(imported)
    imported.pages[0].children[0].scale(1.5)
    label = compare(imported).find(Node)[0].texts[0]
    assert label.alpha == 0.5
    assert label.rotation_angle == -30 * 65536
    assert getattr(label.runs[0], field) == value


def test_reverting_a_substitution_restores_isotope_and_implicit_label():
    canvas = Canvas(unit="pt")
    graph = canvas.add_page(width=200, height=90).molecule()
    a = graph.atom("C", at=(40, 30))
    graph.bond(a, graph.atom("C", at=(90, 30)))
    doc = canvas.to_document()
    node = doc.find(Node)[0]
    node.isotope = 13
    imported = Canvas.from_document(doc, unit="pt")
    atom = imported.get(node.id)
    original = image(imported.layout())
    atom.symbol = "O"
    compare(imported)
    atom.symbol = "C"
    restored = compare(imported).find(Node)[0]
    assert restored.isotope == 13
    assert not restored.texts
    assert image(imported.layout()) == original


@pytest.mark.parametrize("change", ["position", "reaction"])
def test_edited_or_referenced_private_abbreviation_graph_has_independent_controls(change):
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=300, height=180)
    atom = page.molecule().atom("Ph", at=(20, 30))
    product = page.molecule().atom("C", at=(180, 60))
    doc = canvas.to_document()
    left = doc.get(canvas.object_id(atom))
    right = doc.get(canvas.object_id(product))
    member = left.fragments[0].nodes[1]
    if change == "position":
        member.position = (1.25, -2.5)
    else:
        doc.pages[0].reaction_schemes.create().reaction_steps.create(
            reactants=(left.parent,),
            products=(right.parent,),
            reaction_step_atom_map=(member, right),
        )
    imported = Canvas.from_document(doc, unit="pt")
    target = imported.get(left.id)
    target.molecule.rotate(37)
    target.molecule.scale(1.2)
    result = compare(imported).pages[0]
    inner = result.fragments[0].nodes[0].fragments[0].nodes[1]
    if change == "position":
        assert astuple(inner.position) == pytest.approx((1.25, -2.5))
    else:
        step = result.reaction_schemes[0].reaction_steps[0]
        assert step.reaction_step_atom_map == (inner, result.fragments[1].nodes[0])
    target.symbol = "N"
    for solve in (imported.rebuild, imported.layout):
        with pytest.raises(MutationError if change == "position" else ObjectDeletionError):
            solve()
    target.symbol = "Ph"
    compare(imported)


def test_crop_preserves_spare_space_after_an_excursion_without_reimport():
    canvas = Canvas.from_string(
        '<CDXML BoundingBox="5 10 120 90"><page Width="300" Height="180" '
        'BoundingBox="0 0 200 150"><graphic id="2" GraphicType="Line" '
        'BoundingBox="15 15 80 45"/></page></CDXML>',
        unit="pt",
    )
    item = canvas.get(2)
    for offset in ((300, 170), (-300, -170)):
        item.translate(*offset)
        doc = compare(canvas)
    assert astuple(doc.root.bounding_box) == pytest.approx((5, 10, 120, 90))
