from __future__ import annotations

import pytest
from tests.unit.svg.support import NS, by_id, coords, render, saved

from cdxml_om import CDXMLDocument
from cdxml_om.svg import render_page


def molecule(attrs: str, nodes: str = "") -> str:
    return (
        '<fragment id="1"><n id="2" p="0 0"/><n id="3" p="20 0"/>'
        f'{nodes}<b id="4" B="2" E="3" {attrs}/></fragment>'
    )


@pytest.mark.parametrize(
    "attrs,heights",
    [
        ("", [0]),
        ('Order="2"', [-1.8, 1.8]),
        ('Order="2" DoublePosition="Right"', [0, 3.6]),
        ('Order="2" DoublePosition="Left" BondSpacingAbs="2"', [0, -2]),
        ('Order="3" BondSpacing="20"', [0, -4, 4]),
        ('Order="1.5"', [-1.8, 1.8]),
    ],
)
def test_bond_order_and_spacing(attrs: str, heights: list[float]) -> None:
    lines = by_id(render(molecule(attrs)), 4).findall(NS + "line")
    assert [float(line.attrib["y1"]) for line in lines] == pytest.approx(heights)
    if "1.5" in attrs:
        assert lines[1].get("stroke-dasharray")
        assert not lines[0].get("stroke-dasharray")


def test_ring_stroke_follows_the_polygon_and_stops_at_angle_bisectors() -> None:
    nodes = (
        '<n p="20 20" id="5"/><n p="0 20" id="6"/><b B="3" E="5"/><b B="5" E="6"/><b B="6" E="2"/>'
    )
    second = by_id(render(molecule('Order="2"', nodes)), 4)[1]
    assert coords(second) == pytest.approx((3.6, 3.6, 16.4, 3.6))


@pytest.mark.parametrize("code", ["B15", "B27"])
def test_crossed_double_bonds_are_two_intersecting_lines(code: str) -> None:
    edge = by_id(saved(code), 14633)
    a, b = map(coords, edge)
    assert a[1] == b[3] == 120 and a[3] == b[1] == 116.4
    assert a[0] < b[0] < a[2] and b[2] > b[0]


def test_trans_and_cis_double_bonds_keep_stereo_annotations() -> None:
    svg = saved("B04")
    assert {"(E)", "(Z)"} == set(svg.itertext())
    for identifier in (14633, 14644):
        a, b = map(coords, by_id(svg, identifier))
        assert a[1] == a[3] == 120
        assert b[1] == b[3] == 116.4


@pytest.mark.parametrize(
    "attrs", ['Order="2" DoublePosition="Left"', 'Order="2" DoublePosition="Center"', 'Order="3"']
)
def test_parallel_tracks_clear_the_same_plane_at_an_oblique_atom_label(attrs: str) -> None:
    svg = render(
        '<fragment><n id="1" p="0 0"/><n id="2" p="30 40" Element="7" NumHydrogens="0">'
        '<t p="26.39 43.9" BoundingBox="26.39 35.56 33.61 43.9"><s size="10">N</s></t></n>'
        f'<b id="3" B="1" E="2" BondSpacingAbs="3" {attrs}/></fragment>'
    )
    ends = [coords(line)[2:] for line in by_id(svg, 3)]
    assert len(set(ends)) == (3 if 'Order="3"' in attrs else 2)
    distances = [x * 0.6 + y * 0.8 for x, y in ends]
    assert 40 < distances[0] < 49
    assert distances == pytest.approx([distances[0]] * len(ends), abs=1e-5)


@pytest.mark.parametrize("display", ["Dash", "Dot", "DashDot"])
def test_dash_patterns(display: str) -> None:
    line = by_id(render(molecule(f'Display="{display}"')), 4)[0]
    assert line.tag == NS + "line" and line.get("stroke-dasharray")


@pytest.mark.parametrize("display", ["WedgeBegin", "WedgeEnd", "HollowWedgeBegin", "Wavy"])
def test_stereo_bond_paths(display: str) -> None:
    path = by_id(render(molecule(f'Display="{display}"')), 4)[0]
    assert path.tag == NS + "path"
    if display == "Wavy":
        assert "C " in path.attrib["d"]
    elif display == "HollowWedgeBegin":
        assert path.get("fill") == "none"
    else:
        assert path.get("fill") == "#000000"
        assert path.attrib["d"].startswith("M 0 " if display == "WedgeBegin" else "M 20 ")


def test_hashed_wedge_is_tapered_and_work_is_bounded() -> None:
    bars = by_id(render(molecule('Display="WedgedHashBegin" HashSpacing="0.001"')), 4)
    assert 1 < len(bars) <= 1025
    assert float(bars[0].attrib["d"].split()[2]) < float(bars[-1].attrib["d"].split()[2])


def test_waves_use_the_bold_width_and_leave_space_for_the_hydroxyl() -> None:
    path = by_id(saved("B26"), 14642)[0].attrib["d"]
    assert path.startswith("M 120 120 C 120.6348 120 121.15 ")
    assert path.count(" C ") == 13
    assert path.split()[-2] == "121.15"
    assert float(path.split()[-1]) == pytest.approx(106.154, abs=0.01)
    first = by_id(render(molecule('Display="Wavy" BoldWidth="4" HashSpacing="1"')), 4)
    second = by_id(render(molecule('Display="Wavy" BoldWidth="4" HashSpacing="9"')), 4)
    assert first[0].attrib["d"] == second[0].attrib["d"]
    assert first[0].attrib["d"].count(" C ") == 10
    assert first[0].attrib["d"].endswith(" 20 0")


