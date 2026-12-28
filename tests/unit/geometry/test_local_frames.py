"""Reference frames are logical inputs. Ink centers remain live measurements."""

from __future__ import annotations

from dataclasses import astuple, replace

import pytest
from tests.paths import FIXTURES
from tests.unit.geometry.test_selection_constraints import LABEL, check_save

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.svg import render_page

LINE = '<graphic id="2" GraphicType="Line" BoundingBox="0 0 40 0"/>'
SIBLING = '<graphic id="3" GraphicType="Line" BoundingBox="80 0 120 0"/>'
SINGLE = f'<CDXML><page><group id="1">{LINE}</group></page></CDXML>'


@pytest.mark.parametrize("history", ["open", "inverse", "reopen", "turn", "scale"])
@pytest.mark.parametrize("basis", ["first-write", "read-first", "frozen"])
def test_local_position_has_one_definition_before_and_after_a_gesture(history, basis):
    doc = CDXMLDocument.from_string(SINGLE)
    if history in ("inverse", "reopen"):
        doc.get(1).geometry.translate(10, 0)
        _ = doc.get(2).geometry.head
        doc.get(1).geometry.translate(-10, 0)
        if history == "reopen":
            doc = CDXMLDocument.from_string(doc.to_string())
    elif history == "turn":
        doc.get(1).geometry.rotate(90, origin=(20, 0))
    elif history == "scale":
        doc.get(1).geometry.scale(1.5, origin=(20, 0))

    group, line = doc.get(1), doc.get(2)
    if basis == "frozen":
        frozen = group.geometry.set_local_origin()
        line.geometry.in_space(frozen).position = (15, 4)
    else:
        frozen = None if basis == "first-write" else line.geometry.parent_space
        line.geometry.relative_position = (15, 4)
    assert line.geometry.relative_position == Point2D(15, 4)
    expected = {"turn": (16, 15), "scale": (42.5, 6)}.get(history, (35, 4))
    assert line.geometry.position == Point2D(*expected)
    assert astuple(group.geometry.position) == pytest.approx(expected, rel=0, abs=1e-12)
    assert group.geometry.local_space == line.geometry.parent_space
    assert group.geometry.local_space.origin == Point2D(20, 0)
    if frozen:
        assert line.geometry.in_space(frozen).position == Point2D(15, 4)
    check_save(doc)
    assert line.geometry.relative_position == Point2D(15, 4)


def test_default_pivot_still_follows_the_ink_while_parent_axes_follow_the_group():
    doc = CDXMLDocument.from_string(SINGLE)
    group, child = doc.get(1), doc.get(2)
    start = child.geometry.parent_space
    child.geometry.relative_position = (15, 4)
    group.geometry.rotate(90)
    assert child.geometry.position == Point2D(35, 4)
    assert child.geometry.relative_position == Point2D(15, 4)
    group.geometry.translate(9, 7)
    assert child.geometry.position == Point2D(44, 11)
    assert child.geometry.relative_position == Point2D(15, 4)
    assert child.geometry.in_space(start).position == Point2D(24, 11)
    assert group.geometry.local_space.origin == Point2D(48, -4)
    check_save(doc)


def test_established_axes_ignore_member_edits_and_include_pending_parent_transforms():
    doc = CDXMLDocument.from_string(
        SINGLE.replace(LINE, '<group id="4">' + LINE + "</group>" + SIBLING)
    )
    outer, inner, line = doc.get(1), doc.get(4), doc.get(2)
    original = inner.geometry.set_local_origin()
    outer_space = outer.geometry.set_local_origin()
    line.geometry.translate(30, 10)
    assert inner.geometry.local_space == line.geometry.parent_space == original
    assert outer.geometry.local_space == outer_space
    assert doc.layout_pending

    outer.geometry.translate(7, -2)
    assert inner.geometry.local_space.origin == Point2D(27, -2)
    assert not doc.layout_pending
    inner.geometry.rotate(90, origin=(27, -2))
    assert line.geometry.parent_space.degrees == 90
    assert not doc.layout_pending
    assert line.geometry.relative_position == Point2D(30, 10)
    check_save(doc)


@pytest.mark.parametrize("read", ["parent", "group", "none"])
def test_first_local_write_includes_preceding_siblings_and_later_reads_skip_them(read):
    doc = CDXMLDocument.from_string(SINGLE.replace(LINE, LINE + SIBLING))
    group, line, peer = doc.get(1), doc.get(2), doc.get(3)
    peer.geometry.translate(40, 0)
    if read == "parent":
        assert line.geometry.parent_space.origin == Point2D(80, 0)
    if read == "group":
        assert group.geometry.local_space.origin == Point2D(80, 0)
    line.geometry.relative_position = (5, 8)
    assert line.geometry.position == Point2D(85, 8)
    assert not doc.layout_pending
    peer.geometry.translate(40, 0)
    assert line.geometry.relative_position == Point2D(5, 8)
    assert doc.layout_pending
    assert peer.geometry.position == Point2D(180, 0)
    assert line.geometry.parent_space.origin == Point2D(80, 0)
    assert group.geometry.position != group.geometry.local_space.origin


def test_group_creation_fixes_the_origin_even_before_the_first_local_read():
    doc = CDXMLDocument.from_string(f"<CDXML><page>{LINE}{SIBLING}</page></CDXML>")
    line, peer = doc.get(2), doc.get(3)
    group = doc.group(line, peer)
    line.geometry.translate(30, 0)
    assert group.geometry.position == Point2D(75, 0)
    assert peer.geometry.relative_position == Point2D(40, 0)
    assert group.geometry.local_space.origin == Point2D(60, 0)
    check_save(doc)


