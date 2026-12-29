"""Arrowheads meet the chord cut from the ellipse, even on short arcs."""

from __future__ import annotations

import math

import pytest
from lxml import etree
from tests.paths import FIXTURES
from tests.unit.svg.support import by_id, render

from cdxml_om import CDXMLDocument

_Point = tuple[float, float]


def _join(head: etree.Element) -> _Point:
    # The two cubic returns on a filled reaction head share one tangent.
    sides, first, last = head.attrib["d"].split(" C ")
    wing, tip, other = (list(map(float, xy.split())) for xy in sides[2:].split(" L "))
    _, _, a, b, x, y = map(float, first.split())
    u, v = map(float, last.split()[:2])
    assert ((a + u) / 2, (b + v) / 2) == pytest.approx((x, y), abs=1e-5)
    # The back of the head is perpendicular to the chord ending at the tip.
    dot = (wing[0] - other[0]) * (x - tip[0]) + (wing[1] - other[1]) * (y - tip[1])
    assert dot == pytest.approx(0, abs=1e-4)
    return x, y


@pytest.mark.parametrize(
    "name,expected",
    [
        (
            "FigS27",
            {104219: (303.754, 283.603), 104220: (390.6065, 332.799), 104222: (632.215, 333.5155)},
        ),
        (
            "FigS31",
            {87242: (758.785, 363.545), 87243: (728.875, 318.4855), 87244: (778.4, 410.326)},
        ),
    ],
)
def test_feng_arcs_end_at_the_chemdraw_shaft_join(name: str, expected: dict[int, _Point]) -> None:
    # Coordinates measured in the ChemDraw 25.5 EPS of the CC BY drawings.
    doc = CDXMLDocument.from_file(FIXTURES / f"literature/feng-2026/{name}.cdxml")
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    for identifier, target in expected.items():
        shaft, head = by_id(svg, identifier)
        join = tuple(map(float, shaft.attrib["d"].split()[-2:]))
        assert join == pytest.approx(target, abs=0.01)
        assert join == pytest.approx(_join(head), abs=1e-5)


def _arrow(
    attrs: str, *, kind: str = "Solid", heads: str = 'ArrowheadHead="Full"'
) -> etree.Element:
    svg = render(
        f'<arrow id="2" {attrs} {heads} ArrowheadType="{kind}" '
        'HeadSize="800" ArrowheadCenterSize="700" ArrowheadWidth="200"/>',
        root='LineWidth="0.6"',
    )
    return by_id(svg, 2)


@pytest.mark.parametrize(
    "geometry,target",
    [
        (
            'Tail3D="70 52 0" Head3D="79 70 0" Center3D="70 70 0" '
            'MajorAxisEnd3D="79 70 0" MinorAxisEnd3D="70 88 0" AngularSize="-90"',
            (78.7695, 65.951),
        ),
        (
            'Tail3D="61 165 0" Head3D="70 183 0" Center3D="70 165 0" '
            'MajorAxisEnd3D="79 165 0" MinorAxisEnd3D="70 183 0" AngularSize="90"',
            (66.282, 181.3925),
        ),
    ],
)
def test_ellipse_fits_each_direction_to_a_chord(geometry: str, target: _Point) -> None:
    shaft, head = _arrow(geometry)
    assert " A 9 18 " in shaft.attrib["d"]
    assert _join(head) == pytest.approx(target, abs=0.01)


