"""Persistent groups, temporary selections and local coordinate systems."""

from __future__ import annotations

import pytest
from tests.unit.layout.faults import observe_placements
from tests.unit.svg.support import COLLECTED

from cdxml_om import (
    Bond,
    BoundingBox,
    CDXMLDocument,
    Fragment,
    Group,
    MutationError,
    Node,
    ObjectDeletionError,
    ObjectTag,
    Page,
    Point2D,
    Table,
    Text,
)
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.geometry import CoordinateSpace, resolve_page

MEMBERS = (
    '<CDXML><page id="1"><fragment id="2"><n id="3" p="10 20"/><n id="4" p="50 20"/>'
    '<b id="5" B="3" E="4"/></fragment><t id="6" p="20 60"><s>title</s></t>'
    '<t id="7" p="70 80"><s>other</s></t></page></CDXML>'
)


def test_persistent_group_and_ungroup_keep_live_handles_members_and_reference_indexes():
    doc = CDXMLDocument.from_string(MEMBERS)
    page = doc.pages[0]
    before = doc.to_string()
    fragment = doc.get(Fragment, 2)
    a, b = fragment.nodes
    title, other = doc.texts
    handle = a.geometry
    groups = doc.groups
    page_texts = page.texts
    original = doc.to_svg(strict=True)
    group = doc.group(title, fragment)
    assert group.children == (fragment, title)
    assert list(groups) == [group]
    assert list(page_texts) == [other]
    assert doc.get(Group, group.id) is group
    assert handle.absolute_position == Point2D(10, 20)
    assert group.bounding_box == group.geometry.bounds
    assert doc.to_svg(strict=True) == original
    assert doc.get(Bond, 5).end is b and doc.references_to(b)[0].source is doc.get(Bond, 5)
    assert not doc.validate().errors
    assert doc.ungroup(group) == (fragment, title)
    assert group.parent is None and not groups
    assert list(page_texts) == [title, other]
    assert doc.to_string() == before
    group = doc.group(fragment, title)
    outer = doc.group(other, group)
    assert outer.groups[0] is group
    outer.geometry.translate(2, 5)
    assert doc.get(Node, 3) is a and handle.position == Point2D(12, 25)
    assert other.geometry.position == Point2D(72, 85)
    restored = CDXMLDocument.from_string(doc.to_string())
    assert restored.to_svg(strict=True) == doc.to_svg(strict=True)
    assert restored.pages[0].groups[0].groups[0].fragments[0].nodes[0].position == a.position
    doc.ungroup(outer)
    doc.ungroup(group)
    assert title.position == Point2D(22, 65)
    assert page.children == (fragment, title, other)
    assert handle.position == Point2D(12, 25)


def test_grouping_keeps_extensions_and_ungrouping_promotes_comments_and_text():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group id="8">\n<!-- inner --><t p="1 2"><s>T</s></t>'
        '<vendor extra="x"/><?probe test?></group>\n<t p="0 0"/></page></CDXML>'
    )
    group = doc.groups[0]
    doc.ungroup(group)
    assert '<page>\n<!-- inner --><t p="1 2"><s>T</s></t><vendor extra="x"/>' in doc.to_string()
    assert '<?probe test?>\n<t p="0 0"/>' in doc.to_string()


@pytest.mark.parametrize("operation", ["translate", "rotate", "scale"])
def test_h02_grouped_hydrogen_bond_controls_its_two_external_atoms_once(operation):
    source = COLLECTED.parent / "controls/saved/H02.cdxml"
    doc = CDXMLDocument.from_file(source)
    direct = CDXMLDocument.from_file(source)
    bond = doc.get(Bond, 10)
    group = doc.group(bond)
    neighbor = doc.get(Node, 3)
    before = neighbor.position
    expected = direct.get(Bond, 10)
    if operation == "translate":
        group.geometry.translate(6, -4)
        expected.geometry.translate(6, -4)
    elif operation == "rotate":
        doc.geometry(bond.begin, group).rotate(90, origin=(249.5, 260))
        expected.geometry.rotate(90, origin=(249.5, 260))
    else:
        doc.geometry(group, bond.end).scale(1.5, origin=(249.5, 260))
        expected.geometry.scale(1.5, origin=(249.5, 260))
    assert neighbor.position == before
    assert bond.geometry.tail == expected.geometry.tail
    assert bond.geometry.head == expected.geometry.head
    assert group.bounding_box == group.geometry.bounds
    assert not doc.validate().errors
    restored = CDXMLDocument.from_string(doc.to_string())
    assert restored.to_svg(strict=True) == doc.to_svg(strict=True) == direct.to_svg(strict=True)
    assert doc.ungroup(group) == (bond,)
    assert doc.to_svg(strict=True) == direct.to_svg(strict=True)


