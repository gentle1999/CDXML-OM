"""The two physical tracks of an unspecified double bond intersect."""

from __future__ import annotations

from math import hypot

import pytest
from lxml import etree
from tests.unit.svg.support import NS, SAVED, by_id, coords, render
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Bond, BondDisplay, BondOrder
from cdxml_om.canvas import Canvas


@pytest.mark.parametrize("code", ["B15", "C15", "B27", "C27"])
def test_chemdraw_both_substituent_layouts_survive_logical_rebuild(code):
    # ChemDraw moves the first carbon right one point in each C sample.
    board = Canvas.from_file(SAVED / f"{code}.cdxml", unit="pt")
    original = board.to_svg()
    rebuilt = board.rebuild()
    assert svg_without_cdxml_ids(original) == svg_without_cdxml_ids(rebuilt.to_svg())
    (crossed,) = [b for b in rebuilt.to_document().find(Bond) if b.display is BondDisplay.WAVY]
    assert crossed.order == BondOrder.DOUBLE
    start = 120 if code.startswith("B") else 121
    other = 120 - (140 - start) * 0.18
    first, second = map(coords, by_id(etree.fromstring(original.encode()), 14633))
    assert first[0] == start and second[2] == 140
    assert first[1] == second[3] == 120
    assert first[3] == second[1] == pytest.approx(other)
    assert first[0] < second[0] < first[2]
    assert (first[2] < second[2]) == code.endswith("27")


def _intersects(strokes):
    a, b = strokes
    assert a.tag == b.tag == NS + "line"

    def separates(first, second):
        x, y, u, v = coords(first)
        p, q, r, s = coords(second)
        left = (p - x) * (v - y) - (q - y) * (u - x)
        right = (r - x) * (v - y) - (s - y) * (u - x)
        return left * right < 0

    return separates(a, b) and separates(b, a)


@pytest.mark.parametrize(
    "smiles,crossed",
    [
        ("CC=CC", True),
        ("CC=NO", True),
        ("C1=CCCCCCC1", True),
        ("F/C=C/F", False),
        ("F/C=C\\F", False),
        ("C=C", False),
    ],
)
def test_rdkit_import_uses_the_same_double_bond_convention_as_its_native_export(smiles, crossed):
    chem = pytest.importorskip("rdkit.Chem")
    board = Canvas(unit="pt")
    board.add_page(width=300, height=200).molecule_from_smiles(smiles, at=(150, 100))
    (bond,) = [b for b in board.layout().to_document().find(Bond) if b.order == BondOrder.DOUBLE]
    assert (bond.display is BondDisplay.WAVY) == crossed
    assert _intersects(by_id(etree.fromstring(board.to_svg().encode()), bond.id)) == crossed
    reopened = Canvas.from_string(board.to_cdxml())
    assert svg_without_cdxml_ids(reopened.rebuild().to_svg()) == svg_without_cdxml_ids(
        board.to_svg()
    )
    if hasattr(chem, "MolToCDXMLBlock") and chem.HasChemDrawCDXSupport():
        raw = chem.MolToCDXMLBlock(chem.MolFromSmiles(smiles))
        original = etree.fromstring(raw.encode())
        (native,) = original.findall(".//b[@Order='2']")
        assert (native.get("Display") == "Wavy") == crossed


@pytest.mark.parametrize("hetero", [False, True])
def test_rdkit_oblique_unknown_double_is_distinct_from_a_wavy_single_and_an_ez_double(hetero):
    # RDKit 2026.09.3 native butene and oxime coordinates. CDXML can omit
    # DoublePosition, BS and explicit labels for these terminal heteroatoms.
    middle = 'Element="7"' if hetero else ""
    end = 'Element="8"' if hetero else ""
    fragment = (
        '<fragment id="3"><n id="4" p="-38.01 2.62"/><n id="5" p="-11.51 -8.66"/>'
        f'<n id="6" p="11.51 8.66" {middle}/><n id="7" p="38.01 -2.62" {end}/>'
        '<b id="8" B="4" E="5"/><b id="9" B="5" E="6" Order="2" Display="Wavy"/>'
        '<b id="10" B="6" E="7"/></fragment>'
    )

    assert _intersects(by_id(render(fragment), 9))
    assert not _intersects(by_id(render(fragment.replace('Display="Wavy"', "")), 9))
    (single,) = by_id(render(fragment.replace('Order="2"', "")), 9)
    assert single.tag == NS + "path" and "C" in single.get("d")


@pytest.mark.parametrize("position,x", [("Center", 20), ("Left", 26), ("Right", 14)])
@pytest.mark.parametrize("upper_first", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
def test_occlusion_is_cut_from_the_two_actual_diagonals(position, x, upper_first, reverse):
    start, end = (4, 3) if reverse else (3, 4)
    if reverse:
        x = 40 - x
    lower = '<b id="5" B="1" E="2" CrossingBonds="6" Z="1"/>'
    upper = (
        f'<b id="6" B="{start}" E="{end}" CrossingBonds="5" Z="2" Order="2" Display="Wavy" '
        f'DoublePosition="{position}" BondSpacingAbs="12"/>'
    )
    native = (
        '<fragment><n id="1" p="0 0"/><n id="2" p="40 0"/>'
        '<n id="3" p="20 -20"/><n id="4" p="20 20"/>'
        + (upper + lower if upper_first else lower + upper)
        + "</fragment>"
    )
    svg = render(native, root='LineWidth="2" MarginWidth="1"')
    (path,) = by_id(svg, 5)
    assert path.tag == NS + "path"
    # A vertical run of 40 pt changes tracks by 12 pt. At the centre,
    # each stroke cuts 1 pt of pen plus 1 pt of margin in its own normal.
    radius = 2 * hypot(1, 12 / 40)
    paths = path.attrib["d"].removesuffix(" Z").removeprefix("M ").split(" Z M ")
    assert len(paths) == 2
    cuts = [
        float(px)
        for part in paths
        for px, py in (vertex.split() for vertex in part.split(" L "))
        if float(py) == 0
    ]
    assert sorted(cuts) == pytest.approx([x - radius, x + radius], abs=1e-5)
