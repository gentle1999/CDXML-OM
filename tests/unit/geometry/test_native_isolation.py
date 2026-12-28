"""A read observes its drawing dependencies and preserves other pending edits."""

import pytest
from tests.paths import ROOT
from tests.unit.geometry.test_selection_constraints import check_save

from cdxml_om import BoundingBox, CDXMLDocument, MutationError, Point2D

_ARROW = '<arrow id="1" Head3D="20 1 1" Tail3D="1 1 1"/>'
_HIDDEN = '<group id="2"><arrow Visible="no" Head3D="5 5 0" Tail3D="12 5 0"/></group>'


@pytest.mark.parametrize("warm", [True, False])
@pytest.mark.parametrize("local_pen", [True, False])
def test_spectrum_observes_the_document_pen_before_serialization(warm, local_pen):
    source = ROOT / "examples" / "render_samples" / "probe_spectrum_sdk_required_fields.cdxml"
    doc = CDXMLDocument.from_file(source)
    if local_pen:
        doc.get(3).line_width = 4
        doc.to_string()
    if warm:
        doc.to_svg(strict=True)
    else:
        doc.clear_geometry_cache()
    doc.root.line_width = 1.5
    forward = doc.to_svg(strict=True)
    assert not doc.layout_pending
    assert 'stroke-width="1.5"' in forward
    assert CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True) == forward
    check_save(doc)


def test_rendering_a_cold_page_cannot_cache_a_pending_pen_as_the_original_style():
    doc = CDXMLDocument.from_string(
        '<CDXML LineWidth="1"><page><group id="1" BoundingBox="-0.5 -0.5 20.5 0.5">'
        '<graphic GraphicType="Line" BoundingBox="0 0 20 0"/></group></page>'
        '<page><t p="0 10"><s>other</s></t></page></CDXML>'
    )
    doc.root.line_width = 5
    doc.to_svg(page=2, strict=True)
    assert doc.layout_pending
    assert doc.get(1).bounding_box == BoundingBox(-2.5, -2.5, 22.5, 2.5)
    check_save(doc)


@pytest.mark.parametrize("cold", [False, True])
def test_inherited_label_reaches_only_its_consumers(cold):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="4" Element="8" p="14 7"/></fragment></page>'
        f"<page>{_HIDDEN}</page></CDXML>"
    )
    old = doc.to_svg(page=1, strict=True)
    if cold:
        doc.clear_geometry_cache()
    doc.get(2).geometry.rotate(25)
    doc.root.label_size = 18
    new = doc.to_svg(page=1, strict=True)
    assert old != new and doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    assert doc.root.label_size == 18
    assert doc.to_svg(page=1, strict=True) == new
    check_save(doc)


@pytest.mark.parametrize("change", ["add", "remove", "text", "rename", "group", "metadata"])
def test_old_controls_of_a_structural_edit_do_not_include_unrelated_siblings(change):
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><group id="8">{_ARROW}{_HIDDEN}'
        '<t id="3" p="10 10"><s>text</s></t>'
        '<arrow id="4" Head3D="50 15 1" Tail3D="30 25 1"/></group></page></CDXML>'
    )
    arrow = doc.get(1)
    arrow.geometry.head = (30, 9)
    doc.get(2).geometry.rotate(30)
    match change:
        case "add":
            doc.get(8).arrows.create(head_3d=(32, 10, 2), tail_3d=(20, 15, 1))
        case "remove":
            doc.delete(doc.get(4))
        case "text":
            doc.get(3).runs[0].content = "new"
        case "rename":
            doc.rename_id(doc.get(4), 40)
        case "group":
            doc.group(arrow, doc.get(4))
        case "metadata":
            arrow.annotations.create(keyword="memo", content="note")
    assert arrow.geometry.head == Point2D(30, 9)
    assert doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    assert arrow.geometry.head == Point2D(30, 9)
    check_save(doc)


def test_a_pending_container_motion_uses_the_original_membership():
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><group id="4">{_ARROW}</group>{_HIDDEN}</page></CDXML>'
    )
    host = doc.get(4)
    host.geometry.translate(4, 3)
    doc.get(2).geometry.rotate(30)
    child = host.arrows.create(head_3d=(34, 8, 0), tail_3d=(25, 8, 0))
    assert child.geometry.head == Point2D(34, 8)
    assert doc.get(1).geometry.head == Point2D(24, 4)
    assert doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    check_save(doc)


@pytest.mark.parametrize("read", ["typed", "raw"])
def test_observing_sheetless_settings_does_not_commit_a_pending_page(read):
    doc = CDXMLDocument.from_string(f"<CDXML><page>{_HIDDEN}</page></CDXML>")
    doc.get(2).geometry.rotate(25)
    doc.root.window_position = (8, 13)
    doc.root.print_margins = (2, 4, 8, 16)
    if read == "typed":
        assert doc.root.window_position == Point2D(8, 13)
        assert doc.root.print_margins == BoundingBox(2, 4, 8, 16)
    else:
        assert {"WindowPosition", "PrintMargins"} <= doc.root.raw_attributes.keys()
    assert doc.root.bounding_box is None and doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    assert doc.root.window_position == Point2D(8, 13)
    assert doc.root.print_margins == BoundingBox(2, 4, 8, 16)
    check_save(doc)


def test_a_later_pen_cannot_delay_an_earlier_control_or_observe_a_dormant_pivot():
    doc = CDXMLDocument.from_string(
        f'<CDXML LineWidth="1"><page>{_ARROW}</page><page>{_HIDDEN}</page></CDXML>'
    )
    doc.get(1).geometry.head = (45, 8)
    doc.get(2).geometry.rotate(25)
    doc.root.line_width = 3
    assert doc.get(1).geometry.head == Point2D(45, 8)
    svg = doc.to_svg(page=1, strict=True)
    assert doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    assert doc.root.line_width == 3 and doc.get(1).geometry.head == Point2D(45, 8)
    assert doc.to_svg(page=1, strict=True) == svg
    check_save(doc)


@pytest.mark.parametrize("pen_first", [False, True])
def test_a_hidden_stroke_still_reads_the_pen_at_its_own_scale_step(pen_first):
    doc = CDXMLDocument.from_string(
        f'<CDXML LineWidth="1"><page>{_ARROW}</page><page>{_HIDDEN}</page></CDXML>'
    )
    if pen_first:
        doc.root.line_width = 3
    doc.get(2).geometry.scale(2, origin=(0, 0), scale_strokes=True)
    if not pen_first:
        doc.root.line_width = 3
    doc.to_svg(page=1, strict=True)
    assert doc.get(2).arrows[0].line_width == (6 if pen_first else 2)
    check_save(doc)
