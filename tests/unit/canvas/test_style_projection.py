"""A fresh target built from the logical controls must reproduce the visible drawing."""

from __future__ import annotations

from collections import Counter
from dataclasses import astuple, replace
from itertools import product
from xml.etree import ElementTree as ET

import pytest
from tests.paths import FIXTURES
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Arrow, CDXMLDocument, Graphic, GraphicType, LineType, RectangleStyle
from cdxml_om.canvas import (
    ArrowStyle,
    Canvas,
    EquilibriumArrow,
    FillStyle,
    HeadShape,
    HeadSide,
    Leading,
    LinePattern,
    Paragraph,
    ShaftMark,
    Span,
    Stroke,
    Text,
    TextFlow,
)
from cdxml_om.canvas.adapters.session import Session
from cdxml_om.core.geometry import Point2D
from cdxml_om.geometry.coordinates import GeometryModel
from cdxml_om.geometry.coordinates.bindings import BOX, POSITION
from cdxml_om.geometry.operations.equilibrium import Stack
from cdxml_om.layout.engine.solver import Solver


def test_visible_caption_size_and_the_two_inherited_sizes_have_independent_lifetimes():
    board = Canvas.from_string(
        '<CDXML><page id="1" BoundingBox="0 0 120 100">'
        '<t id="2" p="20 40" LabelSize="13.25" CaptionSize="12.5"><s>TS</s></t>'
        "</page></CDXML>",
        unit="pt",
    )
    item = board.get(2)
    assert item.size == pytest.approx(12.5)
    item.scale(2)
    for sizes in ((13.25, 12.5), (9.0, 10.0), (None, None)):
        label, caption = sizes
        if label != 13.25:
            defaults = replace(
                item.lettering.paragraph,
                label_size_cm=board.unit.convert(label, "cm") if label else None,
                caption_size_cm=board.unit.convert(caption, "cm") if caption else None,
            )
            item.lettering = replace(item.lettering, paragraph=defaults)
        fresh = board.rebuild()
        saved = board.layout()
        for result in (saved, fresh):
            doc = result.to_document()
            text = doc.pages[0].texts[0]
            assert (text.label_size, text.caption_size) == sizes
            assert text.runs[0].size == 25
            assert not doc.validate().errors
        assert svg_without_cdxml_ids(fresh.to_svg()) == svg_without_cdxml_ids(saved.to_svg())


def imported(objects, defaults="", resources=""):
    return Canvas.from_string(
        f'<CDXML {defaults}>{resources}<page id="1" BoundingBox="0 0 320 180">'
        f"{objects}</page></CDXML>",
        unit="pt",
    )


def compare(board):
    expected = board.to_svg()
    assert any(
        item.tag.rsplit("}", 1)[-1] in {"line", "path", "polyline", "rect", "text", "tspan"}
        for item in ET.fromstring(expected).iter()
    )
    new = Session().solve(board.pages)
    assert not new.to_document().validate().errors
    assert svg_without_cdxml_ids(new.to_svg()) == svg_without_cdxml_ids(expected)
    assert Canvas.from_string(board.to_cdxml()).to_svg() == expected
    return new.to_document()


@pytest.mark.parametrize(
    "source",
    [
        "literature/feng-2026/FigS31.cdxml",
        "chemdraw/experiments/02/probes/saved/E83.cdxml",
        "chemdraw/experiments/03/controls/saved/D83.cdxml",
        *(f"chemdraw/experiments/03/controls/saved/H0{i}.cdxml" for i in range(5)),
    ],
)
def test_derived_label_edges_preserve_bond_contacts_at_raster_precision(source):
    # The endpoint correction at 0.1 pt is discontinuous. Rebuilding a label
    # from local coordinates cannot move the final edge across that cutoff.
    board = Canvas.from_file(FIXTURES / source, unit="pt")
    page = board.pages[0]
    size = tuple(round(2048 * side / max(page.size)) for side in page.size)
    retained = board.to_svg(raster_size=size)
    rebuilt = Session().solve(board.pages).to_svg(raster_size=size)
    assert svg_without_cdxml_ids(retained) == svg_without_cdxml_ids(rebuilt)


