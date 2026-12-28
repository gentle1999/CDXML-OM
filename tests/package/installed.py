"""Exercise the installed distribution with Python -I in a runtime-only environment."""

from __future__ import annotations

import sys
from importlib.metadata import distribution, distributions
from importlib.util import find_spec
from pathlib import Path
from typing import get_type_hints

import cdxml_om
from cdxml_om import (
    Bond,
    BondDisplay,
    BondOrder,
    BuiltinColor,
    CDXMLDocument,
    ElementList,
    EnhancedStereoGroup,
    Fragment,
    GenericList,
    LineHeightMode,
    MutationError,
    Node,
    ObjectDeletionError,
    Page,
    Point2D,
    Point3D,
    Represent,
    TagType,
    Text,
)
from cdxml_om._generated._metadata import OBJECT_METADATA


def check_environment() -> None:
    blocked = {
        "hypothesis",
        "ipykernel",
        "mypy",
        "nbclient",
        "nbformat",
        "packaging",
        "pyright",
        "pytest",
        "pytest-cov",
        "pyyaml",
        "rdkit",
        "ruff",
        "types-pyyaml",
    }
    installed = {
        item.name.lower().replace("_", "-").replace(".", "-")
        for item in distributions()
        if item.name
    }
    assert not blocked.intersection(installed), blocked.intersection(installed)
    package_path = Path(cdxml_om.__file__).resolve()
    assert Path(sys.prefix).resolve() in package_path.parents
    installed_path = distribution("cdxml-om").locate_file("cdxml_om")
    assert package_path.parent == Path(str(installed_path)).resolve()
    assert cdxml_om.__version__ == distribution("cdxml-om").version
    assert find_spec("tools") is None
    for module in (
        "hypothesis",
        "ipykernel",
        "mypy",
        "nbclient",
        "nbformat",
        "packaging",
        "pyright",
        "pytest",
        "ruff",
        "yaml",
        "rdkit",
    ):
        assert find_spec(module) is None, module


def check_declarations() -> None:
    from cdxml_om import creation
    from cdxml_om.creation import BondValues, NodeValues

    assert BondValues.__required_keys__ == {"begin", "end"}
    assert not NodeValues.__required_keys__
    assert "position" in NodeValues.__optional_keys__

    assert Bond.__spec_id__ == "bond"
    assert Fragment.__spec_id__ == "fragment"
    assert Node.__spec_id__ == "node"
    assert Page.__spec_id__ == "page"
    assert BondOrder.SINGLE | BondOrder.DOUBLE == 3
    assert BondDisplay.SOLID.value == 0
    assert len(OBJECT_METADATA) == 53
    for spec_id, metadata in OBJECT_METADATA.items():
        assert metadata.python_name in cdxml_om.__all__, metadata.python_name
        public_model = getattr(cdxml_om, metadata.python_name)
        assert public_model.__spec_id__ == spec_id

        fields = get_type_hints(public_model)
        if metadata.allowed_parents:
            record = getattr(creation, f"{public_model.__name__}Values")
            assert get_type_hints(record, include_extras=True).keys() <= fields.keys()


def check_resources(document: CDXMLDocument) -> None:
    assert document.font_table is not None
    font = document.font_table.fonts[0]
    assert font.charset == "iso-8859-1"
    run = document.pages[0].texts[0].runs[0]
    assert run.font_resource is font
    assert run.color_resource is BuiltinColor.BLACK
    assert document.get_or_create_font("Test Font", charset="iso-8859-1") is font
    assert document.get_or_create_color(1.0, 1.0, 1.0) is BuiltinColor.WHITE
    assert document.color_table is None
    created_font_resource = document.get_or_create_font("Smoke Font")
    created_color_resource = document.get_or_create_color(0.25, 0.5, 0.75)
    run.font_resource = created_font_resource
    run.color_resource = created_color_resource
    assert run.font_id == created_font_resource.id
    assert run.font_resource is created_font_resource
    assert run.color_resource is created_color_resource
    assert len(document.fonts) == 2
    assert len(document.colors) == 3
    assert document.get(cdxml_om.Font, 100) is None


