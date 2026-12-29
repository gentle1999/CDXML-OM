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
        ('Order="2" DoublePosition="Right"', [0, -3.6]),
        ('Order="2" DoublePosition="Left" BondSpacingAbs="2"', [0, 2]),
        ('Order="3" BondSpacing="20"', [0, -4, 4]),
        ('Order="1.5" Display2="Dash" DoublePosition="Center"', [-1.8, 1.8]),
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


@pytest.mark.parametrize("mirror", [1, -1])
@pytest.mark.parametrize("reverse", [True, False])
def test_second_track_of_a_folded_ring_does_not_flip_when_the_lobes_cancel(mirror, reverse):
    # Projection of an eight-membered ring with the opposite edge
    # crossing the double bond. The two signed areas nearly cancel.
    pts = [(0, 0), (11, 9), (23, 2), (23, -12.1), (18, -3), (-7, 12), (-12, 21), (-12, 7)]
    nodes = "".join(f'<n id="{i}" p="{x} {mirror * y}"/>' for i, (x, y) in enumerate(pts, 1))
    bonds = "".join(f'<b B="{i}" E="{i % 8 + 1}"/>' for i in range(2, 9))
    ends = 'B="2" E="1"' if reverse else 'B="1" E="2"'
    svg = render(
        f'<fragment>{nodes}{bonds}<b id="9" {ends} Order="2" BondSpacingAbs="2"/></fragment>'
    )
    axis, offset = map(coords, by_id(svg, 9))
    for x, y in (axis[:2], axis[2:]):
        assert 11 * y * mirror - 9 * x == pytest.approx(0, abs=0.001)
    for x, y in (offset[:2], offset[2:]):
        assert 11 * y * mirror - 9 * x > 0


@pytest.mark.parametrize("explicit", [True, False])
@pytest.mark.parametrize("reverse", [True, False])
def test_double_bond_centers_between_two_symbols_unless_inside_a_ring(explicit, reverse):
    def symbol(i, x):
        text = "<t><s>N</s></t>" if explicit else ""
        return f'<n id="{i}" Element="7" p="{x} 0" NumHydrogens="0">{text}</n>'

    labels = [symbol(2, 0), symbol(3, 30)]
    if reverse:
        labels.reverse()

    def positions(extra="", attrs=""):
        svg = render(
            f'<fragment>{"".join(labels)}<n p="-10 -17" id="5"/><b B="5" E="2"/>'
            f'<b id="4" B="2" E="3" Order="2" BondSpacingAbs="4" {attrs}/>{extra}</fragment>'
        )
        return [coords(line)[1] for line in by_id(svg, 4)]

    assert positions() == [-2, 2]
    assert positions(attrs='DoublePosition="Right"') == [0, -4]
    assert positions('<n p="40 -17" id="6"/><b B="3" E="6"/><b B="6" E="5"/>') == [0, -4]


@pytest.mark.parametrize(("start", "end", "side"), [(1, 2, "Right"), (2, 1, "Left")])
def test_explicit_second_stroke_centers_on_saved_oxygen_in_alcohol_metabolism(start, end, side):
    svg = render(
        '<fragment><n id="1" p="485.02 389.86"><t p="480.69 394.56"><s>C</s></t></n>'
        '<n id="2" p="485.02 366.21" Element="8" NumHydrogens="0">'
        '<t p="478.93 370.91" BoundingBox="478.93 360.76 488.27 371.06"><s>O</s></t></n>'
        f'<b id="3" B="{start}" E="{end}" Order="2" DoublePosition="{side}"/></fragment>',
        root='LabelSize="12" LineWidth="1" BondSpacing="12"',
    )
    # The native PNG has its rails at 485.02 and 482.18 pt. The midpoint
    # coincides with the center of the saved O ink at 483.60 pt.
    assert [coords(line)[0] for line in by_id(svg, 3)] == pytest.approx([485.02, 482.182])


def test_cumulene_keeps_a_continuous_midline_past_an_off_axis_substituent():
    svg = render(
        '<fragment><n id="1" p="5 5"/><n id="2" p="20 30"/><n id="3" p="50 30"/>'
        '<n id="4" p="80 31"/><b B="1" E="2"/>'
        '<b id="5" B="2" E="3" Order="2" BondSpacingAbs="3"/>'
        '<b id="6" B="3" E="4" Order="2" BondSpacingAbs="3"/></fragment>'
    )
    assert [coords(line)[1] for line in by_id(svg, 5)] == [28.5, 31.5]
    assert sum(coords(line)[1] for line in by_id(svg, 6)) == pytest.approx(60)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("four_branches", [False, True])
@pytest.mark.parametrize("steep", [False, True])
def test_balanced_substituents_keep_one_double_bond_stroke_on_the_axis(
    reverse, four_branches, steep
):
    points = [(15, 30), (45, 30), (0, 55), (0, 5), (60, 5), (60, 55)]
    if steep:
        points = [(y, x) for x, y in points]
    nodes = "".join(f'<n id="{i}" p="{x} {y}"/>' for i, (x, y) in enumerate(points, 1))
    arms = '<b B="1" E="3"/><b B="2" E="5"/>'
    if four_branches:
        arms += '<b B="1" E="4"/><b B="2" E="6"/>'
    ends = 'B="2" E="1"' if reverse else 'B="1" E="2"'
    svg = render(
        f'<fragment>{nodes}{arms}<b id="7" {ends} Order="2" BondSpacingAbs="4"/></fragment>'
    )
    axis, parallel = map(coords, by_id(svg, 7))
    i = 0 if steep else 1
    assert axis[i] == axis[i + 2] == 30
    assert parallel[i] == parallel[i + 2] == 26
    assert abs(parallel[3 - i] - parallel[1 - i]) < abs(axis[3 - i] - axis[1 - i])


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