def test_directed_rectangle_keeps_unclipped_radius_across_rebuild():
    board = imported(
        '<graphic id="3" GraphicType="Rectangle" BoundingBox="74 90 15 50" '
        'RectangleType="RoundEdge" CornerRadius="5220"/>'
    )
    rectangle = board.get(3)
    assert rectangle.radius == pytest.approx(20)
    rectangle.size = (110, 90)
    assert rectangle.radius == pytest.approx(31.32)
    (native,) = compare(board).find(Graphic)
    assert astuple(native.bounding_box) == pytest.approx((125, 140, 15, 50))
    assert native.corner_radius == 5220


def test_square_corners_keep_their_inactive_radius_and_explicit_solid_pen():
    board = imported(
        '<graphic id="3" GraphicType="Rectangle" BoundingBox="74 90 15 50" '
        'LineType="Solid" CornerRadius="450"/>'
    )
    assert board.get(3).radius == 0
    board.get(3).stroke_width = 2.5
    (native,) = compare(board).find(Graphic)
    assert native.corner_radius == 450
    assert native.line_type is LineType.SOLID


def test_graphic_and_text_inside_a_definition_exclude_the_outer_label_transform():
    original = Canvas(unit="pt")
    outer = original.add_page(width=320, height=180).molecule()
    inner = outer.condensed("R", at=(70, 60))
    inner.bond(inner.atom("C", at=(0, 0)), inner.atom("N", at=(25, 0)))
    outer.rotate(22)
    outer.scale(1.5)
    inner.rotate(-16)
    inner.scale(1.2)
    doc = original.to_document()
    fragment = doc.get(original.object_id(inner))
    rect = fragment.graphics.create(
        graphic_type=GraphicType.RECTANGLE,
        bounding_box=(40, 20, 90, 45),
        line_width=0.9,
        rectangle_type=RectangleStyle.ROUND_EDGE,
        corner_radius=500,
    )
    caption = fragment.texts.create(position=(40, 55), rotation_angle=90 * 65536)
    caption.runs.create(size=9.6, content="key")
    board = Canvas.from_document(doc, unit="pt")
    parent = board.get(original.object_id(outer))
    nested = board.get(fragment.id)
    parent.scale(1.8)
    parent.rotate(34)
    for scale, turn in [(1, 0), (0.75, -13)]:
        nested.scale(scale)
        nested.rotate(turn)
        retained = board.to_document()
        fresh = Session()
        rebuilt = fresh.solve(board.pages).to_document()
        box = rebuilt.get(fresh.object_id(board.get(rect.id)))
        text = rebuilt.get(fresh.object_id(board.get(caption.id)))
        assert astuple(box.bounding_box) == pytest.approx(
            astuple(retained.get(rect.id).bounding_box)
        )
        assert box.line_width == pytest.approx(0.9 * scale)
        assert box.corner_radius == 500
        assert astuple(text.position) == pytest.approx(astuple(retained.get(caption.id).position))
        assert text.rotation_angle == (90 + turn) * 65536
        assert text.runs[0].size == pytest.approx(9.6 * scale)


def test_unrecognized_rectangle_decoration_cannot_be_replaced_by_a_fresh_projection():
    board = imported(
        '<graphic id="3" GraphicType="Rectangle" BoundingBox="74 90 15 50" RectangleType="8"/>'
    )
    rectangle = board.get(3)
    rectangle.dashed = True
    (native,) = compare(board).find(Graphic)
    assert native.rectangle_type == 8
    assert native.line_type is LineType.DASHED
    rectangle.radius = 3
    with pytest.raises(ValueError, match="numeric"):
        Session().solve(board.pages)
    assert native.rectangle_type == 8


