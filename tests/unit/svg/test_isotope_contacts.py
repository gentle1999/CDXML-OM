"""Bond contacts of auto-positioned isotope labels after a native save."""

from __future__ import annotations

import pytest
from tests.unit.svg.support import NS, by_id, coords, render

from cdxml_om.svg import SVGRenderError

_CARBONYL = (
    '<fragment><n id="1" p="20 15" Isotope="13" NeedsClean="yes" NumHydrogens="0">'
    '<t p="8.05 18.90" BoundingBox="8.05 7.35 23.61 19" '
    'LabelAlignment="Left" LabelJustification="Left">'
    '<s size="10" face="64">13</s><s size="10" face="96">C</s></t></n>'
    '<n id="2" p="5.6 15" Element="8" Isotope="18" NeedsClean="yes" NumHydrogens="0">'
    '<t p="9.49 18.90" BoundingBox="-6.63 7.35 9.49 19" '
    'LabelAlignment="Right" Justification="Right">'
    '<s size="10" face="64">18</s><s size="10" face="96">O</s></t></n>'
    '<b id="3" B="1" E="2" Order="2"/></fragment>'
)


def test_isotopic_water_centers_the_oxygen_instead_of_the_entire_label() -> None:
    svg = render(
        '<fragment><n id="1" p="244.02 105.5" Element="1" Isotope="2"/>'
        '<n id="2" p="270 120.50" Element="8" Isotope="18" NumHydrogens="0"/>'
        '<n id="3" p="295.98 105.5" Element="1" Isotope="3"/>'
        '<b id="4" B="1" E="2"/><b id="5" B="2" E="3"/></fragment>',
        root='LabelSize="10"',
    )
    (label,) = by_id(svg, 2).findall(f".//{NS}text")
    assert list(label.itertext()) == ["18", "O"]
    # First baseline of D–¹⁸O–T observed after a ChemDraw 25.5 save.
    assert label.get("text-anchor") == "start"
    assert (float(label.attrib["x"]), float(label.attrib["y"])) == pytest.approx(
        (257.77, 124.4), abs=0.01
    )


def test_saved_masses_preserve_both_visible_carbonyl_strokes_and_baselines() -> None:
    svg = render(_CARBONYL, root='LabelSize="10"')
    a, b = map(coords, by_id(svg, 3))
    for x1, y1, x2, y2 in (a, b):
        assert y1 == y2 and 9.49 < x2 < x1 < 16.39 and x1 - x2 > 2
    assert a[1] != b[1]
    for identifier, mass, element, x in ((1, "13", "C", 8.05), (2, "18", "O", 9.49)):
        (row,) = by_id(svg, identifier).findall(f".//{NS}text")
        assert (float(row.attrib["x"]), float(row.attrib["y"])) == pytest.approx((x, 18.9))
        assert list(row.itertext()) == [mass, element]


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("8.05", "7.05"),
        ('Isotope="13"', 'Isotope="12"'),
        ('id="1"', 'id="1" MarginWidth="2"'),
        ('id="3"', 'id="3" MarginWidth="2"'),
    ],
)
def test_short_bonds_keep_manual_displacements_literal_labels_and_margins(
    before: str, after: str
) -> None:
    with pytest.raises(SVGRenderError, match="end labels leave no space"):
        render(_CARBONYL.replace(before, after), root='LabelSize="10"')


@pytest.mark.parametrize(
    ("direction", "origin", "box", "breaks"),
    [
        ("Above", "27.91 25.56", "27.91 17.22 43.48 37.21", "2 6"),
        ("Below", "18.05 33.90", "18.05 22.35 33.61 42.34", "4 5"),
    ],
)
def test_native_soft_wrap_keeps_the_superscript_with_its_element(
    direction: str, origin: str, box: str, breaks: str
) -> None:
    svg = render(
        '<fragment><n id="1" p="30 30" Isotope="13" NumHydrogens="1" NeedsClean="yes">'
        f'<t p="{origin}" BoundingBox="{box}" LabelAlignment="{direction}" '
        f'LabelJustification="Left" LineStarts="{breaks}">'
        '<s size="10" face="64">13</s><s size="10" face="96">CH</s></t></n>'
        '<n id="2" p="15 30"/><b id="3" B="1" E="2"/></fragment>',
        root='LabelSize="10"',
    )
    element, hydrogen = by_id(svg, 1).findall(f".//{NS}text")
    assert list(element.itertext()) == ["13", "C"]
    assert list(hydrogen.itertext()) == ["H"]
    assert (float(hydrogen.attrib["y"]) < float(element.attrib["y"])) == (direction == "Above")
    assert coords(by_id(svg, 3)[0])[0] < 30