def check_rename(document: CDXMLDocument, node: Node, bond: Bond) -> None:
    incoming = document.references_to(node)
    assert len(incoming) == 1
    assert incoming[0].source is bond
    assert incoming[0].property_id == "bond.begin"
    document.rename_id(node, 13)
    assert document.get(Node, 3) is None
    assert document.get(Node, 13) is node
    assert bond.raw_reference_id("bond.begin") == 13
    assert bond.begin is node
    assert document.references_to(node)[0].target_id == 13
    before_failed_rename = document.to_string()
    node_references_before_failed_rename = document.references_to(node)
    existing_node = document.get(Node, 4)
    try:
        document.rename_id(node, 4)
    except MutationError:
        pass
    else:
        raise AssertionError("ID rename must reject a duplicate document ID")
    assert document.to_string() == before_failed_rename
    assert document.get(Node, 13) is node
    assert document.get(Node, 4) is existing_node
    node_references_after_failed_rename = document.references_to(node)
    assert (
        len(node_references_after_failed_rename) == len(node_references_before_failed_rename) == 1
    )
    assert (
        node_references_after_failed_rename[0].source
        is node_references_before_failed_rename[0].source
    )
    assert node_references_after_failed_rename[0].target_id == 13
    assert bond.begin is node


def check_protected_delete(document: CDXMLDocument, created_node: Node, created_bond: Bond) -> None:
    before_failed_delete = document.to_string()
    try:
        document.delete(created_node)
    except ObjectDeletionError as error:
        assert error.target_id == created_node.id
        assert len(error.references) == 1
        assert error.references[0].source is created_bond
    else:
        raise AssertionError("safe deletion must reject a referenced node")
    assert document.to_string() == before_failed_delete


def check_round_trip() -> None:
    source = (
        '<CDXML><fonttable><font id="100" name="Test Font" '
        'charset="iso-8859-1"/></fonttable><page id="1"><fragment id="2">'
        '<n id="3" Element="6" ElementList="NOT 9 17" GenericList="NOT R X"/>'
        '<n id="4" Element="8"/><b id="5" B="3" E="4" Order="1"/>'
        '</fragment><curve id="6" CurvePoints="1 2 3 4" '
        'CurvePoints3D="1 2 3 4 5 6"/>'
        '<t id="9"><s font="100" color="0">label</s></t>'
        '<objecttag id="7" Name="measurement" TagType="Double" Value="1.25"/>'
        '<spectrum id="8">left<objecttag Name="metadata" TagType="String" '
        'Value="nested">nested label</objecttag>right</spectrum>'
        "</page></CDXML>"
    )
    document = CDXMLDocument.from_string(source)
    fragment = document.pages[0].fragments[0]
    node = document.get(Node, 3)
    bond = document.get(Bond, 5)
    assert node is not None and bond is not None
    assert fragment.nodes[0] is node
    assert bond.begin is node
    assert isinstance(document.root, cdxml_om.CDXMLRoot)
    assert document.root.pages[0] is document.pages[0]
    check_resources(document)
    assert node.element_list == ElementList((9, 17), negated=True)
    assert node.generic_list == GenericList(("R", "X"), negated=True)
    curve = document.wrap(document.tree.xpath("//curve")[0])
    assert isinstance(curve, cdxml_om.Curve)
    assert curve.curve_points == (Point2D(1.0, 2.0), Point2D(3.0, 4.0))
    assert curve.curve_points_3d == (Point3D(1.0, 2.0, 3.0), Point3D(4.0, 5.0, 6.0))
    object_tag = document.wrap(document.tree.xpath("//objecttag[@Name='measurement']")[0])
    assert isinstance(object_tag, cdxml_om.ObjectTag)
    assert object_tag.tag_type == TagType.DOUBLE
    assert object_tag.value == 1.25
    spectrum = document.wrap(document.tree.xpath("//spectrum")[0])
    assert isinstance(spectrum, cdxml_om.Spectrum)
    assert spectrum.data == "leftright"
    spectrum_child = spectrum.raw_element[0]
    check_rename(document, node, bond)
    node.charge = 1
    node.element_list = ElementList((8, 26))
    node.generic_list = GenericList(("R", "Y"))
    curve.curve_points = (Point2D(7.0, 8.0), Point2D(9.0, 10.0))
    curve.curve_points_3d = (Point3D(7.0, 8.0, 9.0),)
    object_tag.value = 2.5
    spectrum.data = "replacement"
    assert spectrum.raw_element[0] is spectrum_child
    created_node = fragment.nodes.create(element=8, position=(2.0, 3.0))
    created_bond = fragment.bonds.create(begin=node, end=created_node, order=2)
    area = fragment.colored_molecular_areas.create(basis_objects=(created_bond,), bgcolor=1)
    assert area.xml_tag == "ColoredMolecularArea"
    assert bond.begin is node

    check_protected_delete(document, created_node, created_bond)
    assert created_node.id is not None and created_bond.id is not None and area.id is not None
    reparsed = CDXMLDocument.from_string(document.to_string())
    reparsed_node = reparsed.get(Node, 13)
    reparsed_created_node = reparsed.get(Node, created_node.id)
    reparsed_created_bond = reparsed.get(Bond, created_bond.id)
    assert reparsed_node is not None and reparsed_created_node is not None
    assert reparsed_created_bond is not None
    assert reparsed_node.charge == 1
    assert reparsed_node.element_list == ElementList((8, 26))
    assert reparsed_node.generic_list == GenericList(("R", "Y"))
    reparsed_curve = reparsed.wrap(reparsed.tree.xpath("//curve")[0])
    assert isinstance(reparsed_curve, cdxml_om.Curve)
    assert reparsed_curve.curve_points == (Point2D(7.0, 8.0), Point2D(9.0, 10.0))
    assert reparsed_curve.curve_points_3d == (Point3D(7.0, 8.0, 9.0),)
    assert reparsed.font_table is not None
    reparsed_font = reparsed.font_table.fonts[0]
    assert reparsed_font.charset == "iso-8859-1"
    reparsed_object_tag = reparsed.wrap(reparsed.tree.xpath("//objecttag[@Name='measurement']")[0])
    assert isinstance(reparsed_object_tag, cdxml_om.ObjectTag)
    assert reparsed_object_tag.value == 2.5
    reparsed_spectrum = reparsed.wrap(reparsed.tree.xpath("//spectrum")[0])
    assert isinstance(reparsed_spectrum, cdxml_om.Spectrum)
    assert reparsed_spectrum.data == "replacement"
    assert reparsed_spectrum.raw_element[0].text == "nested label"
    assert reparsed_created_bond.begin is reparsed_node
    assert reparsed_created_bond.end is reparsed_created_node
    reparsed_area = reparsed.get(area.id)
    assert isinstance(reparsed_area, cdxml_om.ColoredMolecularArea)
    assert reparsed_area.basis_objects == (reparsed_created_bond,)
    assert reparsed.references_to(reparsed_created_bond)[0].source is reparsed_area
    reparsed_run = reparsed.pages[0].texts[0].runs[0]
    linked_font = reparsed_run.font_resource
    assert linked_font is not None and linked_font is reparsed.fonts[1]
    assert reparsed_run.font_id == linked_font.id
    assert reparsed_run.color_resource is reparsed.colors[2]

    document.delete(area)
    document.delete(created_bond)
    document.delete(created_node)
    assert document.get(Node, created_node.id) is None
    assert document.get(Bond, created_bond.id) is None