@pytest.mark.parametrize(
    ("head", "tail"), tuple(product(("None", "Full", "HalfLeft", "HalfRight"), repeat=2))
)
def test_both_arrow_end_decorations_are_logical_inputs(head, tail):
    board = imported(
        f'<arrow id="5" Head3D="199 65 3" Tail3D="22 40 7" ArrowheadHead="{head}" '
        f'ArrowheadTail="{tail}" HeadSize="1350" ArrowheadCenterSize="800" '
        'ArrowheadWidth="375" ArrowheadType="Solid" ArrowShaftSpacing="210" '
        'ArrowEquilibriumRatio="69" LineType="Dashed" HashSpacing="4.75" alpha=".45"/>'
    )
    obj = board.get(5)
    assert obj.arrow_style.shape is HeadShape.SOLID
    assert obj.arrow_style.dimensions(False) == (13.5, 8, 3.75)
    assert (obj.arrow_style.gap, obj.arrow_style.ratio) == (2.1, 0.69)
    assert obj.pattern is LinePattern.DASHED
    obj.rotate(31)
    obj.scale(1.25)
    fresh = compare(board)
    (native,) = fresh.find(Arrow)
    assert (native.head_3d.z, native.tail_3d.z) == (3, 7)
    assert native.alpha == pytest.approx(0.45)
    assert native.hash_spacing == 4.75


@pytest.mark.parametrize(
    "ends",
    [
        'ArrowheadHead="Full"',
        'ArrowheadHead="HalfRight" ArrowheadTail="HalfRight" ArrowShaftSpacing="320"',
    ],
)
@pytest.mark.parametrize("edit", ["none", "drag", "parent_drag", "rotate", "scale", "length"])
def test_reprojected_straight_shafts_keep_saved_frames_and_inactive_axes(ends, edit):
    board = imported(
        '<group id="2"><group id="4"><arrow id="3" Head3D="150 90 0" Tail3D="30 90 0" '
        'BoundingBox="27 82 154 99" Center3D="76 90 1" MajorAxisEnd3D="196 90 2" '
        f'MinorAxisEnd3D="76 210 3" FillType="None" {ends}/></group></group>'
    )
    shaft = board.get(3)
    assert shaft.arrow_style.fill is FillStyle.CLEAR
    if edit == "drag":
        shaft.translate(2.613, 3.214)
    elif edit == "parent_drag":
        board.get(2).translate(2.613, 3.214)
    elif edit == "rotate":
        board.get(2).rotate(33)
    elif edit == "scale":
        shaft.scale(1.2)
    elif edit == "length":
        if isinstance(shaft, Stroke):
            shaft.end = (195, 107)
        else:
            shaft.length = 135
    retained = CDXMLDocument.from_string(board.to_cdxml()).get(3)
    fresh = Session().solve(board.pages)
    for doc in (fresh.to_document(), CDXMLDocument.from_string(fresh.to_cdxml())):
        (projected,) = doc.find(Arrow)
        assert projected.fill_type is retained.fill_type
        for field in ("bounding_box", "center_3d", "major_axis_end_3d", "minor_axis_end_3d"):
            assert astuple(getattr(projected, field)) == pytest.approx(
                astuple(getattr(retained, field)), abs=1e-8
            )