@pytest.mark.parametrize("mode", ["auto", "offset"])
def test_caption_on_a_bond_with_a_hidden_endpoint_still_follows_its_midpoint(mode):
    xml = (
        LABEL.replace(
            '<graphic id="1" GraphicType="Line" BoundingBox="0 0 50 0"/>',
            '<fragment id="7"><n id="1" p="0 0"/><n id="2" p="50 0" Visible="no"/>'
            '<b id="3" B="1" E="2">',
        )
        .replace("</objecttag>", "</objecttag></b></fragment>")
        .replace('Type="offset"', f'Type="{mode}"')
    )
    doc = CDXMLDocument.from_string(xml)
    doc.get(5).geometry.translate(10, 40)
    assert doc.get(8).position == Point2D(37, 44)
    doc.get(2).geometry.translate(6, -2)
    assert doc.get(8).position == Point2D(40, 43)
    # The file intentionally suppresses one endpoint, so strict SVG reports it.
    xml, svg = doc.to_string(), doc.to_svg()
    doc.clear_geometry_cache()
    assert doc.to_svg() == CDXMLDocument.from_string(xml).to_svg() == svg


def test_nested_frame_can_trim_a_fixed_caption_without_reversing_its_extrema():
    xml = (
        '<CDXML><page><group id="9" BoundingBox="0 0 100 100">'
        '<fragment id="7" BoundingBox="-2 -2 52 52"><n id="1" p="0 0" Element="8">'
        '<t p="-4 3" BoundingBox="-4 -6 4 4"><s>O</s></t></n>'
        '<n id="2" p="50 0"/><n id="8" p="25 50"/><b B="1" E="2"/>'
        '<objecttag Name="T" PositioningType="absolute"><t id="4" p="27 29" '
        'BoundingBox="27 20 34 31"><s>A</s></t></objecttag>'
        "</fragment></group></page></CDXML>"
    )
    doc = CDXMLDocument.from_string(xml)
    host = doc.get(9)
    host.geometry.position = (-33, 15)
    assert astuple(host.geometry.position) == pytest.approx((-33, 15), abs=0.005)
    assert doc.get(4).position == Point2D(27, 29)
    check_save(doc)


def test_immovable_target_rejects_an_edit_and_preserves_the_previous_revision():
    xml = LABEL.replace('<graphic id="1" GraphicType="Line" BoundingBox="0 0 50 0"/>', "")
    doc = CDXMLDocument.from_string(xml.replace('Type="offset"', 'Type="absolute"'))
    group = doc.get(5)
    original = doc.to_string(), doc.to_svg(strict=True), doc.geometry_version
    group.geometry.position = (100, 100)
    with pytest.raises(MutationError, match="position"):
        _ = group.geometry.position
    assert not doc.layout_pending
    doc.clear_geometry_cache()
    assert (doc.to_string(), doc.to_svg(strict=True), doc.geometry_version) == original


@pytest.mark.parametrize(("sample", "edge_id"), [("FigS27", 81930), ("FigS31", 82246)])
def test_restoring_the_outermost_member_restores_the_authored_document_margin(sample, edge_id):
    doc = CDXMLDocument.from_file(FIXTURES / f"literature/feng-2026/{sample}.cdxml")
    box = doc.root.bounding_box
    doc.root.bounding_box = replace(box, right=box.right + 20)
    page, edge = doc.pages[0], doc.get(edge_id)
    expected = doc.root.bounding_box, render_page(page).bounds, doc.to_svg(strict=True)
    edge.geometry.translate(40, 0)
    page.geometry.translate(10, 7)
    doc.clear_geometry_cache()
    page.geometry.translate(-10, -7)
    edge.geometry.translate(-40, 0)
    assert (doc.root.bounding_box, render_page(page).bounds, doc.to_svg(strict=True)) == expected
    check_save(doc)


@pytest.mark.parametrize("field", ["position", "absolute_position", "relative_position"])
@pytest.mark.parametrize("with_tag", [False, True])
def test_rounding_one_axis_keeps_the_other_inside_tolerance(field, with_tag):
    # An annotation requires a component solve. An unadorned fragment can keep
    # its original controls even when one coordinate needs another measurement.
    tag = '<objecttag Name="T"/>' if with_tag else ""
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment id="5"><n id="1" p="-10 5"/><n id="2" p="40 0"/>'
        f'<b B="1" E="2"/>{tag}</fragment></page></CDXML>'
    )
    fragment = doc.get(5)
    for point in [(121.386, 100.936), (31.858, 119.796)]:
        setattr(fragment.geometry, field, point)
        actual = getattr(fragment.geometry, field)
        assert astuple(actual) == pytest.approx(point, abs=0.005, rel=0)
        if not with_tag:
            assert not list(doc._fields.layout.model.scene.entries())
    assert doc.get(1).position == Point2D(6.862, 122.297)
    check_save(doc)


def test_crop_and_child_share_the_same_projection_across_cache_eviction():
    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="-30 -40 150 130"><page><group id="9">'
        '<group id="8" BoundingBox="-12 -25 87 56">'
        '<graphic GraphicType="Line" BoundingBox="30 20 45 20"/></group>'
        '<graphic GraphicType="Line" BoundingBox="100 30 120 30"/></group></page></CDXML>'
    )
    inner = doc.get(8)
    inner.geometry.relative_position = (100 + 1 / 3, 89 + 1 / 3)
    assert inner.bounding_box is not None
    doc.get(9).geometry.translate(10, -8)
    inner.geometry.relative_position = (110 + 1 / 3, 97 + 1 / 3)
    # Reapplying the gesture to a projected box loses the last digits.
    assert doc.root.bounding_box.bottom == inner.bounding_box.bottom
    check_save(doc)
