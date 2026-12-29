"""Changes propagate from drawing controls and shared vertices to their containers."""

from __future__ import annotations

import pytest
from tests.paths import FIXTURES

from cdxml_om import (
    Bond,
    CDXMLDocument,
    ColoredMolecularArea,
    Fragment,
    Group,
    Node,
    Point2D,
    Point3D,
)
from cdxml_om.geometry import resolve_page
from cdxml_om.layout import Layout
from cdxml_om.svg import render_page


@pytest.mark.parametrize(
    "shape,field",
    [
        ("curve", "head_size"),
        ("curve", "head_width"),
        ("arrow", "head_size"),
        ("arrow", "arrowhead_width"),
    ],
)
@pytest.mark.parametrize("has_frame", [True, False])
def test_arrow_extent_follows_head_dimensions(shape, field, has_frame):
    placement = (
        'CurvePoints="0 100 10 100 20 100 100 100 110 100 120 100"'
        if shape == "curve"
        else 'Head3D="110 100 0" Tail3D="10 100 0"'
    )
    # Curve anchors sit at the notch, while Arrow handles locate the tip.
    right = 124.5 if shape == "curve" else 111
    frame = f'BoundingBox="9 94 {right} 106"' if has_frame else ""
    doc = CDXMLDocument.from_string(
        f'<CDXML LineWidth="2" BoundingBox="9 94 {right} 106"><page>'
        f'<{shape} {frame} {placement} ArrowheadHead="Full" HeadSize="1000"/></page></CDXML>'
    )
    item = doc.pages[0].children[0]
    assert doc.root.bounding_box == item.geometry.bounds
    setattr(item, field, 3000 if field == "head_size" else 750)
    if shape == "curve":
        # ChemDraw scales a curve decoration solely with the pen.
        assert item.geometry.bounds.right == right
        item.line_width = 3
        assert item.geometry.bounds.right == 131.75
    assert not doc.validate().errors
    assert doc.root.bounding_box == item.geometry.bounds
    if has_frame:
        assert item.bounding_box == item.geometry.bounds
    assert (
        render_page(doc.pages[0], strict=True).bounds
        == render_page(doc.pages[0], strict=True, frame="content").bounds
    )


@pytest.mark.parametrize("on_node", [True, False])
def test_interfragment_margin_changes_edge_owners_saved_frame(on_node):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment id="1"><n id="2" Element="8" p="10 50"/></fragment>'
        '<fragment id="3"><n id="4" p="100 50"/></fragment>'
        '<group id="5"><b id="6" B="2" E="4"/></group></page></CDXML>'
    )
    g = doc.get(Group, 5)
    g.bounding_box = g.geometry.bounds
    target = doc.get(Node, 2) if on_node else doc.get(Bond, 6)
    target.margin_width = 22
    assert not doc.validate().errors
    assert g.bounding_box == g.geometry.bounds


def test_s27_new_area_basis_updates_containing_fragment():
    doc = CDXMLDocument.from_file(FIXTURES / "literature/feng-2026/FigS27.cdxml")
    first, second = doc.find(ColoredMolecularArea)
    f = first.parent
    assert f.bounding_box == f.geometry.bounds
    first.basis_objects = second.basis_objects
    assert not doc.validate().errors
    assert all(any(r.source is first for r in doc.references_to(o)) for o in second.basis_objects)
    assert f.bounding_box == resolve_page(doc.pages[0])[f].frame
    previous = f.bounding_box.right
    second.geometry.translate(90, 20)
    assert f.bounding_box.right == pytest.approx(previous + 90)
    assert f.bounding_box == resolve_page(doc.pages[0])[f].frame
    restored = CDXMLDocument.from_string(doc.to_string())
    assert restored.to_svg(strict=True) == doc.to_svg(strict=True)
    assert restored.get(Fragment, f.id).bounding_box == f.bounding_box


@pytest.mark.parametrize("cross", [True, False])
def test_area_basis_edit_updates_outer_frame(cross):
    nodes = '<n id="1" p="10 20"/><n id="2" p="30 20"/><n id="3" p="20 40"/>'
    region = '<ColoredMolecularArea id="9" BasisObjects="1 2 3" bgcolor="0"/>'
    body = (
        f'<fragment>{nodes}</fragment><fragment id="8">{region}</fragment>'
        if cross
        else f'<fragment id="8">{nodes}{region}</fragment>'
    )
    doc = CDXMLDocument.from_string(f"<CDXML><page>{body}</page></CDXML>")
    f = doc.get(Fragment, 8)
    f.bounding_box = f.geometry.bounds
    doc.get(Node, 3).geometry.translate(80, 60)
    assert not doc.validate().errors
    assert f.geometry.bounds == f.bounding_box


@pytest.mark.parametrize("target", ["atom", "bond", "fragment", "endpoint"])
def test_an_explicit_gesture_on_spatial_only_atoms_also_projects_a_drawable_position(target):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" xyz="1 2 3"/><n id="2" p="30 4"/>'
        '<b id="3" B="1" E="2"/></fragment></page></CDXML>'
    )
    node = doc.get(Node, 1)
    bond = doc.get(Bond, 3)
    assert node.position is None
    if target == "endpoint":
        bond.geometry.tail = (11, 22)
    else:
        host = {"atom": node, "bond": bond, "fragment": node.parent}[target]
        host.geometry.translate(10, 20)
    assert node.position == node.geometry.position == bond.geometry.tail == Point2D(11, 22)
    assert node.xyz == Point3D(11, 22, 3)
    assert doc.to_svg(strict=True) == CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True)


def test_layout_rejects_reuse_in_another_document():
    def line(width):
        return CDXMLDocument.from_string(
            f'<CDXML LineWidth="{width}"><page>'
            '<graphic GraphicType="Line" BoundingBox="40 12 0 12"/></page></CDXML>'
        )

    one, two = line(1), line(12)
    a, b = one.pages[0].graphics[0], two.pages[0].graphics[0]
    layout = Layout()
    layout.page(a).frame(a)
    with pytest.raises(ValueError, match="documents"):
        layout.page(b)
    assert Layout().style(b).line_width == 12


@pytest.mark.parametrize("target", ["pair", "bond", "fragment", "page"])
def test_xyz_only_molecule_shares_a_projected_pivot_without_rewriting_the_source(target):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" xyz="1 2 3"/><n id="2" xyz="41 2 7"/>'
        '<b id="3" B="1" E="2"/></fragment></page></CDXML>'
    )
    a, b = doc.find(Node)
    bond = doc.get(Bond, 3)
    page = doc.pages[0]
    original = doc.to_string()
    handle = {
        "pair": doc.geometry(a, b),
        "bond": bond.geometry,
        "fragment": a.parent.geometry,
        "page": page.geometry,
    }[target]
    assert handle.position == Point2D(21, 2)
    before = resolve_page(page)
    assert before[a].anchor == a.geometry.position == bond.geometry.tail == Point2D(1, 2)
    assert before[b].anchor == b.geometry.position == bond.geometry.head == Point2D(41, 2)
    assert not before.issues and doc.to_svg(strict=True)
    assert a.position is None and b.position is None and doc.to_string() == original
    handle.rotate(90)
    assert doc.layout_pending
    assert a.position == Point2D(21, -18) and b.position == Point2D(21, 22)
    assert a.xyz == Point3D(21, -18, 3) and b.xyz == Point3D(21, 22, 7)
    assert doc.to_svg(strict=True) == CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True)