def _check_frame_cycle(board, owner, target, *, reopen):
    # A .6 pt shaft scaled by 1.25 has a half width of .375 pt. Its local
    # rounding must not flip when the baseline crosses a page-grid boundary.
    pivot = (25.62, 13.47)
    cycle = (
        lambda part: part.translate(2.613, 3.214),
        lambda part: part.rotate(33, origin=pivot),
        lambda part: part.scale(1.25, origin=pivot),
        lambda part: part.translate(2.613, 3.214),
        lambda part: part.translate(-2.613, -3.214),
        lambda part: part.scale(0.8, origin=pivot),
        lambda part: part.rotate(-33, origin=pivot),
        lambda part: part.translate(-2.613, -3.214),
    )
    original = board.to_document().get(target).bounding_box
    for action in cycle:
        action(board.get(owner))
        retained = board.to_document().get(target).bounding_box
        session = Session()
        rebuilt = session.solve(board.pages).to_document()
        item = rebuilt.get(session.object_id(board.get(target)))
        expected = pytest.approx(astuple(retained), rel=0, abs=1e-8)
        assert astuple(item.bounding_box) == expected
        if reopen:
            board = Canvas.from_string(board.to_cdxml(), unit="pt")
            assert astuple(board.to_document().get(target).bounding_box) == expected
    assert board.to_document().get(target).bounding_box == original


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize("owner", [2, 3], ids=["parent", "direct"])
@pytest.mark.parametrize(
    "component",
    [
        '<t id="3" p="32.001 61.004" BoundingBox="30 52 76 63"><s>Hello</s></t>',
        '<arrow id="3" Head3D="150 90 0" Tail3D="30.001 90.004 0" '
        'BoundingBox="27 82 154 99" ArrowheadHead="Full"/>',
        '<arrow id="3" Head3D="130 60 0" Tail3D="30 60 0" LineWidth="0.63" '
        'BoundingBox="27 52 134 69" ArrowheadHead="Full"/>',
        '<arrow id="3" Head3D="150 90 0" Tail3D="30.001 90.004 0" '
        'BoundingBox="27 82 154 99" ArrowheadHead="HalfLeft" ArrowheadTail="HalfLeft" '
        'ArrowShaftSpacing="300"/>',
    ],
    ids=["text", "arrow", "half-centipoint", "equilibrium"],
)
def test_frame_measurement_is_independent_of_translation_history(component, owner, reopen):
    board = imported(f'<group id="2"><group id="4">{component}</group></group>')
    _check_frame_cycle(board, owner, 3, reopen=reopen)


def test_nested_chemdraw_text_frame_moves_and_recovers_with_its_outer_group():
    source = (
        FIXTURES
        / "chemdraw/automated/25.5.0.5789-windows-x64/documents/document-nested-groups.cdxml"
    )
    _check_frame_cycle(Canvas.from_file(source, unit="pt"), 14630, 14640, reopen=True)


def test_paint_only_arrow_edits_do_not_reposition_labels_or_rewrite_head_geometry(monkeypatch):
    board = imported(
        '<arrow id="3" Head3D="170 80 0" Tail3D="30 80 0" ArrowheadHead="HalfLeft" '
        'ArrowheadTail="HalfLeft" ArrowShaftSpacing="320" FillType="None"/>'
    )
    pair = board.get(3)
    pair.label("step", side="above")
    board.layout()
    with monkeypatch.context() as hooks:
        hooks.setattr(Stack, "placement", lambda *_: pytest.fail("a caption was measured"))
        pair.arrow_style = replace(
            pair.arrow_style, fill=FillStyle.SHADED, mark=ShaftMark.HASH, dipole=True
        )
        native = board.to_document().get(3)
    assert native.head_size is None
    (other,) = compare(board).find(Arrow)
    assert native.fill_type is other.fill_type
    assert native.no_go is other.no_go
    assert native.dipole is other.dipole is True
    assert Canvas.from_string(board.to_cdxml()).get(3).arrow_style == pair.arrow_style


@pytest.mark.parametrize("pattern", list(LinePattern))
@pytest.mark.parametrize(
    "style",
    [
        ArrowStyle(HeadSide.NONE, HeadSide.FULL, HeadShape.HOLLOW, half_width=5),
        ArrowStyle(HeadSide.FULL, HeadSide.FULL, HeadShape.ANGLE, 10, 8.75, 2.5),
        ArrowStyle(HeadSide.HALF_RIGHT, HeadSide.HALF_LEFT, gap=2.5),
        ArrowStyle(HeadSide.NONE),
    ],
)
def test_authoring_fixed_and_adaptive_heads_survives_bending_and_straightening(pattern, style):
    board = Canvas(unit="pt")
    arrow = board.add_page(width=250, height=150).arrow((21, 68), (190, 80))
    board.layout()
    arrow.pattern = pattern
    arrow.arrow_style = style
    for sweep in (72, 0, -45):
        saved = Canvas.from_string(board.to_cdxml(), unit="pt")
        (recovered,) = saved.find(Stroke)
        assert recovered.arrow_style == style
        recovered.sweep = arrow.sweep = sweep
        assert svg_without_cdxml_ids(saved.to_svg()) == svg_without_cdxml_ids(board.to_svg())
        compare(board)


