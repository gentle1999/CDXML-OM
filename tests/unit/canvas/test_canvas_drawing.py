"""Drawing contracts independent of the literature case and renderer internals."""

from __future__ import annotations

from dataclasses import astuple
from pathlib import Path
from typing import get_args

import pytest
from lxml import etree

from cdxml_om import (
    ArrowheadSide,
    Bond,
    CDXMLDocument,
    Fragment,
    GraphicType,
    Node,
    Point2D,
    Point3D,
)
from cdxml_om.canvas import Canvas, sub, sup
from cdxml_om.canvas.adapters.protocol import place
from cdxml_om.canvas.drawing import Item


def test_each_logical_component_has_one_named_adapter() -> None:
    assert set(get_args(Item)) == set(place.registry) - {object}


def test_an_empty_canvas_stays_logical_until_layout(monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[CDXMLDocument] = []
    new = CDXMLDocument.new

    def make() -> CDXMLDocument:
        doc = new()
        started.append(doc)
        return doc

    monkeypatch.setattr(CDXMLDocument, "new", make)
    canvas = Canvas()
    page = canvas.add_page(width=10, height=8)
    arrow = page.equilibrium_arrow(at=(3, 4), length=2)
    arrow.label("25 °C", gap=0.25)
    arrow.move_to((4, 4))
    arrow.set_length(3)
    assert not started
    initial = canvas.layout()
    xml, svg = initial.to_cdxml(), initial.to_svg()
    assert len(started) == 1
    arrow.translate(2, 1)
    assert (initial.to_svg(), initial.to_cdxml()) == (svg, xml)
    assert len(started) == 1
    revised = canvas.layout()
    assert revised.to_svg() != svg and revised.to_cdxml() != xml
    assert len(started) == 1
    assert canvas.layout() is revised
    assert (initial.to_svg(), initial.to_cdxml()) == (svg, xml)


@pytest.mark.parametrize("angle", [0, 30, 90, 180, 315])
@pytest.mark.parametrize("svg_first", [True, False])
def test_equilibrium_labels_follow_the_arrow_on_their_chosen_sides(
    angle: float,
    svg_first: bool,
) -> None:
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=360, height=320)
    arrow = page.equilibrium_arrow(at=(120, 80), length=100)
    arrow.label("A", side="left", gap=12, size=18)
    arrow.label("B", side="right", gap=12, size=18)
    arrow.label("25 °C", side="above", gap=6)
    arrow.label("solvent", side="above", gap=3)
    arrow.label("t = 5 min", side="below", gap=9)
    before = canvas.layout()
    arrow.move_to((170, 160))
    arrow.set_length(132)
    arrow.rotate(angle)
    current = canvas.layout()
    if svg_first:
        svg, xml = current.to_svg(), current.to_cdxml()
    else:
        xml, svg = current.to_cdxml(), current.to_svg()
    assert xml != before.to_cdxml()
    doc = CDXMLDocument.from_string(xml)
    assert not doc.validate().issues
    assert svg == doc.to_svg(padding=0, strict=True)
    group = doc.pages[0].groups[0]
    actual = group.arrows[0]
    assert actual.arrowhead_head is actual.arrowhead_tail is ArrowheadSide.HALF_LEFT
    start, end = actual.tail_3d, actual.head_3d
    assert (start.x + end.x, start.y + end.y) == pytest.approx((340, 320))
    assert (end.x - start.x) ** 2 + (end.y - start.y) ** 2 == pytest.approx(132**2)
    b = actual.geometry.bounds
    left, right, top, above, below = [t.geometry.bounds for t in group.texts]
    assert (
        b.left - left.right,
        right.left - b.right,
        b.top - top.bottom,
        top.top - above.bottom,
        below.top - b.bottom,
    ) == pytest.approx((12, 12, 6, 3, 9))
    assert all(not t.rotation_angle for t in group.texts)


def test_molecule_positions_remain_editable_in_both_representations() -> None:
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=300, height=100)
    molecule = page.molecule(at=(10, 10))
    a = molecule.atom("C", at=(10, 10))
    b = molecule.atom("N", at=(40, 10), color="blue")
    molecule.bond(a, b, order=2)
    doc = canvas.to_document()
    assert doc.auto_layout
    graph = doc.pages[0].fragments[0]
    edge = graph.bonds[0]
    assert edge.begin is graph.nodes[0] and edge.end is graph.nodes[1]
    assert edge.begin.position == Point2D(20, 20)
    old = canvas.to_cdxml()
    edge.end.geometry.translate(5, 5)
    assert edge.end.position == Point2D(55, 25)
    assert doc.to_string() != old
    assert canvas.to_cdxml() == old
    b.move_to((75, 20))
    updated = canvas.to_document().find(Bond)[0]
    assert updated.begin.position == Point2D(20, 20)
    assert updated.end.position == Point2D(85, 30)
    assert edge.end.position == Point2D(55, 25)