def test_disallowed_members_missing_targets_and_referenced_containers_are_atomic():
    doc = CDXMLDocument.from_string(MEMBERS)
    f = doc.get(Fragment, 2)
    page = doc.pages[0]
    table = page.tables.create()
    saved = doc.to_string()
    for items in [(), (table,), (f, f), (f, f.nodes[0]), (f.nodes[0], f.nodes[1])]:
        with pytest.raises(MutationError):
            doc.group(*items)
        assert doc.to_string() == saved
    group = doc.group(f)
    step = page.reaction_schemes.create().reaction_steps.create(reactants=(group,))
    saved = doc.to_string()
    with pytest.raises(ObjectDeletionError) as error:
        doc.ungroup(group)
    assert error.value.references[0].source is step
    assert doc.to_string() == saved
    step.reactants = (f,)
    assert doc.ungroup(group) == (f,)
    assert step.reactants == (f,)


@pytest.mark.parametrize("promote", [True, False])
def test_failed_grouping_restores_tree_order_and_id_reservations(monkeypatch, promote):
    doc = CDXMLDocument.from_string(MEMBERS)
    page = doc.pages[0]
    f, t = doc.get(Fragment, 2), doc.get(Text, 6)
    group = doc.group(f, t) if promote else None
    before = doc.to_string()
    contents = page.children
    # Fail after the members have moved. The entire tree and all indexes must return.
    with monkeypatch.context() as local:

        def stop(*args):
            raise RuntimeError("forced failure")

        if promote:
            local.setattr(ObjectRegistry, "unindex_subtree", stop)
        else:
            observe_placements(local, stop)
        with pytest.raises(MutationError, match="rolled back"):
            if promote:
                doc.ungroup(group)
            else:
                doc.group(f, t)
    assert before == doc.to_string() and page.children == contents
    assert doc.get(Fragment, 2) is f and doc.get(Text, 6) is t
    assert doc.references_to(f.nodes[0])[0].source is doc.get(Bond, 5)
    if promote:
        assert doc.ungroup(group) == (f, t)
    else:
        reference = CDXMLDocument.from_string(MEMBERS)
        expected = reference.group(reference.get(Fragment, 2), reference.get(Text, 6))
        assert doc.group(f, t).id == expected.id


def test_group_and_fragment_are_not_additional_page_translations():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group BoundingBox="0 0 100 100"><fragment BoundingBox="10 20 80 60">'
        '<n p="10 20"/><n p="80 60"/><n p="30 40"/></fragment></group></page></CDXML>'
    )
    group = doc.groups[0]
    fragment = group.fragments[0]
    n = fragment.nodes[-1]
    assert n.geometry.position == n.geometry.absolute_position == Point2D(30, 40)
    assert fragment.geometry.position == Point2D(45, 40)
    assert n.geometry.relative_position == Point2D(-15, 0)
    n.geometry.relative_position = (3, 4)
    assert n.position == Point2D(48, 44)
    assert n.geometry.relative_position == Point2D(3, 4)
    reference = fragment.geometry.local_space
    assert isinstance(reference, CoordinateSpace)
    group.geometry.translate(100, 200)
    assert n.geometry.relative_position == Point2D(3, 4)
    assert n.geometry.position_in(reference) == Point2D(103, 204)
    assert n.geometry.absolute_position == Point2D(148, 244)
    n.geometry.set_position_in(reference, (108, 203))
    assert n.position == Point2D(153, 243)


