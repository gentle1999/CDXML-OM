"""Hand-written first shells. No toolkit or project annotations supply a configuration."""

from __future__ import annotations

from collections import defaultdict
from itertools import permutations, product
from math import atan2, cos, degrees, radians, sin
from xml.etree import ElementTree as ET

import pytest

from cdxml_om.canvas import Canvas, Molecule, StereoCenter, StereoClass
from cdxml_om.canvas.coordination import TEMPLATES, CoordinationView, depths


def _shell(kind, *, mirror=False, invert=False):
    # Independent reference view of permutation 1, in Cartesian coordinates.
    element, angles, strokes = {
        "SP": (78, (45, -45, -135, 135), "...."),
        "TB": (26, (90, 0, 150, 210, 270), "..-+."),
        "OH": (27, (90, -30, 30, 150, 210, 270), ".+--+."),
    }[kind]
    root = ET.fromstring('<CDXML><page BoundingBox="0 0 120 120"><fragment/></page></CDXML>')
    fragment = root[0][0]
    ET.SubElement(fragment, "n", id="1", p="60 60", Element=str(element), NumHydrogens="0")
    for j, angle in enumerate(angles):
        # Deliberately unequal lengths, including an overall in-plane rotation.
        length = 26 + 3 * j
        x = length * cos(radians(angle + 31))
        y = length * sin(radians(angle + 31))
        p = f"{60 - x if mirror else 60 + x:.2f} {60 - y:.2f}"
        ET.SubElement(fragment, "n", id=str(2 + j), p=p, Element=str((9, 17, 35, 53, 7, 8)[j]))
    for j, code in enumerate(strokes):
        edge = ET.SubElement(fragment, "b", id=str(10 + j), B="1", E=str(2 + j))
        if code != ".":
            edge.set("Display", "WedgeBegin" if (code == "+") != invert else "WedgedHashBegin")
    return root


def _metal(root):
    board = Canvas.from_string(ET.tostring(root))
    return board.pages[0].find(Molecule)[0].atoms[0]


@pytest.mark.parametrize("kind", ["SP", "TB", "OH"])
@pytest.mark.parametrize(
    ("mirror", "invert"), [(False, False), (True, False), (False, True), (True, True)]
)
def test_mirror_inverts_only_nonplanar_handedness(kind, mirror, invert):
    atom = _metal(_shell(kind, mirror=mirror, invert=invert))
    expected = 2 if kind != "SP" and mirror != invert else 1
    assert atom.stereo_center.tag == f"@{kind}{expected}"


@pytest.mark.parametrize("kind", ["TB", "OH"])
def test_donor_arrows_have_direction_but_do_not_specify_a_face(kind):
    root = _shell(kind)
    bonds = root.findall(".//b")
    for edge in bonds:
        edge.set("Order", "dative")
        edge.set("B", edge.get("E"))
        edge.set("E", "1")
        edge.attrib.pop("Display", None)
    atom = _metal(root)
    assert atom.stereo_center is None
    assert {c.tag for c in atom.coordination_candidates} == {f"@{kind}1", f"@{kind}2"}
    # Restore a single known back-facing stroke. It selects one of the two mirrors.
    bonds[2].attrib.update(Order="1", Display="WedgedHashEnd")
    assert _metal(root).stereo_center.tag == f"@{kind}1"


@pytest.mark.parametrize(
    "damage",
    [
        "all-plain",
        "contradiction",
        "wavy",
        "ligand-wedge",
        "overlap",
        "missing-point",
        "multiple",
        "hidden",
        "nonmetal",
        "foreign-shape",
        "wrong-shape",
        "extra-h",
    ],
)
def test_do_not_complete_an_unsupported_or_contradictory_drawing(damage):
    root = _shell("TB")
    nodes, edges = root.findall(".//n"), root.findall(".//b")
    if damage == "all-plain":
        for edge in edges:
            edge.attrib.pop("Display", None)
    elif damage == "contradiction":
        edges[2].set("Display", "WedgeBegin")
    elif damage == "wavy":
        edges[2].set("Display", "Wavy")
    elif damage == "ligand-wedge":
        edges[2].set("Display", "WedgedHashEnd")
    elif damage == "overlap":
        nodes[1].set("p", nodes[0].get("p"))
    elif damage == "missing-point":
        nodes[1].attrib.pop("p")
    elif damage == "multiple":
        edges[0].set("Order", "2")
    elif damage == "hidden":
        edges[0].set("Visible", "no")
    elif damage == "nonmetal":
        nodes[0].set("Element", "15")
    elif damage == "foreign-shape":
        nodes[0].set("Geometry", "SquarePyramidal")
    elif damage == "wrong-shape":
        nodes[0].set("Geometry", "Octahedral")
    else:
        nodes[0].set("NumHydrogens", "1")
    atom = _metal(root)
    assert atom.stereo_center is None
    assert not atom.coordination_candidates


def test_current_ligands_not_an_import_time_assignment_determine_the_square():
    metal = _metal(_shell("SP"))
    mol = metal.molecule
    assert metal.stereo_center.tag == "@SP1"
    first, second = mol.atoms[1:3]
    first.position, second.position = second.position, first.position
    assert metal.stereo_center.tag == "@SP3"
    assert metal.coordination_sites == (first, second, mol.atoms[4], mol.atoms[3])
    mol.rotate(71)
    mol.scale(1.6)
    assert metal.stereo_center.tag == "@SP3"


def _observations(shape, template, degree, order):
    """Draw every choice of donor arrows, H and vacancies from one site assignment."""
    points = [p if j < degree else (0.0, 0.0) for p, j in zip(template, order, strict=True)]
    slots = [order.index(i) for i in range(degree)]
    angles = [round(degrees(atan2(points[j][1], points[j][0]))) for j in slots]
    rays = tuple((a - angles[0]) % 360 for a in angles)
    z = depths(shape, points)
    base = StereoCenter(shape, 1, degree)
    for face in (1,) if shape is StereoClass.SQUARE_PLANAR else (1, -1):
        # An opposite handedness can also be expressed by exchanging
        # the two axial ligands, leaving the equator alone.
        sites = order if face == 1 else (order[-1], *order[1:-1], order[0])
        for h in range(len(order) - degree + 1):
            expected = base.remap(sites).normalized(h)
            for strokes in product(*[(face * z[j], None) for j in slots]):
                yield (rays, strokes, h), expected


@pytest.mark.parametrize("degree", range(2, 7))
def test_inverse_finds_exactly_the_full_set_of_forward_solutions(degree):
    # Generate the forward relation independently of the inverse search.
    # Each distinct observation must recover every compatible assignment,
    # including assignments from other shapes, and no others.
    expected = defaultdict(set)
    for shape, template in TEMPLATES.items():
        if len(template) >= degree:
            for order in permutations(range(len(template))):
                for key, center in _observations(shape, template, degree, order):
                    expected[key].add(center)
    for (rays, strokes, h), centers in expected.items():
        # Add an arbitrary rotation and independent sub-degree rounding errors.
        observed = tuple((a + 119.42 + (7 * j % 11) * 0.03) % 360 for j, a in enumerate(rays))
        view = CoordinationView(tuple(TEMPLATES), observed, strokes, h)
        assert set(view.candidates()) == centers, view