@pytest.mark.parametrize("head", ["", 'ArrowheadHead="None"', 'ArrowheadHead="Full"'])
def test_straightening_removes_the_entire_fitted_axis_before_the_next_bend(head):
    source = (
        '<arrow id="3" Head3D="150 90 4" Tail3D="30 90 7" BoundingBox="27 82 154 99" '
        'Center3D="76 90 1" MajorAxisEnd3D="196 90 2" MinorAxisEnd3D="76 210 3" '
        f"{head}/>"
    )

    def axis_depths(target):
        return target.center_3d.z, target.major_axis_end_3d.z, target.minor_axis_end_3d.z

    def cycle(mode):
        board = imported(source)
        original = svg_without_cdxml_ids(board.to_svg())
        board.get(3).sweep = 80
        if mode != "combined":
            assert axis_depths(board.to_document().get(3)) == (1, 2, 3)
        if mode == "reopen":
            board = Canvas.from_string(board.to_cdxml(), unit="pt")
        board.get(3).sweep = 0
        if mode in ("preview", "reopen"):
            assert svg_without_cdxml_ids(board.to_svg()) == original
            (straight,) = compare(board).find(Arrow)
            assert (
                straight.center_3d
                is straight.major_axis_end_3d
                is straight.minor_axis_end_3d
                is None
            )
        if mode == "reopen":
            board = Canvas.from_string(board.to_cdxml(), unit="pt")
        # A coalesced 80 -> 0 -> 80 still invalidates all removed axis depths.
        board.get(3).sweep = 80
        retained = board.to_document().get(3)
        (fresh,) = compare(board).find(Arrow)
        assert axis_depths(retained) == axis_depths(fresh) == (0, 0, 0)
        assert (retained.head_3d.z, retained.tail_3d.z) == (4, 7)
        return retained.bounding_box, retained.center_3d, svg_without_cdxml_ids(board.to_svg())

    expected = cycle("combined")
    for history in ("staged", "preview", "reopen"):
        assert cycle(history) == expected


@pytest.mark.parametrize("pattern", ["Dashed", "Wavy", "Bold"])
def test_legacy_line_pens_and_tail_coordinates_survive_a_new_target(pattern):
    board = imported(
        '<graphic id="3" GraphicType="Line" Head3D="200 70 4" Tail3D="10 30 2" '
        f'LineType="{pattern}" HashSpacing="4" LineWidth="0.9" BoldWidth="2.2" '
        'ArrowType="Resonance" HeadSize="1375"/>'
    )
    board.get(3).end = (190, 78)
    (rebuilt,) = compare(board).find(Graphic)
    assert astuple(rebuilt.head_3d) == pytest.approx((190, 78, 4))
    assert astuple(rebuilt.tail_3d) == pytest.approx((10, 30, 2))


def test_rounded_arc_guides_move_in_the_stroke_frame_until_an_exact_refit():
    board = imported(
        '<group id="2"><arrow id="3" Tail3D="40 49 8" Head3D="79.96 69.91 4" '
        'AngularSize="-93.4" Center3D="40 70 3" MajorAxisEnd3D="80 70 2" '
        'MinorAxisEnd3D="40 91 1"/></group>'
    )
    arc = board.get(3)
    assert arc.guide is not None
    board.get(2).rotate(37)
    arc.scale(1.5)
    (fresh,) = compare(board).find(Arrow)
    retained = board.to_document().get(3)
    for field in ("center_3d", "major_axis_end_3d", "minor_axis_end_3d"):
        assert astuple(getattr(fresh, field)) == pytest.approx(astuple(getattr(retained, field)))
    arc.end = (92, 75)
    assert arc.guide is None
    compare(board)