def check_ordered_edits() -> None:
    ordered_document = CDXMLDocument.from_string('<CDXML><page id="1"/></CDXML>')
    ordered_font_table = ordered_document.create_font_table()
    ordered_font_table.fonts.create(name="Smoke Font")
    ordered_color_table = ordered_document.create_color_table()
    ordered_color_table.colors.create(r=0.1, g=0.2, b=0.3)
    assert [child.tag for child in ordered_document.root.raw_element] == [
        "colortable",
        "fonttable",
        "page",
    ]
    assert ordered_document.validate().is_valid
    smoke_font = ordered_document.fonts[0]
    ordered_document.root.label_font_resource = smoke_font
    ordered_document.rename_font_id(smoke_font, 23)
    assert ordered_document.root.label_font == 23
    smoke_font.id = 24
    assert ordered_document.root.label_font == 24
    assert ordered_document.root.label_font_resource is smoke_font
    batch_fragment = ordered_document.pages[0].fragments.create()
    batch_nodes = batch_fragment.nodes.create_many([{"element": 6}, {"element": 8}])
    (batch_bond,) = batch_fragment.bonds.create_many(
        [{"begin": batch_nodes[0], "end": batch_nodes[1]}]
    )
    assert batch_bond.begin is batch_nodes[0] and batch_bond.end is batch_nodes[1]
    batch_before = ordered_document.to_string()
    try:
        batch_fragment.nodes.create_many([{}, {"id": batch_nodes[0].id}])
    except MutationError:
        pass
    else:
        raise AssertionError("batch accepted a duplicate ID")
    assert ordered_document.to_string() == batch_before
    smoke_color = ordered_document.colors[0]
    unused_color = ordered_color_table.colors.create(r=0.5, g=0.4, b=0.3)
    ordered_document.root.label_color_resource = smoke_color
    ordered_document.move_color(smoke_color, 3)
    assert ordered_document.root.label_color == 3
    ordered_document.delete_resource(unused_color)
    assert ordered_document.root.label_color == 2
    assert ordered_document.root.label_color_resource is smoke_color
    assert ordered_document.validate().is_valid


