"""Typed parts, local planes and cross-component relationships survive a fresh OM."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from enum import Enum

import pytest
from lxml import etree
from tests.paths import FIXTURES
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import (
    Bond,
    BoundingBox,
    CDXMLDocument,
    CDXMLElement,
    Group,
    Node,
    Point2D,
    Text,
)
from cdxml_om.canvas import Canvas, Component
from cdxml_om.canvas.appearance import Frame, Length, Offset
from cdxml_om.canvas.parts import Corners, Links, Target, Vertex
from cdxml_om.core.errors import MutationError

TABLE = """<CDXML>
  <page id="80" BoundingBox="0 0 210 160">
    <table id="1200" BoundingBox="21 31 160 120">
     <page id="433" BoundingBox="0 0 139 89" BoundsInParent="21 31 160 120">
       <fragment id="505">
         <b id="200" B="750" E="910" Order="1" />
         <n id="910" p="23 50" Element="7" BondOrdering="200 0" Attachments="750" />
         <n id="750" p="65 30" Element="6" Attachments="910" />
       </fragment>
     </page>
    </table>
  </page>
</CDXML>"""
PLASMID = FIXTURES / "chemdraw/experiments/03/collected/advanced-plasmid-map.cdxml"


def _image(drawing):
    return svg_without_cdxml_ids(drawing.to_svg(strict=False, frame="content"))


def _walk(value, seen):
    if id(value) in seen:
        return
    seen.add(id(value))
    yield value
    if isinstance(value, (str, bytes, float, int, Enum)) or value is None:
        return
    if isinstance(value, Mapping):
        children = (*value.keys(), *value.values())
    elif isinstance(value, (list, tuple, set, frozenset)):
        children = value
    elif is_dataclass(value):
        children = (getattr(value, field.name) for field in fields(value))
    elif hasattr(value, "__dict__"):
        children = vars(value).values()
    else:
        return
    for child in children:
        yield from _walk(child, seen)


@pytest.mark.parametrize("source", ["table", "plasmid", "sdk", "profile"])
def test_logical_pages_have_no_native_identity_graph(source):
    if source == "table":
        board = Canvas.from_string(TABLE)
    else:
        board = Canvas.from_file(
            {
                "sdk": FIXTURES / "full_schema/sdk_extensions.cdxml",
                "plasmid": PLASMID,
                "profile": FIXTURES / "literature/feng-2026/FigS31.cdxml",
            }[source]
        )
    found = set()
    for value in _walk(board.pages, set()):
        assert not isinstance(
            value, (CDXMLDocument, CDXMLElement, etree._Element, etree._ElementTree)
        )
        found.add(type(value))
    if source == "table":
        assert {Corners, Vertex, Links, Target} <= found
    retained = board.layout()
    board._session = None  # Even the old identity map is unavailable.
    assert _image(board.rebuild()) == _image(retained)


def test_document_grid_has_one_logical_definition_across_new_and_imported_sheets():
    board = Canvas.from_string(
        '<CDXML><page id="7"/><templategrid extent="72 144" PaneHeight="36" '
        'NumRows="3" NumColumns="4"/></CDXML>',
        unit="in",
    )
    presentation = board.pages[0].units.presentation
    (grid,) = presentation.grids
    assert dict(grid.fields)["dtd.templategrid.extent"] == Vertex(2.54, 5.08)
    assert dict(grid.fields)["dtd.templategrid.pane_height"] == Length(1.27)
    board.add_page(width=12, height=10)
    for drawing in (board.rebuild(), board.layout(), board.rebuild()):
        doc = drawing.to_document()
        assert not doc.validate().errors
        (native,) = doc.root.template_grids
        assert (native.num_rows, native.num_columns) == (3, 4)
        assert (native.extent, native.pane_height) == (Point2D(72, 144), 36)


@pytest.mark.parametrize("delay", [True, False])
def test_cell_coordinates_are_local_and_forward_and_cyclic_links_are_rebound(delay):
    board = Canvas.from_string(TABLE, unit="pt")
    table = board.get(1200)
    assert isinstance(table, Component) and table.illustration is not None
    table.translate(5, -10)
    if not delay:
        board.layout()
    fresh = board.rebuild()
    assert _image(fresh) == _image(board.layout())
    doc = fresh.to_document()
    assert doc.get(1200) is None
    target = doc.pages[0].tables[0]
    assert target.bounding_box == BoundingBox(26, 21, 165, 110)
    cell = target.pages[0]
    assert cell.bounds_in_parent == target.bounding_box
    assert cell.bounding_box == BoundingBox(0, 0, 139, 89)
    graph = cell.fragments[0]
    left, right = graph.nodes
    assert (left.position, right.position) == (Point2D(23, 50), Point2D(65, 30))
    assert left.attachments == (right,) and right.attachments == (left,)
    (edge,) = graph.bonds
    assert edge.begin is right and edge.end is left
    assert left.bond_ordering == (edge, None)
    assert not doc.validate().errors


def test_references_to_parts_of_one_profile_do_not_collapse_onto_its_center():
    board = Canvas(unit="pt")
    page = board.add_page(width=300, height=150)
    profile = page.energy_profile(width=25)
    profile.path(profile.level(at=(35, 25)), profile.level(at=(150, 110)))
    arrow = page.equilibrium_arrow(at=(130, 53), length=60)
    arrow.label("abc")
    page.molecule().atom("F", at=(31, 80))
    doc = board.to_document()

    def every_part(book):
        return (*book.find(Node), *book.find(Bond), *book.find(Text), *book.find(Group))

    targets = every_part(doc)
    assert len(targets) == 15
    doc.pages[0].geometries.create(basis_objects=targets)
    assert not doc.validate().errors
    restored = Canvas.from_document(doc, unit="pt")
    restored.get(board.object_id(profile.levels[0])).translate(5, 0)
    for _ in range(2):
        fresh = restored.rebuild().to_document()
        assert not fresh.validate().errors
        anchors = fresh.pages[0].geometries[0].basis_objects
        assert anchors == every_part(fresh)
        assert len(set(anchors)) == 15
        assert [part.position.x for part in anchors[:3]] == [27.5, 40, 52.5]
        restored = Canvas.from_document(fresh, unit="pt")


def test_constraint_resources_and_basis_are_logical_even_when_ids_change():
    board = Canvas.from_file(FIXTURES / "full_schema/sdk_extensions.cdxml", unit="pt")
    fresh = board.rebuild().to_document()
    assert not fresh.validate().errors
    page = fresh.pages[0]
    nodes = tuple(fresh.find(Node)[:2])
    before = board.to_document()
    for item, key in [(page.geometries[0], 14), (page.constraints[0], 15)]:
        source = before.get(key)
        assert item.basis_objects == nodes
        assert item.label_size == source.label_size
        assert item.label_face == source.label_face
        assert item.bond_length == source.bond_length
        assert next(f.name for f in fresh.fonts if f.id == item.label_font) == next(
            f.name for f in before.fonts if f.id == source.label_font
        )


def test_non_page_settings_and_physical_lengths_are_never_translated_as_drawing_ink():
    source = (
        '<CDXML WindowPosition="-2147483648 0" WindowSize="800 600" PrintMargins="3 5 8 13" '
        'FixInPlaceGap="36 72" FixInPlaceExtent="18 36" ChainAngle="120">'
        '<page BoundingBox="7 11 190 95" HeaderPosition="36" FooterPosition="18" '
        'PageOverlap="4" HeightPages="3" WidthPages="2" PrintTrimMarks="yes">'
        '<graphic id="52" GraphicType="Line" BoundingBox="53 41 18 16"/></page></CDXML>'
    )
    board = Canvas.from_string(source, unit="mm")
    page = board.pages[0]
    fields_by_name = {s.name: s.value for s in page.units.presentation.defaults}
    assert fields_by_name["fix_in_place_gap"] == Offset(1.27, 2.54)
    assert isinstance(fields_by_name["print_margins"], Frame)
    assert {s.name: s.value for s in page.settings}["footer_position"] == Length(0.635)
    board.get(52).translate(2, 3)
    rebuilt = board.rebuild().to_document()
    assert rebuilt.pages[0].print_trim_marks
    assert (rebuilt.pages[0].width_pages, rebuilt.pages[0].height_pages) == (2, 3)
    assert rebuilt.pages[0].header_position == 36
    assert rebuilt.pages[0].footer_position == 18
    assert rebuilt.pages[0].page_overlap == 4
    assert rebuilt.root.chain_angle == 120
    assert rebuilt.root.window_size == Point2D(800, 600)
    assert rebuilt.root.window_position == Point2D(-2147483648, 0)
    assert rebuilt.root.fix_in_place_extent == Point2D(18, 36)
    assert rebuilt.root.print_margins == BoundingBox(3, 5, 8, 13)


@pytest.mark.parametrize("path", [None, PLASMID])
def test_rejected_composite_turn_leaves_the_prior_snapshot_and_can_be_undone(path):
    board = Canvas.from_file(path, unit="pt") if path else Canvas.from_string(TABLE, unit="pt")
    (item,) = board.find(Component)
    item.translate(2.5, -7)
    item.scale(1.25)
    previous = board.layout()
    assert _image(previous) == _image(board.rebuild())
    xml = previous.to_cdxml()
    item.rotate(30)
    for project in (board.layout, board.rebuild):
        with pytest.raises((ValueError, MutationError)):
            project()
        assert previous.to_cdxml() == xml
    item.rotate(-30)
    assert _image(previous) == _image(board.layout()) == _image(board.rebuild())


@pytest.mark.parametrize("reverse", [False, True])
def test_interleaved_page_links_retain_direction_multiplicity_and_alternatives(reverse):
    left = (
        '<page id="11" SplitterPositions="31 32 31">'
        '<geometry id="81" BasisObjects="82 31 51 32 31 51"/>'
        '<altgroup id="88"><fragment id="89"/></altgroup></page>'
    )
    right = (
        '<page id="14"><fragment id="21"><n id="31" AltGroupID="88" p="30 10"/>'
        '<n id="32" p="40 12"/><b id="51" B="31" E="32"/></fragment>'
        '<geometry id="82" BasisObjects="81"/></page>'
    )
    body = right + left if reverse else left + right
    board = Canvas.from_string(f"<CDXML>{body}</CDXML>")
    assert not board.to_document().validate().errors
    for _ in range(2):
        fresh = board.rebuild().to_document()
        assert not fresh.validate().errors
        one, two = reversed(fresh.pages) if reverse else fresh.pages
        first, second = one.geometries[0], two.geometries[0]
        graph = two.fragments[0]
        a, b = graph.nodes
        link = graph.bonds[0]
        assert a.alt_group_id is one.alt_groups[0]
        assert one.splitter_positions == (a, b, a)
        assert first.basis_objects == (second, a, link, b, a, link)
        assert second.basis_objects == (first,)
        assert any(ref.source is first for ref in fresh.references_to(link))
        board = Canvas.from_document(fresh)


@pytest.mark.parametrize(
    "shape",
    [
        '<t id="61" p="20 55" SupersededBy="82"><s>Caption</s></t>',
        '<arrow id="61" Tail3D="10 70 0" Head3D="50 70 0" SupersededBy="82"/>',
        '<graphic id="61" GraphicType="Oval" BoundingBox="50 50 5 5" SupersededBy="82"/>',
        '<fragment><n id="61" p="30 10" SupersededBy="82"/></fragment>',
        '<fragment><n id="31" p="30 10"/><n id="32" p="40 12"/>'
        '<b id="61" B="31" E="32" SupersededBy="82"/></fragment>',
    ],
)
def test_hidden_alternative_is_preserved_as_a_distinct_addressable_target(shape):
    board = Canvas.from_string(
        f'<CDXML><page>{shape}<t id="82" p="120 40"><s>Replacement</s></t>'
        '<geometry id="400" BasisObjects="61 82"/></page></CDXML>'
    )
    old = board.to_document()
    fresh = board.rebuild().to_document()
    assert not fresh.validate().errors
    alternative, active = fresh.pages[0].geometries[0].basis_objects
    assert type(alternative) is type(old.get(61))
    assert alternative is not active and alternative.superseded_by is active
    assert isinstance(active, Text)
