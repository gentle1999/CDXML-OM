"""A paper setting has no downstream dependency on the objects drawn on it."""

from __future__ import annotations

from xml.etree import ElementTree

import pytest

from cdxml_om import BoundingBox, CDXMLDocument, MutationError, Point2D
from cdxml_om.layout.logical import LogicalGeometry

_BODY = (
    '<page id="8" Width="120" Height="100" BoundingBox="0 0 120 100">'
    '<arrow id="1" Head3D="10 20 0" Tail3D="30 40 0"/>'
    '<group id="2"><arrow id="3" Visible="no" Head3D="100 200 0" Tail3D="300 400 0"/></group>'
    "</page>"
)


def _document(crop=False):
    frame = ' BoundingBox="-1 -1 120 140"' if crop else ""
    return CDXMLDocument.from_string(f"<CDXML{frame}>{_BODY}</CDXML>")


@pytest.mark.parametrize("crop", [False, True])
@pytest.mark.parametrize("view", ["typed", "presence", "attributes", "coordinates", "controller"])
def test_reading_the_paper_does_not_run_or_cancel_an_invalid_motion(crop, view, monkeypatch):
    doc = _document(crop)
    page = doc.pages[0]
    doc.get(2).geometry.rotate(25)
    page.width = 130
    page.bounds_in_parent = (4, 5, 134, 105)
    page.height = None

    def reject(*_args, **_kwargs):
        pytest.fail("reading paper ran a pending operation")

    with monkeypatch.context() as check:
        check.setattr(LogicalGeometry, "apply", reject)
        if view == "typed":
            assert page.width == 130
            assert page.height is None
            assert page.bounding_box == BoundingBox(0, 0, 120, 100)
            assert page.bounds_in_parent == BoundingBox(4, 5, 134, 105)
        if view == "presence":
            assert page.is_explicit(type(page).width)
            assert not page.is_explicit(type(page).height)
            assert page.is_explicit(type(page).bounds_in_parent)
            assert page.is_explicit(type(page).bounding_box)
        if view == "attributes":
            assert dict(page.raw_attributes) == {
                "id": "8",
                "Width": "130.0",
                "BoundingBox": "0 0 120 100",
                "BoundsInParent": "4.0 5.0 134.0 105.0",
            }
        if view == "coordinates":
            assert {c.slot.name: c.value for c in page.geometry.coordinates} == {
                "bounding_box": BoundingBox(0, 0, 120, 100),
                "bounds_in_parent": BoundingBox(4, 5, 134, 105),
            }
        if view == "controller":
            assert page.geometry.controlled_by is page
            assert page.geometry.parent_space == page.geometry.page_space
        assert doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()


@pytest.mark.parametrize("field", ["width", "height", "bounds_in_parent", "bounding_box"])
def test_paper_assignment_does_not_join_two_independent_motions(field):
    doc = _document()
    page, arrow = doc.pages[0], doc.get(1)
    arrow.geometry.translate(4, 7)
    doc.get(2).geometry.rotate(25)
    value = 190 if field in ("width", "height") else BoundingBox(0, 0, 190, 140)
    setattr(page, field, value)
    assert page.geometry.local_space == page.geometry.page_space
    assert arrow.geometry.head == Point2D(14, 27)
    assert doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.flush()
    reopened = CDXMLDocument.from_string(doc.to_string())
    assert getattr(reopened.pages[0], field) == value
    assert reopened.get(1).geometry.head == Point2D(14, 27)


@pytest.mark.parametrize("warm", [False, True])
def test_repeated_flush_rollback_and_save_preserve_pending_attribute_order(warm):
    doc = CDXMLDocument.from_string("<CDXML><page/></CDXML>")
    page = doc.pages[0]
    page.width = 90
    page.height = 102
    if warm:
        doc.flush()
    page.bounds_in_parent = (5, 6, 95, 108)
    expected = tuple(page.raw_attributes.items())
    assert doc.layout_pending
    with doc.transaction() as tx:
        page.width = 93
        tx.flush()
        page.bounds_in_parent = None
        page.bounding_box = (0, 0, 93, 102)
        queued = tuple(page.raw_attributes.items())
        tx.flush()
        assert tuple(page.raw_attributes.items()) == queued
        tx.rollback()
    assert doc.layout_pending
    assert tuple(page.raw_attributes.items()) == expected
    assert tuple(ElementTree.fromstring(doc.to_string()).find("page").items()) == expected


@pytest.mark.parametrize("field", ["BoundingBox", "BoundsInParent"])
def test_cell_placement_still_observes_table_motion_while_dimensions_are_fixed(field):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><table id="2">'
        f'<page id="3" Width="80" Height="60" {field}="100 50 180 110">'
        '<fragment><n id="4" p="5 10"/></fragment></page></table></page></CDXML>'
    )
    cell = doc.get(3)
    doc.get(2).geometry.translate(15, 25)
    assert (cell.width, cell.height) == (80, 60)
    assert doc.layout_pending
    placement = BoundingBox(115, 75, 195, 135)
    assert (cell.bounds_in_parent or cell.bounding_box) == placement
    assert doc.get(4).geometry.absolute_position == Point2D(120, 85)
    assert doc.to_svg(strict=True) == CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True)


@pytest.mark.parametrize("paper_first", [True, False])
def test_an_authored_crop_observes_the_paper_size_at_the_time_of_the_motion(paper_first):
    def run(ordered):
        doc = CDXMLDocument.from_string(f'<CDXML BoundingBox="0 0 120 100">{_BODY}</CDXML>')
        page = doc.pages[0]
        if paper_first:
            page.width = 135
        if ordered:
            doc.flush()
        doc.get(1).geometry.translate(90, 7)
        if ordered:
            doc.flush()
        if not paper_first:
            page.width = 135
        assert page.width == 135
        assert page.raw_attributes["Width"] == "135.0"
        doc.clear_geometry_cache()
        return doc.root.bounding_box, doc.to_string(), doc.to_svg(strict=True)

    assert run(False) == run(True)


def test_the_offset_of_a_caption_with_real_text_waits_for_its_baseline():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group><graphic GraphicType="Line" BoundingBox="0 0 50 0"/>'
        '<objecttag id="10" Name="T" Tracking="yes" PositioningType="offset" '
        'PositioningOffset="2 4"><t id="8" p="27 4"><s>A</s></t></objecttag>'
        "</group></page></CDXML>"
    )
    doc.get(8).position = (32, 10)
    assert doc.get(10).positioning_offset == Point2D(7, 10)
    doc.clear_geometry_cache()
    assert doc.get(8).position == Point2D(32, 10)
    assert CDXMLDocument.from_string(doc.to_string()).get(10).positioning_offset == Point2D(7, 10)