@pytest.mark.parametrize("preview", [False, True])
def test_equilibrium_spacing_tracks_the_ordinary_pen_independently(preview):
    board = Canvas(unit="pt")
    pair = board.add_page(width=240, height=160).equilibrium_arrow(at=(120, 80), length=95)
    pair.stroke_width = 1.2
    if preview:
        board.layout()
    pair.pattern = "bold"
    pair.stroke_width = 2.25
    pair.scale(1.5)
    pair.label("step", gap=4)
    (native,) = compare(board).find(Arrow)
    assert native.line_width == pytest.approx(1.8)
    assert native.bold_width == pytest.approx(3.375)


@pytest.mark.parametrize("preview", ["none", "layout", "reopen"])
def test_bold_head_edit_can_activate_a_dormant_ordinary_width(preview):
    board = imported(
        '<arrow id="3" Tail3D="15 90 0" Head3D="175 90 0" ArrowheadHead="Full" '
        'LineType="Bold" BoldWidth="2" LineWidth="0.85"/>'
    )
    board.get(3).scale(1.25)
    if preview == "layout":
        board.layout()
    elif preview == "reopen":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
    shaft = board.get(3)
    shaft.arrow_style = ArrowStyle(HeadSide.HALF_LEFT, HeadSide.HALF_LEFT, gap=3)
    shaft.scale(1.2)
    (native,) = compare(board).find(Arrow)
    assert native.line_width == pytest.approx(0.85 * 1.2)
    assert native.bold_width == pytest.approx(2 * 1.25 * 1.2)
    shaft.sweep = 35
    shaft.scale(0.8)
    (bent,) = compare(board).find(Arrow)
    assert bent.line_width == pytest.approx(native.line_width)


def test_equilibrium_group_and_auxiliary_caption_layers_are_independent():
    board = imported(
        '<group id="2" Z="4">'
        '<arrow id="3" Z="12" Head3D="170 80 0" Tail3D="30 80 0" '
        'ArrowheadHead="HalfRight" ArrowheadTail="HalfRight" ArrowShaftSpacing="410"/>'
        '<t id="4" p="100 60" Z="15"><s>front</s>'
        '<annotation Keyword="cdxml-om.side" Content="above"/></t>'
        '<t id="5" p="100 95" Z="9"><s>back</s>'
        '<annotation Keyword="cdxml-om.side" Content="below"/></t></group>'
    )
    pair = board.get(3)
    assert isinstance(pair, EquilibriumArrow)
    pair.label("new", side="above")
    group = compare(board).pages[0].groups[0]
    assert group.z == 4 and group.arrows[0].z == 12
    assert [t.z for t in group.texts] == [15, 9, 16]


def test_mixed_faces_fonts_soft_wraps_and_frame_corrections_survive_a_fresh_target():
    board = imported(
        '<t id="2" p="42 60" BoundingBox="42 49.95 91 76.25" LineHeight="auto" '
        'LineStarts="6" alpha=".85"><s font="4" face="5" alpha=".7">Alpha </s>'
        '<s face="0" size="12">Beta</s><s font="5" face="64">W</s></t>',
        defaults='CaptionFont="3" CaptionFace="2" CaptionSize="12"',
        resources='<fonttable><font id="3" name="Arial"/><font id="4" name="Times New Roman"/>'
        '<font id="5" name="Symbol"/></fonttable>',
    )
    title = board.get(2)
    a, b, c = title.lettering.spans
    assert a.font == "Times New Roman" and a.underline and a.bold and a.opacity == 0.7
    assert not b.italic and not b.bold
    assert c.text == "Ω" and title.lettering.paragraph.wraps == (6,)
    compare(board)
    title.size = 15
    compare(board)
    title.lettering = replace(title.lettering, bold=True)
    reopened = Canvas.from_string(board.to_cdxml(), unit="pt")
    for obj in (title, reopened.get(2)):
        obj.lettering = replace(obj.lettering, bold=False)
    assert board.to_svg() == reopened.to_svg()
    compare(board)