def check_invalid_content() -> None:
    invalid_content_document = CDXMLDocument.from_string(
        '<CDXML><page id="1"><scheme id="2"><step id="3"><n id="4" Element="6"/>'
        "</step></scheme></page></CDXML>"
    )
    assert any(
        issue.code == "invalid-child-choice"
        and issue.category == "structure"
        and issue.element is not None
        and issue.element.xml_tag == "step"
        for issue in invalid_content_document.validate().issues
    )


def check_application_fields() -> None:
    application_compatibility_document = CDXMLDocument.from_string(
        '<CDXML><colortable><color r="0" g="0" b="0"/></colortable>'
        '<fonttable><font id="3" name="Release Sans"/></fonttable>'
        '<page id="1"><fragment id="2">'
        '<n id="0" Element="6" p="0 0" BondOrdering="10 11 0 12" EnhancedStereoType="Absolute"/>'
        '<n id="4" Element="8" p="10 0"/>'
        '<b id="10" B="0" E="4" Order="1" BondCircularOrdering="11 0 0 12"/>'
        '<b id="11" B="4" E="0" Order="1"/><b id="12" B="0" E="4" Order="1"/>'
        '<t id="20" LineHeight="auto" LabelLineHeight="auto" CaptionLineHeight="auto">'
        '<s font="3" color="0">release smoke</s></t>'
        '<graphic id="30" GraphicType="Symbol" SymbolType="Plus">'
        '<represent attribute="Charge" object="0"/></graphic>'
        '<graphic id="31" GraphicType="Symbol" SymbolType="Minus">'
        '<represent attribute="100" object="4"/></graphic>'
        "</fragment></page></CDXML>"
    )
    assert application_compatibility_document.validate().is_valid
    zero_node = application_compatibility_document.get(Node, 0)
    ordered_bond = application_compatibility_document.get(Bond, 10)
    assert zero_node is not None and ordered_bond is not None
    assert zero_node.bond_ordering[0] is ordered_bond
    assert zero_node.bond_ordering[2] is None
    assert zero_node.enhanced_stereo_type is EnhancedStereoGroup.ABSOLUTE
    assert ordered_bond.begin is zero_node
    assert application_compatibility_document.get(Node, 0) is zero_node
    zero_slot_bonds = ordered_bond.bond_circular_ordering
    assert len(zero_slot_bonds) == 4
    assert zero_slot_bonds[0] is application_compatibility_document.get(Bond, 11)
    assert zero_slot_bonds[1:3] == (None, None)
    assert zero_slot_bonds[3] is application_compatibility_document.get(Bond, 12)
    assert ordered_bond.raw_reference_ids("dtd.b.bond_circular_ordering") == (11, 0, 0, 12)
    assert ordered_bond.raw_attributes["BondCircularOrdering"] == "11 0 0 12"

    compatibility_text = application_compatibility_document.get(Text, 20)
    assert compatibility_text is not None
    assert compatibility_text.line_height is LineHeightMode.AUTO
    assert compatibility_text.label_line_height is LineHeightMode.AUTO
    assert compatibility_text.caption_line_height is LineHeightMode.AUTO
    compatibility_text.line_height = LineHeightMode.AUTO
    compatibility_text.label_line_height = LineHeightMode.AUTO
    compatibility_text.caption_line_height = LineHeightMode.AUTO

    charge_represent = application_compatibility_document.wrap(
        application_compatibility_document.tree.xpath("//represent[@attribute='Charge']")[0]
    )
    numeric_represent = application_compatibility_document.wrap(
        application_compatibility_document.tree.xpath("//represent[@attribute='100']")[0]
    )
    assert isinstance(charge_represent, Represent)
    assert isinstance(numeric_represent, Represent)
    assert charge_represent.attribute_id == "Charge"
    assert numeric_represent.attribute_id == 100
    charge_represent.attribute_id = "Charge"
    numeric_represent.attribute_id = 101
    reparsed_compatibility = CDXMLDocument.from_string(
        application_compatibility_document.to_string()
    )
    reparsed_bond = reparsed_compatibility.get(Bond, 10)
    reparsed_text = reparsed_compatibility.get(Text, 20)
    assert reparsed_bond is not None and reparsed_text is not None
    assert reparsed_bond.raw_reference_ids("dtd.b.bond_circular_ordering") == (11, 0, 0, 12)
    assert reparsed_bond.bond_circular_ordering[1:3] == (None, None)
    assert reparsed_compatibility.get(Node, 0) is not None
    assert reparsed_text.line_height is LineHeightMode.AUTO
    assert reparsed_text.label_line_height is LineHeightMode.AUTO
    assert reparsed_text.caption_line_height is LineHeightMode.AUTO
    reparsed_charge = reparsed_compatibility.wrap(
        reparsed_compatibility.tree.xpath("//represent[@object='0']")[0]
    )
    reparsed_numeric = reparsed_compatibility.wrap(
        reparsed_compatibility.tree.xpath("//represent[@object='4']")[0]
    )
    assert isinstance(reparsed_charge, Represent)
    assert isinstance(reparsed_numeric, Represent)
    assert reparsed_charge.attribute_id == "Charge"
    assert reparsed_numeric.attribute_id == 101