def test_nested_cell_absolute_coordinates_transform_once_and_survive_reload():
    doc = CDXMLDocument.from_string(
        '<CDXML><page id="1" BoundingBox="-10 -10 500 800"><table id="2">'
        '<page id="3" BoundsInParent="100 50 180 110"><table id="4">'
        '<page id="5" BoundsInParent="10 20 50 50"><fragment id="6">'
        '<n id="7" p="5 10"/></fragment></page></table></page></table></page></CDXML>'
    )
    node = doc.get(Node, 7)
    table = doc.get(Table, 2)
    sheet = doc.pages[0]
    cell = doc.get(Page, 5)
    assert node.geometry.page_space.root is sheet
    assert node.geometry.page_space.origin == Point2D(110, 70)
    assert node.geometry.absolute_position == Point2D(115, 80)
    node.geometry.absolute_position = (118, 77)
    assert node.position == Point2D(8, 7)
    assert node.geometry.position_in(cell.geometry.local_space) == Point2D(8, 7)
    table.geometry.translate(15, 25)
    assert node.position == Point2D(8, 7)
    assert cell.bounds_in_parent == BoundingBox(10, 20, 50, 50)
    assert node.geometry.absolute_position == Point2D(133, 102)
    sheet.geometry.scale(2, origin=(0, 0))
    assert node.position == Point2D(16, 14)
    assert node.geometry.absolute_position == Point2D(266, 204)
    sheet.geometry.rotate(90, origin=(0, 0))
    assert node.geometry.absolute_position == Point2D(-204, 266)
    assert sheet.bounding_box == BoundingBox(-10, -10, 500, 800)
    assert resolve_page(sheet).cells[doc.get(Page, 3)].cells[cell][node].anchor == node.position
    other = CDXMLDocument.from_string(doc.to_string())
    assert other.get(Node, 7).geometry.absolute_position == Point2D(-204, 266)
    assert doc.to_svg(strict=True) == other.to_svg(strict=True)
    saved = doc.to_string()
    with pytest.raises(MutationError, match="quarter turns"):
        sheet.geometry.rotate(28)
    assert doc.to_string() == saved


def test_unrelated_pages_and_private_definitions_have_independent_origins():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="0 0"><fragment>'
        '<n id="2" p="5 7"/></fragment></n></fragment></page>'
        '<page><fragment><n id="3" p="10 2"/></fragment></page></CDXML>'
    )
    a, b, c = doc.find(Node)
    doc.pages[0].geometry.translate(5, 5)
    assert a.position == Point2D(5, 5)
    assert b.position == Point2D(5, 7) and c.position == Point2D(10, 2)
    for other in (b, c):
        with pytest.raises(MutationError, match="different pages"):
            a.geometry.set_position_in(other.geometry.page_space, (50, 50))
        with pytest.raises(MutationError, match="coordinate space"):
            doc.geometry(a, other).translate(1, 2)


def test_offset_is_a_vector_absolute_annotations_stay_fixed():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n p="10 20" id="2">'
        '<objecttag Name="note" Tracking="yes" PositioningType="offset" PositioningOffset="3 4">'
        '<t p="13 24" BoundingBox="13 18 25 24"><s>X</s></t></objecttag>'
        '<objecttag Name="other" Tracking="yes" PositioningType="absolute">'
        '<t p="50 40"><s>Y</s></t></objecttag>'
        "</n></fragment></page></CDXML>"
    )
    tag, fixed = doc.find(ObjectTag)
    atom = doc.get(Node, 2)
    tag.geometry.relative_position = (6, 7)
    assert tag.positioning_offset == Point2D(6, 7)
    assert tag.texts[0].position == Point2D(16, 27)
    atom.geometry.translate(5, 10)
    assert tag.geometry.relative_position == Point2D(6, 7)
    assert tag.texts[0].position == Point2D(21, 37)
    atom.geometry.rotate(90, origin=(0, 0))
    assert tag.positioning_offset == Point2D(-7, 6)
    assert tag.texts[0].position == tag.geometry.absolute_position == Point2D(-37, 21)
    assert fixed.texts[0].position == Point2D(50, 40)