@pytest.mark.parametrize("reverse", [False, True])
def test_glyph_attachment_is_derived_from_direction_and_changes_after_a_move(reverse: bool) -> None:
    canvas = Canvas()
    structure = canvas.add_page(width=10, height=10).molecule()
    fe = structure.atom("Fe", at=(5, 5))
    n = structure.atom("N", at=(7, 6))
    structure.bond(n, fe) if reverse else structure.bond(fe, n)
    edge = canvas.to_document().find(Bond)[0]
    assert (edge.end_attach if reverse else edge.begin_attach) == 1
    n.move_to((4, 2))
    edge = canvas.to_document().find(Bond)[0]
    assert not edge.is_explicit(Bond.begin_attach)
    assert not edge.is_explicit(Bond.end_attach)


def test_crossing_links_follow_geometry_and_do_not_depend_on_native_ids() -> None:
    canvas = Canvas()
    page = canvas.add_page(width=10, height=10)
    profile = page.energy_profile(width=1)
    a = profile.level(at=(1, 1))
    b = profile.level(at=(8, 7))
    c = profile.level(at=(1, 7))
    d = profile.level(at=(8, 1))
    profile.path(a, b, color="red")
    profile.path(c, d, color="blue")
    doc = canvas.to_document()
    connections = [edge for edge in doc.find(Bond) if edge.crossing_bonds]
    assert len(connections) == 2
    first, second = connections
    assert first.crossing_bonds[0] is second and second.crossing_bonds[0] is first
    assert first.z < second.z
    d.move_to((8, 9))
    assert all(not edge.crossing_bonds for edge in canvas.to_document().find(Bond))
    assert first.crossing_bonds[0] is second


def test_lines_are_graphics_and_arc_angles_follow_page_axes() -> None:
    canvas = Canvas(unit="pt")
    root = canvas.add_page(width=400, height=300)
    group = root.group(at=(100, 100))
    group.line((0, 0), (25, 0), color="#336699")
    group.arc((10, 0), (0, 10), sweep=90)
    group.arrow((0, 10), (10, 0), sweep=-90)
    group.rectangle(at=(0, 0), size=(30, 10), radius=2, dashed=True)
    group.rotate(90)
    group.scale(2)
    doc = canvas.to_document()
    assert not doc.find(Fragment) and not doc.find(Node)
    native = doc.pages[0].groups[0]
    segment, box = native.graphics
    assert segment.graphic_type is GraphicType.LINE
    assert astuple(segment.bounding_box) == pytest.approx((100, 150, 100, 100))
    assert box.center_3d == Point3D(90, 130, 0)
    assert box.major_axis_end_3d == Point3D(90, 160, 0)
    assert box.minor_axis_end_3d == Point3D(80, 130, 0)
    arc, arrow = native.arrows
    assert arc.angular_size == -90 and arrow.angular_size == 90
    assert arc.tail_3d == Point3D(100, 120, 0) and arc.head_3d == Point3D(80, 100, 0)
    assert "#336699" in doc.to_svg(strict=True)
    assert canvas.to_svg() == doc.to_svg(padding=0, strict=True)


def test_drawing_does_not_use_an_external_bitmap_or_replace_text_by_paths(tmp_path: Path) -> None:
    canvas = Canvas()
    page = canvas.add_page(width=12, height=6)
    page.text("ΔG", sub("sol"), "  ", sup("5"), "TS", sup("α"), at=(1, 1), bold=True)
    canvas.save(tmp_path / "formula.svg")
    svg = etree.parse(tmp_path / "formula.svg")
    assert "".join(svg.getroot().itertext()) == "ΔGsol  5TSα"
    assert not svg.findall(".//{*}image")
    with pytest.raises(ValueError):
        canvas.save(tmp_path / "bad.png")
    assert not (tmp_path / "bad.png").exists()


def test_invalid_relations_are_rejected_before_commit() -> None:
    canvas = Canvas()
    page = canvas.add_page(width=12, height=6)
    left = page.molecule()
    right = page.molecule()
    a = left.atom("C", at=(1, 1))
    b = left.atom("C", at=(1, 2))
    c = right.atom("N", at=(3, 2))
    left.bond(a, b)
    first = page.energy_profile(width=1)
    second = page.energy_profile(width=1)
    level = first.level(at=(1, 1))
    other = second.level(at=(5, 1))
    arrow = page.equilibrium_arrow(at=(4, 3), length=2)
    previous = canvas.to_cdxml()
    for action in (
        lambda: left.bond(a, c),
        lambda: left.bond(a, a),
        lambda: left.bond(b, a),
        lambda: first.path(level, other),
        lambda: first.path(level, level),
        lambda: page.arc((1, 2), (1, 2), sweep=40),
        lambda: page.arc((1, 2), (1, 3), sweep=360),
        lambda: page.rectangle(at=(2, 2), size=(1, 1), radius=0.6),
        lambda: page.text("x", at=(1, 4), color="invalid"),
        lambda: arrow.label("no", gap=-1),
        lambda: arrow.label("no", side="center"),
    ):
        with pytest.raises(ValueError):
            action()
        assert canvas.to_cdxml() == previous