def test_new_rich_runs_preserve_local_faces_under_whole_caption_overrides():
    board = Canvas(unit="pt")
    spans = (Span("AΔΩ", bold=True), Span("x", underline=True, font="Bodoni", opacity=0.25))
    title = board.add_page(width=140, height=110).text(*spans, at=(14, 45), bold=True)
    other = Canvas.from_string(board.to_cdxml(), unit="pt")
    (copy,) = other.find(Text)
    assert copy.lettering.spans == title.lettering.spans
    for item in (title, copy):
        item.lettering = replace(item.lettering, bold=False)
    assert board.to_svg() == other.to_svg()
    compare(board)


def test_explicit_font_matching_the_automatic_substitution_survives_a_content_edit():
    board = Canvas(unit="pt")
    spans = (Span("base", font="Arial"), Span("Ω", font="Symbol"), Span("Δ"))
    title = board.add_page(width=140, height=110).text(*spans, at=(14, 45))
    other = Canvas.from_string(board.to_cdxml(), unit="pt")
    (copy,) = other.find(Text)
    assert copy.lettering.spans == spans
    title.value = copy.value = "αbaseΩΔ"
    assert board.to_svg() == other.to_svg()
    compare(board)


def test_paragraph_only_edits_can_override_the_page_line_height():
    board = imported(
        '<t id="2" p="42 40" CaptionLineHeight="variable" LineStarts="6"><s>Alpha Beta</s></t>',
        defaults='CaptionLineHeight="24"',
    )
    title = board.get(2)
    baseline = title.lettering.paragraph
    assert baseline.leading is Leading.VARIABLE
    compare(board)
    saved = board.to_svg()
    paragraph = Paragraph((6,), leading=0.8, opacity=0.75)
    title.lettering = replace(title.lettering, paragraph=paragraph)
    assert board.to_svg() != saved
    (native,) = compare(board).pages[0].texts
    assert native.alpha == 0.75 and native.line_height == 23
    title.lettering = replace(title.lettering, paragraph=baseline)
    assert board.to_svg() == saved
    compare(board)


def test_inactive_paragraph_defaults_survive_overrides_and_independent_rebuilds():
    board = imported(
        '<t id="3" p="32 61" BoundingBox="30 52 106 63" InterpretChemically="no" '
        'WordWrapWidth="70" Justification="Right" CaptionJustification="Center" '
        'LineHeight="15" CaptionLineHeight="variable"><s>Hello</s></t>'
    )
    title = board.get(3)
    style = title.lettering.paragraph
    assert style.chemical is False and style.default_flow is TextFlow.CENTER
    assert style.default_leading is Leading.VARIABLE
    title.translate(2.613, 3.214)
    retained = board.to_document().get(3)
    (native,) = compare(board).pages[0].texts
    assert astuple(native.bounding_box) == pytest.approx(astuple(retained.bounding_box), abs=1e-9)
    assert native.word_wrap_width == 70
    assert native.caption_line_height is retained.caption_line_height
    assert native.caption_justification is retained.caption_justification
    assert native.interpret_chemically is False
    revised = replace(style, chemical=True, default_flow=TextFlow.RIGHT, wrap_width_cm=2.54)
    title.lettering = replace(title.lettering, paragraph=revised)
    actual = board.to_document().get(3)
    assert actual.word_wrap_width == 72 and actual.interpret_chemically
    assert actual.caption_justification.value == "Right"
    compare(board)