def test_temporary_selection_uses_nearest_common_parent_including_its_saved_margins():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group BoundingBox="0 0 100 100"><fragment BoundingBox="0 0 80 80">'
        '<n p="0 0"/><n p="80 80"/><n p="30 40"/><n p="40 50"/></fragment>'
        '<fragment BoundingBox="80 40 90 50"><n p="85 45"/></fragment></group></page></CDXML>'
    )
    group = doc.groups[0]
    left, right = group.fragments
    a, b = left.nodes[-2:]
    selection = doc.geometry(a, b)
    assert selection.position == Point2D(35, 45)
    assert selection.relative_position == Point2D(-5, 5)
    selection.relative_position = (5, 0)
    assert (a.position, b.position) == (Point2D(40, 35), Point2D(50, 45))
    mixed = doc.geometry(right.nodes[0], a)
    assert mixed.parent_space == group.geometry.local_space
    assert mixed.relative_position == Point2D(12.5, -10)
    assert a.parent is left


def test_cross_cell_selection_rotates_about_shared_point_while_cells_stay_fixed():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><table><page BoundsInParent="100 50 300 150"><table>'
        '<page BoundsInParent="0 0 100 100"><fragment>'
        '<n id="1" p="30 35" NodeType="ExternalConnectionPoint"/></fragment></page>'
        '<page BoundsInParent="100 0 200 100"><fragment>'
        '<n id="2" p="70 65" NodeType="ExternalConnectionPoint"/></fragment></page>'
        "</table></page></table></page></CDXML>"
    )
    table, inner = doc.find(Table)
    a, b = doc.find(Node)
    prior = [c.bounds_in_parent for c in doc.find(Page)]
    pair = doc.geometry(b, a)
    assert pair.page_space == table.pages[0].geometry.page_space
    assert pair.parent_space == inner.geometry.local_space
    assert pair.absolute_bounds == BoundingBox(130, 85, 270, 115)
    assert pair.position == Point2D(100, 50)
    assert pair.absolute_position == Point2D(200, 100)
    assert pair.relative_position == Point2D(0, 0)
    pair.rotate(90)
    assert a.geometry.absolute_position == Point2D(215, 30)
    assert b.geometry.absolute_position == Point2D(185, 170)
    assert a.position == Point2D(115, -20)
    assert b.position == Point2D(-15, 120)
    pair.relative_position = (10, 5)
    assert pair.absolute_position == Point2D(210, 105)
    pair.scale(0.5)
    assert pair.absolute_bounds == BoundingBox(202.5, 70, 217.5, 140)
    assert [c.bounds_in_parent for c in doc.find(Page)] == prior
    doc.geometry(a, table, b).translate(3, 9)
    assert pair.absolute_position == Point2D(213, 114)
    assert CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True) == doc.to_svg(strict=True)


def test_reusable_coordinate_space_for_endpoints_curve_points_frames_and_rotation_origins():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><table><page BoundsInParent="100 200 200 300">'
        '<arrow Head3D="30 10 1" Tail3D="10 10 2"/>'
        '<curve CurvePoints="5 10 10 10 10 30 30 30 30 10 35 10"/>'
        "</page></table></page><page/></CDXML>"
    )
    table = doc.find(Table)[0]
    cell = table.pages[0]
    arrow = cell.arrows[0]
    curve = cell.curves[0]
    outer = doc.pages[0].geometry.page_space
    assert cell.geometry.page_space.absolute == outer
    absolute = arrow.geometry.in_space(outer)
    assert absolute.head == Point2D(130, 210)
    assert absolute.tail == Point2D(110, 210)
    assert absolute.bounds == arrow.geometry.absolute_bounds == absolute.absolute_bounds
    absolute.head = (140, 210)
    absolute.tail = (120, 210)
    assert arrow.geometry.head == Point2D(40, 10)
    assert arrow.geometry.tail == Point2D(20, 10)
    assert absolute.absolute_position == absolute.position == Point2D(130, 210)
    absolute.rotate(90, origin=(120, 210))
    assert absolute.head == Point2D(120, 230)
    assert arrow.geometry.tail == Point2D(20, 10)
    reference = outer.at((120, 210))
    local = absolute.in_space(reference)
    assert local.tail == Point2D(0, 0) and local.head == Point2D(0, 20)
    local.scale(0.5, origin=(0, 0))
    assert absolute.head == Point2D(120, 220)
    assert local.absolute_position == Point2D(120, 215)
    path = curve.geometry.in_space(reference)
    assert path.points[1] == Point2D(-10, 0)
    points = list(path.points)
    points[1] = (3, 5)
    path.points = points
    assert curve.geometry.points[1] == Point2D(23, 15)
    table.geometry.translate(11, 5)
    assert absolute.head == Point2D(131, 225)
    assert local.tail == Point2D(11, 5)
    assert path.points[1] == Point2D(14, 10)
    with pytest.raises(MutationError, match="different pages"):
        arrow.geometry.in_space(doc.pages[1].geometry.page_space)
    restored = CDXMLDocument.from_string(doc.to_string())
    assert doc.to_svg(strict=True) == restored.to_svg(strict=True)