@pytest.mark.parametrize(
    "first,last,anchor,frame,label,pen,expected",
    [
        (
            "404.68 516.66",
            'p="381.12 530.26" Element="7" NumHydrogens="1" NeedsClean="yes"',
            'p="377.84 533.78" LineStarts="2 3" LabelAlignment="Below"',
            "377.84 526.26 384.39 541.31",
            '<s font="1" face="96" size="9.05">NH</s>',
            'LineWidth="2" MarginWidth="1.81" BoldWidth="3.63"',
            (385.98, 527.43),
        ),
        (
            "849.98 228.34",
            'p="819.99 229.16" NodeType="GenericNickname" GenericNickname="R"',
            'p="822.76 233.06" LabelAlignment="Right" Justification="Right"',
            "811.37 224.72 822.76 235.26",
            '<s font="1" face="96" size="10">R1</s>',
            'LineWidth="1" MarginWidth="2" BoldWidth="4"',
            (822.718, 229.086),
        ),
    ],
)
def test_wide_wedge_clears_the_facing_glyph_in_a_stacked_or_indexed_label(
    first: str,
    last: str,
    anchor: str,
    frame: str,
    label: str,
    pen: str,
    expected: tuple[float, float],
) -> None:
    # Broad-end midpoints from the native peptide drawings.
    svg = render(
        f'<fragment><n id="1" p="{first}"/><n id="2" {last}>'
        f'<t {anchor} BoundingBox="{frame}">{label}</t></n>'
        '<b id="3" B="1" E="2" Display="WedgeBegin"/></fragment>',
        root=pen,
        resources='<fonttable><font id="1" name="Arial"/></fonttable>',
    )
    _, a, b, _ = by_id(svg, 3)[0].attrib["d"].split(" L ")
    middle = tuple((float(x) + float(y)) / 2 for x, y in zip(a.split(), b.split(), strict=True))
    assert middle == pytest.approx(expected, abs=0.2)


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


@pytest.mark.parametrize(("layer", "in_front"), [("", True), ('Z="0"', False), ('Z="7"', True)])
def test_atom_stereo_tag_inherits_the_atom_layer_unless_explicit(layer, in_front):
    svg = render(
        '<graphic id="2" GraphicType="Rectangle" RectangleType="Filled" '
        'BoundingBox="1 1 60 40" Z="3"/><fragment><n id="3" p="20 18" Z="5">'
        f'<objecttag Name="stereo"><t id="4" {layer} p="30 22"><s>(R)</s></t></objecttag>'
        "</n></fragment>"
    )
    assert "".join(by_id(svg, 4).itertext()) == "(R)"
    assert (svg.index(by_id(svg, 4)) > svg.index(by_id(svg, 2))) == in_front


@pytest.mark.parametrize(
    ("symbol", "atom", "origin", "box", "expected"),
    [
        ("S", "287.64 551.71", "282.61 546.92", "282.61 540.56 292.62 548.47", (282.516, 544.723)),
        ("R", "365.59 536.71", "368.14 535.64", "368.14 529.29 378.55 537.19", (369.206, 534.079)),
        # A moved caption and a newer ink box already have their final origin.
        ("S", "287.64 551.71", "282.61 540.92", "282.61 534.56 292.62 542.47", (282.61, 540.92)),
        ("R", "253.65 99.28", "248.37 92.32", "249 86.86 258.35 93.90", (248.37, 92.32)),
    ],
)
def test_stereo_placement_recognizes_only_the_old_automatic_arial_frame(
    symbol, atom, origin, box, expected
):
    svg = render(
        f'<fragment><n id="1" p="{atom}" AS="{symbol}" ShowAtomStereo="yes">'
        f'<objecttag Name="stereo"><t id="2" p="{origin}" BoundingBox="{box}">'
        f'<s font="3" size="7.5" face="2">({symbol})</s></t></objecttag></n></fragment>',
        resources='<fonttable><font id="3" name="Arial" charset="iso-8859-1"/></fonttable>',
    )
    line = by_id(svg, 2)[0]
    assert (float(line.get("x")), float(line.get("y"))) == pytest.approx(expected, abs=0.012)


@pytest.mark.parametrize("size", [3, 6, 7, 8, 12])
def test_native_bond_stereo_label_requires_an_open_chain_or_at_least_eight_atoms(size):
    from math import cos, sin, tau

    nodes = "".join(
        f'<n id="{i + 1}" p="{40 * cos(i * tau / size):.4f} {40 * sin(i * tau / size):.4f}"/>'
        for i in range(size)
    )
    rest = "".join(
        f'<b id="{i + 30}" B="{i + 1}" E="{(i + 1) % size + 1}"/>' for i in range(1, size)
    )
    first = (
        '<b id="30" B="1" E="2" Order="2" BS="Z" ShowBondStereo="yes">'
        '<objecttag Name="stereo"><t p="12 3"><s>(Z)</s></t></objecttag>'
        '<objecttag Name="other"><t p="20 3"><s>note</s></t></objecttag></b>'
    )
    svg = render(f"<fragment>{nodes}{first}{rest}</fragment>")
    assert "note" in set(svg.itertext())
    assert ("(Z)" in set(svg.itertext())) == (size >= 8)