def check_svg() -> None:
    from cdxml_om.geometry import resolve_page
    from cdxml_om.layout import measure_fragment
    from cdxml_om.svg import SVGResult, render_page

    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="0 0"/><n id="2" p="30 0" Element="8"/>'
        '<b id="3" B="1" E="2" Order="2"/></fragment></page></CDXML>'
    )
    page: SVGResult = render_page(doc.pages[0], strict=True)
    assert doc.to_svg() == page.svg and not page.issues
    assert page.svg.count("<line ") == 2 and ">O</tspan>" in page.svg
    drawing = doc.pages[0]
    fragment = drawing.fragments[0]
    begin, end = fragment.nodes
    bond = fragment.bonds[0]
    view = resolve_page(drawing)
    assert view.connections[bond] == (begin, end)
    assert view[bond].container is fragment and not view.issues
    end.position = (35, 0)
    assert view[end].anchor == Point2D(30, 0)
    assert resolve_page(drawing)[end].anchor == Point2D(35, 0)
    group = doc.group(fragment)
    original = measure_fragment(fragment)
    assert original is not None
    assert group.geometry.set_local_origin((10, 5)).origin == Point2D(10, 5)
    assert measure_fragment(fragment) == original
    handle = end.geometry.in_space(begin.geometry.local_space)
    group.geometry.rotate(90, origin=(0, 0))
    assert handle.position == Point2D(0, 35)
    handle.position = (0, 40)
    assert bond.geometry.head == Point2D(0, 40)
    doc.clear_geometry_cache()
    assert group.geometry.local_space.origin == Point2D(-5, 10)
    assert bond.geometry.head == Point2D(0, 40)
    assert doc.ungroup(group) == (fragment,)
    assert handle.absolute_position == Point2D(0, 40)
    assert CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True) == doc.to_svg(strict=True)


def check_canvas() -> None:
    """The base wheel can apply document styles and draw without chemistry plugins."""
    from struct import pack
    from tempfile import TemporaryDirectory

    from cdxml_om.canvas import Canvas, StyleSheet

    style = StyleSheet.from_string('<CDXML BondLength="18" LineWidth="1.25"/>')
    with TemporaryDirectory() as folder:
        path = Path(folder) / "example.cds"
        path.write_bytes(
            b"VjCD0100\x04\x03\x02\x01"
            + bytes(10)
            + pack("<HI", 0x8000, 0)
            + pack("<HHi", 0x0805, 4, 18 << 16)
            + pack("<HHi", 0x0807, 4, 81920)
            + bytes(4)
        )
        board = Canvas.from_file(path, unit="pt")
        assert board.stylesheet == style == Canvas.from_stylesheet(path).stylesheet
    page = board.add_page(width=220, height=120)
    with board.transaction():
        molecule = page.molecule(at=(18, 35))
        start = molecule.atom("C", at=(0, 0))
        end = molecule.atom("N", at=(style.bond_length, 0))
        molecule.bond(start, end)
        with board.begin_nested() as child:
            page.text("discard", at=(60, 65))
            child.flush()
            child.rollback()
    assert 'stroke-width="1.25"' in board.to_svg()
    assert "discard" not in board.to_cdxml()
    program = f"CDXML-OM {cdxml_om.__version__}"
    assert CDXMLDocument.from_string(board.to_cdxml()).root.creation_program == program
    assert f'xmp:CreatorTool="{program}"' in board.to_svg()
    if find_spec("rdkit") is None:
        try:
            page.molecule_from_smiles("CN")
        except ImportError as exc:
            assert "cdxml-om[rdkit]" in str(exc)
        else:
            raise AssertionError("missing RDKit must produce an actionable error")


def check_runtime() -> None:
    check_declarations()
    check_round_trip()
    check_ordered_edits()
    check_invalid_content()
    check_application_fields()
    check_svg()
    check_canvas()


if __name__ == "__main__":
    check_environment()
    assert "cdxml_om._generated.creation" not in sys.modules
    check_runtime()