def test_caption_movement_updates_the_offset_while_an_absolute_tag_ignores_stale_offsets():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="3" p="10 20">'
        '<objecttag Name="note" PositioningType="offset" PositioningOffset="2 3">'
        '<t p="12 23"><s>A</s></t></objecttag>'
        '<objecttag Name="fixed" PositioningType="absolute" PositioningOffset="20 60">'
        '<t p="33 77"><s>fixed</s></t></objecttag></n>'
        '<n id="4" p="50 20"/><b id="5" B="3" E="4"/></fragment></page></CDXML>'
    )
    tag, fixed = doc.find(ObjectTag)
    text = tag.texts[0]
    text.geometry.translate(4, 5)
    assert tag.positioning_offset == text.geometry.relative_position == Point2D(6, 8)
    assert tag.geometry.position == text.position == Point2D(16, 28)
    assert fixed.geometry.position == Point2D(33, 77)
    fixed.geometry.position = (47, 75)
    assert fixed.texts[0].position == Point2D(47, 75)
    assert fixed.positioning_offset == Point2D(20, 60)
    doc.geometry(text, tag, doc.get(Bond, 5)).translate(3, 2)
    assert tag.positioning_offset == Point2D(6, 8)
    assert tag.geometry.position == text.position == Point2D(19, 30)
    assert fixed.geometry.position == fixed.texts[0].position == Point2D(47, 75)


@pytest.mark.parametrize("mode", ["bond", "atoms", "tag", "text", "one-tag", "one-text"])
@pytest.mark.parametrize("reverse", [False, True])
def test_bond_caption_uses_final_attachment_and_moves_once_in_any_selection_order(mode, reverse):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="10 20"/><n id="2" p="50 20"/>'
        '<b id="3" B="1" E="2"><objecttag Name="T" PositioningType="offset" '
        'PositioningOffset="3 4"><t p="33 24" BoundingBox="33 16 41 26"><s>X</s></t>'
        "</objecttag></b></fragment></page></CDXML>"
    )
    a, b = doc.find(Node)
    edge = doc.get(Bond, 3)
    tag = edge.object_tags[0]
    caption = tag.texts[0]
    items = {
        "bond": [edge],
        "atoms": [a, b],
        "tag": [a, b, tag],
        "text": [a, b, caption],
        "one-tag": [a, tag],
        "one-text": [a, caption],
    }[mode]
    if reverse:
        items.reverse()
    selection = doc.geometry(*items)
    selection.rotate(90, origin=(0, 0))
    assert caption.position == tag.geometry.position == Point2D(-24, 33)
    assert tag.positioning_offset == (
        Point2D(-39, 18) if mode.startswith("one-") else Point2D(-4, 3)
    )
    assert tag.geometry.relative_position == tag.positioning_offset
    selection.rotate(-90, origin=(0, 0))
    assert caption.position == Point2D(33, 24)
    assert caption.bounding_box == BoundingBox(33, 16, 41, 26)
    assert tag.positioning_offset == Point2D(3, 4)
