"""Recover the face of complete arrow-only TB and OH drawings without xyz."""

from __future__ import annotations

from itertools import combinations
from math import hypot, sqrt
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from tests.unit.rdkit.coordination_cases import (
    DATIVE_GRAPHS,
    DATIVE_SHEETS,
    PERSPECTIVE,
    TAGS,
    bare_drawing,
    reference_tag,
)

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import BondKind, BondStyle, Canvas, Molecule

# The fourth SMILES begins with @OH1, which becomes @OH23 in incident-bond order.
_FOUR = ((1, "@TB11"), (1, "@OH1"), (0, "@TB2"), (0, "@OH23"))


def _sheet(name):
    with ZipFile(PERSPECTIVE) as archive:
        data = archive.read(name)
    assert b'CreationProgram="ChemDraw 25.5.0.5789"' in data
    assert b"cdxml-om" not in data.lower() and b"<annotation" not in data
    assert (b"xyz=" in data) == name.startswith("Spatial-")
    return data


def _drawings(source):
    return Canvas.from_string(source).pages[0].find(Molecule)


def _order(mol, atom):
    result = []
    for edge in mol.incident(atom):
        assert edge.order is BondKind.DATIVE and edge.style is BondStyle.SOLID
        assert edge.end is atom and not edge.spec.stereo_order
        result.append(mol.atoms.index(edge.start))
    return result


def _check_readback(source, cases):
    # The second read has no saved text, charge, geometry, H counts, Z order or IDs.
    # All incident bonds are listed in reverse after a rotated, rounded similarity.
    stripped = bare_drawing(source, hydrogens=False)
    pairs = zip(_drawings(source), _drawings(stripped), cases, strict=True)
    for original, reordered, (idx, expected) in pairs:
        atom = original.atoms[idx]
        assert not atom.spec.stereo_center and not atom.spec.winding
        assert [c.tag for c in atom.coordination_candidates] == [expected]
        assert atom.stereo_center.tag == expected
        before = _order(original, atom)
        other = reordered.atoms[idx]
        after = _order(reordered, other)
        assert before[::-1] == after
        assert reference_tag(other.stereo_center, before, after, 0) == expected


@pytest.mark.parametrize("length", ("14.4", "18", "21", "26", "30"))
def test_four_formerly_depth_dependent_centers_keep_all_22_arrows(length):
    source = _sheet(f"Assay-Dative-auto-{length}.cdxml")
    _check_readback(source, _FOUR)
    svg = ET.fromstring(CDXMLDocument.from_string(source).to_svg(strict=True))
    arrows = {
        edge.get("data-cdxml-id")
        for edge in svg.findall(".//*[@data-cdxml-tag='b']")
        if edge.find("{*}line") is not None
        and any(path.get("d").count("L") == 3 for path in edge.findall("{*}path"))
    }
    assert len(arrows) == 22
    assert arrows == {
        e.get("id") for e in ET.fromstring(source).iter("b") if e.get("Order") == "dative"
    }


@pytest.mark.parametrize("name", DATIVE_SHEETS)
@pytest.mark.parametrize("prefix", ("", "Small-", "Spatial-"))
def test_view_recognition_is_independent_of_roll_ids_and_bond_order(name, prefix):
    kind, numbers = DATIVE_SHEETS[name]
    _check_readback(_sheet(prefix + name), [(1, f"@{kind}{n}") for n in numbers])


def _point(node):
    x, y = map(float, node.get("p").split())
    return complex(x, -y)


def _lift_from_lengths(fragment):
    """Independent inverse using only the ratio of two opposite bond lengths.

    For an axial pair the projected radii have ratio (8+z)/(8-z). Every other
    unit direction is perpendicular to that axis. Production code instead
    estimates the tilt from angles and validates against all the lengths.
    """
    points = [_point(n) for n in fragment.findall("n")]
    rays = {i: v - points[1] for i, v in enumerate(points) if i != 1}
    unit = {i: v / abs(v) for i, v in rays.items()}
    a, b = min(combinations(rays, 2), key=lambda pair: abs(unit[pair[0]] + unit[pair[1]]))
    assert abs(unit[a] + unit[b]) < 0.002
    r, s = abs(rays[a]), abs(rays[b])
    z = 8 * (r - s) / (r + s)
    assert 0.1 < abs(z) < 0.95
    height = z / sqrt(1 - z**2)
    result = {1: (0, 0, 0)}
    for j, u in unit.items():
        h = -(u / unit[a]).real / height
        if j in (a, b):
            h = height if j == a else -height
        result[j] = (u.real / hypot(1, h), u.imag / hypot(1, h), h / hypot(1, h))
    return result


@pytest.mark.parametrize("name", DATIVE_SHEETS)
@pytest.mark.parametrize("mirror", [False, True])
def test_positions_alone_agree_with_independent_rdkit_3d_assignment(name, mirror):
    chem = pytest.importorskip("rdkit.Chem")
    kind, numbers = DATIVE_SHEETS[name]
    sheet = ET.fromstring(_sheet(name))
    if mirror:
        for node in sheet.iter("n"):
            x, y = node.get("p").split()
            node.set("p", f"{590 - float(x)} {y}")
    models = _drawings(ET.tostring(sheet))
    for n, fragment, m in zip(numbers, sheet.iter("fragment"), models, strict=True):
        mol = chem.MolFromSmiles(DATIVE_GRAPHS[kind])
        metal = mol.GetAtomWithIdx(1)
        assert not metal.HasProp("_chiralPermutation")
        conf = chem.Conformer(mol.GetNumAtoms())
        conf.Set3D(True)
        for j, pos in _lift_from_lengths(fragment).items():
            conf.SetAtomPosition(j, pos)
        mol.AddConformer(conf)
        chem.AssignStereochemistryFrom3D(mol, replaceExistingTags=True)
        assert str(metal.GetChiralTag()) == TAGS[kind]
        value = metal.GetIntProp("_chiralPermutation")
        assert (value != n) == mirror
        assert m.atoms[1].stereo_center.tag == f"@{kind}{value}"


@pytest.mark.parametrize("kind", ["TB", "OH"])
@pytest.mark.parametrize("change", ["reverse", "equalize", "stretch", "z-conflict", "offset"])
def test_an_incomplete_or_contradictory_projection_does_not_choose_a_face(kind, change):
    prefix = "Spatial-" if change in ("z-conflict", "offset") else ""
    root = ET.fromstring(_sheet(f"{prefix}Assay-Dative-{kind}-1.cdxml"))
    fragment = root.find(".//fragment")
    nodes = fragment.findall("n")
    c = _point(nodes[1])
    if change == "reverse":
        edge = fragment.find("b")
        edge.attrib.update(B=edge.get("E"), E=edge.get("B"))
    elif change in ("equalize", "stretch"):
        for j, node in enumerate(nodes):
            if j == 1:
                continue
            vector = _point(node) - c
            point = c + vector * (26 / abs(vector) if change == "equalize" else 1.08)
            node.set("p", f"{point.real} {-point.imag}")
            if change == "stretch":
                break
    else:
        donor = max(nodes, key=lambda n: abs(float(n.get("xyz", "0 0 0").split()[-1])))
        x, y, z = map(float, donor.get("xyz").split())
        if change == "offset":
            donor.set("xyz", f"{x + 2} {y} {z}")
        else:
            donor.set("xyz", f"{x} {y} {-z}")
    metal = _drawings(ET.tostring(root))[0].atoms[1]
    assert metal.stereo_center is None
    assert len(metal.coordination_candidates) != 1
