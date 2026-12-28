"""Physical contracts at the canvas boundary. Expected values do not call the solver."""

from __future__ import annotations

from dataclasses import astuple
from math import cos, radians, sin

import pytest
from lxml import etree

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas, Unit

PER_INCH = [("cm", 2.54), ("mm", 25.4), ("in", 1), ("pt", 72)]


def test_default_origin_and_axes_are_independent_of_content() -> None:
    canvas = Canvas()
    assert canvas.unit is Unit.CM
    page = canvas.add_page(width=10, height=6)
    page.arrow((0, 0), (2.54, 5.08))
    page.text("outside", at=(-1, -2))
    native = canvas.to_document().pages[0]
    assert astuple(native.arrows[0].tail_3d) == (0, 0, 0)
    assert astuple(native.arrows[0].head_3d) == (72, 144, 0)
    assert astuple(native.bounding_box) == pytest.approx((0, 0, 10 * 72 / 2.54, 6 * 72 / 2.54))
    svg = etree.fromstring(canvas.layout().to_svg().encode())
    assert list(map(float, svg.get("viewBox").split())) == pytest.approx(
        (0, 0, 10 * 72 / 2.54, 6 * 72 / 2.54)
    )


@pytest.mark.parametrize(("unit", "inch"), PER_INCH)
def test_equivalent_physical_drawings_are_identical(unit: str, inch: float) -> None:
    def draw(units: str, length: float) -> tuple[str, str]:
        canvas = Canvas(unit=units)
        page = canvas.add_page(width=4 * length, height=3 * length)
        group = page.group(at=(length, length))
        group.text("A", at=(length / 2, length / 2), size=length / 6)
        group.rectangle(at=(0, 0), size=(2 * length, length), radius=length / 8, dashed=True)
        group.arrow((0, 0), (length, length), sweep=90)
        group.line((0, 0), (0, length / 2))
        arrow = group.equilibrium_arrow(at=(length, length / 3), length=length)
        arrow.label("25 °C", gap=length / 12)
        profile = group.energy_profile(width=length / 3)
        a = profile.level(at=(0, length / 3))
        b = profile.level(at=(length / 2, length / 6))
        profile.path(a, b)
        mol = group.molecule(at=(length, 0))
        mol.bond(mol.atom("C", at=(0, 0)), mol.atom("N", at=(length / 4, length / 4)))
        output = canvas.layout()
        return output.to_cdxml(), output.to_svg()

    assert draw(unit, inch) == draw("pt", 72)
    assert Unit(unit).convert(inch, "pt") == pytest.approx(72)


@pytest.mark.parametrize(("unit", "inch"), PER_INCH)
def test_unit_change_is_a_view_and_new_inputs_use_it(unit: str, inch: float) -> None:
    canvas = Canvas(unit="in")
    page = canvas.add_page(width=8, height=4)
    group = page.group(at=(1, 2))
    level = group.energy_profile(width=0.5).level(at=(3, 0))
    arrow = group.equilibrium_arrow(at=(2, 1), length=1.5)
    title = level.text("TS", at=(0, -0.2), size=0.15)
    frame = group.rectangle(at=(0, 0), size=(2, 1), radius=0.25)
    line = group.line((0, 0), (0, 1))
    initial = canvas.layout()
    canvas.unit = unit
    assert page.size == pytest.approx((8 * inch, 4 * inch))
    assert group.position == pytest.approx((inch, 2 * inch))
    assert level.position == pytest.approx((3 * inch, 0))
    assert level.width == pytest.approx(inch / 2)
    assert title.size == pytest.approx(0.15 * inch)
    assert arrow.length == pytest.approx(1.5 * inch)
    assert frame.size == pytest.approx((2 * inch, inch))
    assert frame.radius == pytest.approx(0.25 * inch)
    assert line.end == pytest.approx((0, inch))
    assert canvas.layout().to_cdxml() == initial.to_cdxml()
    assert canvas.layout().to_svg() == initial.to_svg()
    level.width = inch
    arrow.length = inch / 2
    group.translate(inch, -inch)
    canvas.unit = Unit.PT
    assert level.width == pytest.approx(72)
    assert arrow.length == pytest.approx(36)
    assert group.position == pytest.approx((144, 72))
    assert title.page_position == pytest.approx((360, 57.6))
    assert page.size == pytest.approx((576, 288))