@pytest.mark.parametrize(
    ("start", "length", "bold", "count", "end"),
    [
        (0, 1.5, 4, 1, (0.85714, 2)),
        (0, 3.99, 2, 3, (3, -1)),
        (0, 4.01, 2, 4, (4, 0)),
        (0, 4.64, 2.3, 5, (4.608, 1.15)),
        # In native EPS exports the last quarter at an exact tie depends
        # on rounding at the *absolute* position of each preceding crest.
        (50, 13, 2, 13, (62.07143, 1)),
        (350, 13, 2, 14, (363, 0)),
    ],
)
def test_wavy_bond_emits_only_complete_quarters(
    start: int, length: float, bold: float, count: int, end: tuple[float, float]
) -> None:
    svg = render(
        f'<fragment><n id="1" p="{start} 0"/><n id="2" p="{start + length} 0"/>'
        f'<b id="3" B="1" E="2" Display="Wavy" BoldWidth="{bold}"/></fragment>'
    )
    d = by_id(svg, 3)[0].attrib["d"]
    assert d.count(" C ") == count
    assert tuple(map(float, d.split()[-2:])) == pytest.approx(end, abs=0.001)


def test_long_wavy_bond_bounds_the_number_of_control_points() -> None:
    svg = render(molecule('Display="Wavy" BoldWidth="0.01"').replace('p="20 0"', 'p="4096 0"'))
    d = by_id(svg, 4)[0].attrib["d"]
    assert d.count(" C ") == 2048 and d.endswith(" 4096 0")


def test_crossing_bond_is_cut_under_the_higher_stroke() -> None:
    body = (
        '<fragment><n id="1" p="0 10"/><n id="2" p="20 10"/>'
        '<n id="3" p="10 0"/><n id="4" p="10 20"/>'
        '<b id="5" B="1" E="2" CrossingBonds="6" Z="1"/>'
        '<b id="6" B="3" E="4" CrossingBonds="5" Z="2"/></fragment>'
    )
    svg = render(body)
    first, second = map(coords, by_id(svg, 5))
    assert first[2] < 10 < second[0]
    assert coords(by_id(svg, 6)[0]) == (10, 0, 10, 20)
    assert not svg.findall(".//" + NS + "rect")


def test_explicit_label_prevents_drawing_its_internal_fragment_and_clips_the_bond() -> None:
    svg = render(
        '<fragment><n id="10" NodeType="Nickname" p="0 0"><t p="-3 4">'
        '<s>Ph</s></t><fragment><n id="20" p="7 0"/><n id="21" p="18 0"/>'
        '<b id="22" B="20" E="21"/></fragment></n>'
        '<n id="11" p="30 0" Element="8" Charge="-1" Isotope="18"/>'
        '<b id="12" B="10" E="11"/></fragment>'
    )
    assert "".join(svg.itertext()) == "Ph18O−"
    assert [g.get("data-cdxml-id") for g in svg] == ["10", "11", "12"]
    x, _, end, _ = coords(by_id(svg, 12)[0])
    assert 0 < x < end < 30


def test_bond_attachment_can_target_second_character() -> None:
    svg = render(
        '<fragment><n id="1" p="3 10" Element="26"><t p="0 14" LabelAlignment="Left" '
        'BoundingBox="0 6 12 16"><s>Fe</s></t></n><n id="2" p="9 30"/>'
        '<b id="3" B="1" E="2" BeginAttach="1"/></fragment>'
    )
    assert coords(by_id(svg, 3)[0])[0] == 9


def test_separate_charge_mark_leaves_carbon_implicit() -> None:
    svg = render(
        '<fragment><n id="1" p="0 0" Charge="1"/><n id="2" p="12 0"/>'
        '<b id="3" B="1" E="2"/></fragment>'
        '<graphic GraphicType="Symbol" SymbolType="RadicalCation" BoundingBox="1 4 6 4">'
        '<represent attribute="Charge" object="1"/></graphic>'
    )
    assert not list(svg.itertext())
    assert coords(by_id(svg, 3)[0]) == (0, 0, 12, 0)
    assert len(svg.findall(".//" + NS + "circle")) == 1


def test_area_uses_a_connected_perimeter_before_the_bond_layer() -> None:
    nodes = (
        '<n id="5" p="20 12"/><n id="6" p="0 12"/>'
        '<b id="7" B="2" E="6"/><b id="8" B="5" E="6"/><b id="9" B="3" E="5"/>'
        '<ColoredMolecularArea id="10" BasisObjects="4 8 9 7" bgcolor="2"/>'
    )
    svg = render(
        molecule("", nodes), resources='<colortable><color r="1" g="0" b="0"/></colortable>'
    )
    assert svg[0] == by_id(svg, 10)
    assert svg[0][0].attrib == {"points": "0 0 20 0 20 12 0 12", "fill": "#ff0000"}
    doc = CDXMLDocument.from_string(
        "<CDXML><page>" + molecule("", nodes.replace("4 8 9 7", "4 8 9")) + "</page></CDXML>"
    )
    result = render_page(doc.pages[0])
    assert len(result.issues) == 1 and result.issues[0].object_id == "10"
    assert "<polygon" not in result.svg