@pytest.mark.parametrize(
    "geometry,expected",
    [
        (
            'Center3D="133.75 111.88 0" MajorAxisEnd3D="393.86 111.88 0" '
            'MinorAxisEnd3D="133.75 422.18 0" AngularSize="60.3" '
            'Tail3D="207.68 409.38 0" Head3D="387 182.67 0"',
            (291.713, 379.664, 360.510, 296.380, 384.188, 195.709),
        ),
        (
            'Center3D="653.16 310.8 0" MajorAxisEnd3D="936.72 310.8 0" '
            'MinorAxisEnd3D="653.16 502.64 0" AngularSize="-62.6" '
            'Tail3D="410.58 410.15 0" Head3D="411.16 210.82 0"',
            (359.994, 353.608, 356.856, 279.404, 402.585, 221),
        ),
    ],
)
def test_native_partial_ellipses_match_both_handles_and_the_join(geometry, expected):
    # ChemDraw 26, Alcohol Metabolism. Fitting only the endpoints leaves
    # several pixels of error in the middle of these long shafts at 300 dpi.
    svg = render(
        f'<arrow id="2" {geometry} ArrowheadHead="Full" ArrowheadType="Solid" '
        'HeadSize="1500" ArrowheadCenterSize="1313" ArrowheadWidth="375"/>',
        root='LineWidth="1"',
    )
    shaft, head = by_id(svg, 2)
    _, cubic = shaft.attrib["d"].split(" C ")
    controls = tuple(map(float, cubic.split()))
    assert controls == pytest.approx(expected, abs=0.015)
    assert controls[-2:] == pytest.approx(_join(head), abs=1e-5)


def test_rotated_half_ellipse_turns_about_its_saved_axes():
    shaft, head = _arrow(
        'Center3D="272.22 257.18 0" MajorAxisEnd3D="294.35 259.86 0" '
        'MinorAxisEnd3D="270.3 273.13 0" AngularSize="180" '
        'Tail3D="251.34 250.46 0" Head3D="293.1 263.9 0"'
    )
    _, first, last = shaft.attrib["d"].split(" C ")
    # The first full quadrant ends before the partial turn into the head.
    assert tuple(map(float, first.split())) == pytest.approx(
        (247.155, 258.581, 253.110, 268.183, 264.634, 271.892), abs=0.015
    )
    assert tuple(map(float, last.split()[-2:])) == pytest.approx(_join(head), abs=1e-5)


def test_quarter_circle_uses_the_native_cubic_and_nominal_split_angle() -> None:
    axes = (
        'Tail3D="270.61522 330.38478 0" Head3D="307.38478 330.38478 0" '
        'Center3D="289 312 0" MajorAxisEnd3D="315 312 0" MinorAxisEnd3D="289 338 0" '
    )
    (quarter,) = _arrow(axes + 'AngularSize="90"', heads="")
    _, controls = quarter.attrib["d"].split(" C ")
    # The control points in the original EPS lie inside the handles of a
    # conventional cubic approximation of a 90 degree arc.
    assert tuple(map(float, controls.split())) == pytest.approx(
        (280.34, 340.1095, 297.66, 340.1095, 307.385, 330.385), abs=0.002
    )
    (longer,) = _arrow(axes + 'AngularSize="90.1"', heads="")
    assert " A 26 26 " in longer.attrib["d"]


def test_short_arc_fits_both_ends_separately() -> None:
    shaft, head, tail = _arrow(
        'Tail3D="171.31371 271.31371 0" Head3D="175.03508 265.47232 0" '
        'Center3D="160 260 0" MajorAxisEnd3D="176 260 0" MinorAxisEnd3D="160 276 0" '
        'AngularSize="25"',
        heads='ArrowheadHead="Full" ArrowheadTail="Full"',
    )
    parts = shaft.attrib["d"].split()
    for coords, shape, target in [
        (parts[1:3], tail, (172.834, 269.5545)),
        (parts[-2:], head, (174.083, 267.5935)),
    ]:
        assert tuple(map(float, coords)) == pytest.approx(target, abs=0.01)
        assert _join(shape) == pytest.approx(target, abs=0.01)


@pytest.mark.parametrize("sign", [1, -1])
def test_large_arc_flag_tracks_the_painted_interval(sign: int) -> None:
    theta = math.radians(sign * 190)
    x, y = 9 * math.cos(theta), -9 * math.sin(theta)
    geometry = f'Tail3D="9 0 0" Head3D="{x} {y} 0" Center3D="0 0 0" AngularSize="{sign * 190}"'
    full, *_ = _arrow(geometry, kind="Angle")
    cut, *_ = _arrow(geometry)
    assert full.attrib["d"].split()[7:9] == ["1", str(int(sign < 0))]
    assert tuple(map(float, full.attrib["d"].split()[-2:])) == pytest.approx((x, y), abs=1e-5)
    assert cut.attrib["d"].split()[7:9] == ["0", str(int(sign < 0))]