def test_simultaneous_parent_scale_and_run_edit_preserve_the_subscript_baseline():
    board = imported(
        '<group id="2"><t id="3" p="119.41 110.47" '
        'BoundingBox="119.41 104.22 149.33 112.12" CaptionLineHeight="variable">'
        '<s size="7.45">R</s><s size="7.45" face="32">f</s>'
        '<s size="7.45"> = 0.59</s></t></group>'
    )
    parent, title = board.get(2), board.get(3)
    parent.rotate(35, origin=(5, 25))
    parent.scale(1.2, origin=(8, 3))
    title.rotate(12)
    title.scale(0.85)
    title.value = "abc" + title.value
    title.lettering = replace(title.lettering, bold=True)
    compare(board)
    assert {run.size for run in board.to_document().get(3).runs} == {7.599}


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize("motion", ["rotate", "scale", "append"])
def test_restacking_many_labels_publishes_one_set_of_related_targets(reopen, motion, monkeypatch):
    board = Canvas(unit="pt")
    pair = board.add_page(width=480, height=1900).equilibrium_arrow(at=(200, 900), length=80)
    for index in range(128):
        pair.label(str(index), side="above" if index % 2 else "below", size=6, gap=2)
    if reopen:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        (pair,) = board.find(EquilibriumArrow)
    board.to_svg()
    work = Counter()
    publish = Solver._publish
    placement = Stack.placement

    def watch(*args, **kwargs):
        work["published"] += 1
        return publish(*args, **kwargs)

    def observe(*args, **kwargs):
        work["placed"] += 1
        return placement(*args, **kwargs)

    with monkeypatch.context() as hooks:
        hooks.setattr(Solver, "_publish", watch)
        hooks.setattr(Stack, "placement", observe)
        if motion == "rotate":
            pair.rotate(32)
        elif motion == "append":
            pair.label("new", side="above", size=6, gap=2)
        else:
            pair.scale(1.2)
        board.layout()
    # Appending adds a member and its runs. Existing captions share the
    # same native target as the final shaft and all changed run sizes.
    if motion == "append":
        assert work["published"] <= 3
    else:
        assert work["published"] == 1
    assert work["placed"] == (1 if motion == "append" else 128)
    assert board.to_svg() == Canvas.from_string(board.to_cdxml()).to_svg()


@pytest.mark.parametrize("cause", ["parent", "slot"])
def test_related_targets_validate_the_entire_assignment_before_the_first_write(cause):
    board = imported(
        '<t id="2" p="50 40"><s>A</s></t><group id="3"><t id="4" p="20 20"><s>B</s></t></group>'
    )
    doc = board.to_document()
    saved = doc.to_string()
    target = GeometryModel()
    target.set(doc.get(2), POSITION, Point2D(80, 61))
    if cause == "parent":
        target.set(doc.get(4), POSITION, Point2D(70, 41))
    with pytest.raises(ValueError, match="single parent|undeclared"), doc.__cdxml_batch__():
        doc.__cdxml_project_geometry__(target, writes=(POSITION,) if cause == "parent" else (BOX,))
    assert doc.to_string() == saved


def test_plain_font_run_keeps_its_baseline_when_an_unrelated_trait_changes():
    board = imported(
        '<t id="2" p="25 35"><s font="3" size="10">CD3</s></t>',
        defaults='CaptionFace="97" CaptionFont="3" CaptionSize="10"',
        resources='<fonttable><font id="3" name="Arial"/></fonttable>',
    )
    title = board.get(2)
    assert title.lettering.spans[0] == Span("CD3")
    title.lettering = replace(title.lettering, italic=True)
    assert board.to_document().texts[0].runs[0].face == 2
    compare(board)
    title.lettering = replace(title.lettering, italic=False)
    assert not board.to_document().texts[0].runs[0].face
    compare(board)


def test_editing_a_mixed_caption_does_not_promote_its_sentinel_to_a_run_face():
    board = imported(
        '<t id="2" p="25 35" CaptionFace="65535"><s>CD3</s></t>',
        defaults='CaptionFace="1" CaptionFont="3" CaptionSize="10"',
        resources='<fonttable><font id="3" name="Arial"/></fonttable>',
    )
    title = board.get(2)
    assert title.lettering.bold and title.lettering.spans == (Span("CD3"),)
    title.lettering = replace(title.lettering, italic=True)
    assert board.to_document().texts[0].runs[0].face == 3
    compare(board)
