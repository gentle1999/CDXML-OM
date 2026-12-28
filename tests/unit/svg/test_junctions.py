"""One shared atom, with the same drawing in either bond direction."""

from __future__ import annotations

from math import hypot, sqrt

import pytest
from lxml import etree
from tests.unit.svg.support import NS, by_id, coords, render


def _junction(style: str, branches: list[tuple[int, int]], reverse: bool) -> etree.Element:
    atoms = "".join(
        f'<n id="{i}" p="{x} {y}"/>' for i, (x, y) in enumerate([(0, 0), (20, 0), *branches], 1)
    )
    lines = "".join(f'<b B="1" E="{i}"/>' for i in range(3, len(branches) + 3))
    ends = 'B="2" E="1"' if reverse else 'B="1" E="2"'
    svg = render(
        f'<fragment>{atoms}<b id="10" {ends} {style}/>{lines}</fragment>',
        root='LineWidth="0.6" BoldWidth="2" BondSpacingAbs="4"',
    )
    return by_id(svg, 10)


def _outline(group: etree.Element) -> list[tuple[float, float]]:
    (shape,) = group
    assert shape.tag == NS + "path" and shape.get("fill") == "#000000"
    d = shape.attrib["d"]
    assert d.startswith("M ") and d.endswith(" Z")
    values = [float(s) for s in d.split() if s not in {"M", "L", "Z"}]
    return list(zip(values[::2], values[1::2], strict=True))


@pytest.mark.parametrize("reverse", [False, True])
def test_double_tracks_meet_their_own_branch(reverse: bool) -> None:
    tracks = _junction('Order="2" DoublePosition="Center"', [(-10, 10), (-10, -20)], reverse)
    assert sorted(coords(line)[2:] if reverse else coords(line)[:2] for line in tracks) == [
        (-2, 2),
        (-1, -2),
    ]


@pytest.mark.parametrize("reverse", [False, True])
def test_bold_face_follows_the_extremes_of_a_fan(reverse: bool) -> None:
    branches = [(-6, -8), (-8, -6)]
    face = _outline(_junction('Display="Bold"', branches, reverse))
    assert face == _outline(_junction('Display="Bold"', branches[::-1], reverse))
    assert len(face) == 5
    assert (20, 1) in face and (20, -1) in face
    pivot = face.index((0, 0))
    assert face[pivot - 1] == pytest.approx((5 / 6, 1), abs=1e-5)
    assert face[pivot + 1] == pytest.approx((-0.375, -1))


@pytest.mark.parametrize("reverse", [False, True])
def test_wide_end_of_a_wedge_intersects_both_stroke_edges(reverse: bool) -> None:
    display = "WedgeBegin" if reverse else "WedgeEnd"
    points = _outline(_junction(f'Display="{display}"', [(-10, 10), (-10, -10)], reverse))
    tip1, top, pivot, bottom, tip2 = points
    assert (tip1, pivot, tip2) == ((20, 0.3), (0, 0), (20, -0.3))
    for x, y in (top, bottom):
        # The intersection lies on a flank of the wedge and half a pen
        # width away from the branch centerline.
        assert abs(y) == pytest.approx(1.5 - x * 1.2 / 20, abs=1e-5)
        assert (x + abs(y)) / sqrt(2) == pytest.approx(0.3, abs=1e-5)


@pytest.mark.parametrize("branches", [[(-10, 0)], [(-10, 1)], [(-10, -10), (-10, 10)]])
def test_bold_face_avoids_unbounded_or_conflicting_intersections(
    branches: list[tuple[int, int]],
) -> None:
    (line,) = _junction('Display="Bold"', branches, False)
    assert line.tag == NS + "line" and line.get("stroke-width") == "2"
    assert coords(line) == (-0.3, 0, 20, 0)


def test_solid_join_fills_an_acute_corner_and_limits_an_obtuse_overlap() -> None:
    _, corner = _junction("", [(10, 15)], False)
    assert corner.get("d") == "M 0 0 L 0 -0.3 L -0.56056 -0.3 Z"
    (line,) = _junction("", [(-10, 15)], False)
    assert coords(line)[0] == pytest.approx(-0.3 * (hypot(10, 15) - 10) / 15, abs=1e-5)
    (collinear,) = _junction("", [(-10, 0)], False)
    assert coords(collinear) == (-0.3, 0, 20, 0)
