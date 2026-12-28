"""One logical geometry pass serves layout, inspection and every output size."""

from __future__ import annotations

import ast

import pytest
from tests.paths import FIXTURES, ROOT
from tests.unit.svg.support import SAVED

from cdxml_om import CDXMLDocument, CDXMLElement, Node, Table
from cdxml_om.geometry import resolve_page
from cdxml_om.geometry.page import PagePlan
from cdxml_om.geometry.page.measure import extent
from cdxml_om.geometry.style import DrawingStyle
from cdxml_om.layout import Layout
from cdxml_om.svg import render_page


def test_only_shared_geometry_selects_graph_members_and_resolves_marks():
    package = ROOT / "src/cdxml_om"
    solvers = {
        "PagePlan",
        "Network",
        "bond_geometry",
        "place_node",
        "place_text",
        "visible",
        "perimeter",
        "plate_geometry",
        "component_geometry",
        "graphic_geometry",
        "arrow_geometry",
        "curve_geometry",
        "shape_geometry",
        "table_geometry",
        "plasmid_geometry",
    }
    errors = []
    for layer in ("geometry", "layout", "svg"):
        for path in (package / layer).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if layer != "geometry" and isinstance(node, ast.Call):
                    callee = node.func
                    name = (
                        callee.id
                        if isinstance(callee, ast.Name)
                        else callee.attr
                        if isinstance(callee, ast.Attribute)
                        else None
                    )
                    if name in solvers:
                        errors.append((path.name, node.lineno, name))
                if layer == "geometry" and isinstance(node, ast.Attribute):
                    if node.attr in {"raster", "raster_size", "raw_element", "raw_attributes"}:
                        errors.append((path.name, node.lineno, node.attr))
    assert not errors


@pytest.mark.parametrize(
    "path",
    [
        SAVED / "B02.cdxml",
        FIXTURES / "literature/feng-2026/FigS31.cdxml",
    ],
)
def test_resolved_marks_and_contacts_do_not_depend_on_the_output_device(monkeypatch, path):
    doc = CDXMLDocument.from_file(path)
    page = doc.pages[0]
    saved = doc.to_string()
    measured = Layout().page(page).layers()
    seen = []
    layers = PagePlan.layers

    def trace(plan):
        result = layers(plan)
        seen.append(result)
        return result

    monkeypatch.setattr(PagePlan, "layers", trace)
    vector = doc.to_svg(strict=True)
    pixels = doc.to_svg(strict=True, raster_size=(1024, 768))
    assert pixels != vector
    assert len(seen) == 2
    assert seen[0] == seen[1] == measured
    assert saved == doc.to_string()


def test_inspection_layout_and_rendering_need_no_serialization_or_raw_xml(monkeypatch):
    doc = CDXMLDocument.from_file(SAVED / "B16.cdxml")
    atom = doc.get(Node, 14629)

    def fail(*args, **kwargs):
        pytest.fail("unexpected XML or serialization access")

    for name in ("to_string", "to_file", "from_file", "from_string"):
        monkeypatch.setattr(CDXMLDocument, name, fail)
    monkeypatch.setattr(CDXMLDocument, "tree", property(fail))
    for name in ("raw_attributes", "raw_element"):
        monkeypatch.setattr(CDXMLElement, name, property(fail))
    with monkeypatch.context() as local:
        local.setattr(CDXMLElement, "xml_tag", property(fail))
        local.setattr(CDXMLDocument, "to_svg", fail)
        atom.position = (102.68, 150)
        view = resolve_page(doc.pages[0])
        assert view[atom].anchor == atom.position
        assert view.bounds == extent(doc.root, Layout())
    assert doc.to_svg(strict=True).startswith("<svg")


def test_resolution_inherits_the_same_document_page_and_cell_colors_for_all_consumers(monkeypatch):
    doc = CDXMLDocument.from_string(
        '<CDXML color="3"><colortable><color r="1" g="0" b="0"/><color r="0" g="1" b="0"/>'
        '</colortable><page color="2"><t p="10 20"><s>X</s></t><table id="24">'
        '<page BoundsInParent="10 30 40 60"><t p="5 10"><s>Y</s></t></page>'
        '<page BoundsInParent="40 30 70 60" color="0"><t p="5 10"><s>Z</s></t></page>'
        '</table></page><page><t p="0 0"><s>W</s></t></page></CDXML>'
    )
    page, second = doc.pages
    inherit, override = doc.get(Table, 24).pages
    layout = Layout()
    expected = {page: "#ff0000", second: "#00ff00", inherit: "#ff0000", override: "#000000"}
    measured = {p: layout.page(p).layers() for p in expected}
    original = PagePlan.layers
    seen = []

    def trace(plan):
        owner = plan.contents.owner
        assert type(plan.style) is DrawingStyle
        assert plan.style.foreground == expected[owner]
        result = original(plan)
        assert result == measured[owner]
        seen.append(owner)
        return result

    monkeypatch.setattr(PagePlan, "layers", trace)
    for sheet, color in expected.items():
        assert layout.style(sheet).foreground == color
        assert not resolve_page(sheet).issues
        assert f'fill="{color}"' in render_page(sheet, strict=True).svg
        assert seen.count(sheet) >= 2
