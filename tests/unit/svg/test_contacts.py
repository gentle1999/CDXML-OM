"""Bond contacts measured in independent ChemDraw EPS exports."""

from __future__ import annotations

from math import cos, radians, sin

import pytest
from tests.unit.svg.support import by_id, coords, render

_FONT = '<fonttable><font id="3" name="Arial"/></fonttable>'


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    ("symbol", "angle", "width", "margin", "distance"),
    [
        ("N", -150, 0.6, 1.59, 5.595),
        ("N", 0, 0.6, 1.59, 4.379),
        ("N", 30, 0.6, 1.59, 5.885),
        ("N", 60, 0.6, 1.59, 6.326),
        ("N", 90, 0.6, 1.59, 5.448),
        ("N", 135, 0.6, 1.59, 6.306),
        ("N", 30, 1.3, 0.6, 4.519),
        ("O", -150, 0.6, 1.59, 4.925),
        ("O", 0, 0.6, 1.59, 5.001),
        ("O", 30, 0.6, 1.59, 5.371),
        ("O", 90, 0.6, 1.59, 5.573),
        ("O", 135, 0.6, 1.59, 5.495),
    ],
)
def test_bond_contacts_follow_ink_in_the_direction_of_the_stroke(
    symbol: str, angle: int, width: float, margin: float, distance: float, reverse: bool
) -> None:
    if symbol == "N":
        element, x, box = 7, 36.39, "36.39 35.56 43.61 43.9"
    else:
        element, x, box = 8, 36.11, "36.11 35.38 43.89 44"
    dx, dy = cos(radians(angle)), sin(radians(angle))
    ends = 'B="2" E="1"' if reverse else 'B="1" E="2"'
    svg = render(
        f'<fragment><n id="1" p="40 40" Element="{element}" NumHydrogens="0">'
        f'<t p="{x} 43.9" BoundingBox="{box}" LabelJustification="Left">'
        f'<s font="3" size="10" face="96">{symbol}</s></t></n>'
        f'<n id="2" p="{40 + 44 * dx} {40 + 44 * dy}"/><b id="3" {ends}/></fragment>',
        root=f'LineWidth="{width}" MarginWidth="{margin}"',
        resources=_FONT,
    )
    line = coords(by_id(svg, 3)[0])
    a, b = line[2:] if reverse else line[:2]
    assert (a - 40) * dx + (b - 40) * dy == pytest.approx(distance, abs=0.08)
    assert (a - 40) * dy - (b - 40) * dx == pytest.approx(0, abs=1e-5)


def test_a_displaced_label_does_not_trim_a_bond_at_the_original_atom() -> None:
    svg = render(
        '<fragment><n id="1" p="10 10" Element="7" NumHydrogens="0">'
        '<t p="36.39 43.9" BoundingBox="36.39 35.56 43.61 43.9" LabelJustification="Left">'
        '<s font="3" size="10">N</s></t></n><n id="2" p="60 10"/>'
        '<b id="3" B="1" E="2"/></fragment>',
        resources=_FONT,
    )
    assert coords(by_id(svg, 3)[0]) == (10, 10, 60, 10)