@pytest.mark.parametrize("degrees", [0, 30, 90, 180, -75])
@pytest.mark.parametrize("zoom", [0.5, 1, 1.75])
def test_nested_local_frames_and_explicit_pivot(degrees: float, zoom: float) -> None:
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=500, height=500)
    outer = page.group(at=(80, 110))
    inner = outer.group(at=(20, 5))
    anchor = inner.text("G", at=(3, -4))
    inner.rotate(90)
    inner.scale(2)
    outer.rotate(degrees, origin=(100, 100))
    outer.scale(zoom, origin=(100, 100))
    p = complex(80, 110) + complex(20, 5) + complex(3, -4) * 2j
    rot = complex(cos(radians(degrees)), sin(radians(degrees)))
    pivot = complex(100, 100)
    result = pivot + (p - pivot) * rot * zoom
    expected = result.real, result.imag
    assert anchor.position == (3, -4)
    assert inner.to_page((3, -4)) == pytest.approx(expected)
    assert inner.from_page(expected) == pytest.approx((3, -4))
    assert anchor.page_position == pytest.approx(expected)
    native = canvas.to_document().pages[0].groups[0].groups[0].texts[0]
    assert astuple(native.position) == pytest.approx(expected)
    assert native.rotation_angle / 65536 == pytest.approx((degrees + 90) % 360)
    assert native.runs[0].size == pytest.approx(20 * zoom)
    anchor.page_position = (100, 110)
    assert anchor.page_position == pytest.approx((100, 110))
    assert anchor.position == pytest.approx(inner.from_page((100, 110)))
    anchor.position = (1, 3)
    assert anchor.page_position == pytest.approx(inner.to_page((1, 3)))


def test_each_page_has_its_own_origin_and_size() -> None:
    canvas = Canvas(unit="in")
    canvas.add_page(width=1, height=2).text("one", at=(0, 1))
    canvas.unit = "mm"
    canvas.add_page(width=50.8, height=25.4).text("two", at=(0, 25.4))
    drawing = canvas.layout()
    doc = CDXMLDocument.from_string(drawing.to_cdxml())
    assert [astuple(p.texts[0].position) for p in doc.pages] == [(0, 72), (0, 72)]
    for i, frame in enumerate(["0 0 72 144", "0 0 144 72"], 1):
        svg = drawing.to_svg(page=i)
        assert etree.fromstring(svg.encode()).get("viewBox") == frame
        assert "".join(etree.fromstring(svg.encode()).itertext()) == ("one", "two")[i - 1]
        assert doc.to_svg(page=i, frame="page", padding=0, strict=True) == svg
    for invalid in [0, 3]:
        with pytest.raises(ValueError, match="unavailable"):
            drawing.to_svg(page=invalid)


@pytest.mark.parametrize("value", [0, -1, float("nan"), float("inf"), True])
def test_rejected_dimensions_and_transforms_do_not_mutate_the_canvas(value: float) -> None:
    canvas = Canvas()
    with pytest.raises(ValueError):
        canvas.add_page(width=value, height=1)
    assert not canvas.pages
    page = canvas.add_page(width=8, height=5)
    level = page.energy_profile(width=1).level(at=(3, 2))
    before = canvas.layout().to_cdxml()
    with pytest.raises(ValueError):
        level.width = value
    with pytest.raises(ValueError):
        level.scale(value)
    with pytest.raises(ValueError):
        page.rectangle(at=(0, 0), size=(1, value))
    assert canvas.layout().to_cdxml() == before


def test_reject_ambiguous_units_and_nonfinite_coordinates() -> None:
    with pytest.raises(ValueError):
        Canvas(unit="px")
    canvas = Canvas()
    with pytest.raises(ValueError):
        canvas.unit = "unknown"
    assert canvas.unit == "cm"
    with pytest.raises(ValueError, match="page"):
        canvas.layout()
    page = canvas.add_page(width=5, height=4)
    with pytest.raises(ValueError):
        page.text("invalid", at=(float("nan"), 1))
    assert not page.children
