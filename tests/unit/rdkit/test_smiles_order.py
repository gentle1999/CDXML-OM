"""Check vacant sites and ring closures against unambiguous, fully occupied spheres."""

from __future__ import annotations

from itertools import permutations

import pytest
from tests.paths import FIXTURES

from cdxml_om.canvas import Canvas, Molecule
from cdxml_om.canvas.importers.formats import molecule_from_smiles

chem = pytest.importorskip("rdkit.Chem")

# Atom indices in the order written, including the neighbour represented by
# each ring number at its first occurrence. Negative indices stand for
# bracket H followed by vacancies. Only indices of the same kind may swap.
CASES = {
    "SP": (
        ("F[Pt@SP{}](Cl)Br", (0, -1, 2, 3)),
        ("F[Pt@SP{}H](Cl)Br", (0, -1, 2, 3)),
        ("[Pt@SP{}](F)Cl", (-1, -2, 1, 2)),
        ("F[Pt@SP{}H2]Cl", (0, -1, -2, 2)),
        ("F[Pt@SP{}H]Cl", (0, -1, -2, 2)),
        ("F[Pt@SP{}]1(Cl)NCCS1", (0, 6, 2, 3)),
        ("F[Pt@SP{}]%10(Cl)NCCS%10", (0, 6, 2, 3)),
        ("N1CCN->[Pt@SP{}]<-1(Cl)Br", (3, 0, 5, 6)),
    ),
    "TB": (
        ("F[Fe@TB{}](Cl)(Br)O", (0, -1, 2, 3, 4)),
        ("F[Fe@TB{}H](Cl)(Br)O", (0, -1, 2, 3, 4)),
        ("[Fe@TB{}](F)(Cl)Br", (-1, -2, 1, 2, 3)),
        ("F[Fe@TB{}H2](Cl)O", (0, -1, -2, 2, 3)),
        ("F[Fe@TB{}H]1NCCS1", (0, -1, -2, 5, 2)),
        ("F[Fe@TB{}]1(Cl)(Br)NCCS1", (0, 7, 2, 3, 4)),
        ("[Fe@TB{}]1(Cl)(Br)NCCS1", (-1, 6, 1, 2, 3)),
        ("F[Fe@TB{}]12(NCCS1)OCCN2", (0, 5, 9, 2, 6)),
    ),
    "OH": (
        ("O[Co@OH{}](Cl)(C)(N)F", (0, -1, 2, 3, 4, 5)),
        ("O[Co@OH{}H](Cl)(C)(N)F", (0, -1, 2, 3, 4, 5)),
        ("[Co@OH{}](Cl)(C)(N)F", (-1, -2, 1, 2, 3, 4)),
        ("F[Co@OH{}H2](Cl)(N)O", (0, -1, -2, 2, 3, 4)),
        ("F[Co@OH{}H]1(Cl)NCCS1", (0, -1, -2, 6, 2, 3)),
        ("[Co@OH{}H2]1(Cl)NCCS1", (-1, -2, -3, 5, 1, 2)),
        ("F[Co@OH{}]1(Cl)(I)NCCS1", (0, -1, 7, 2, 3, 4)),
        ("[Co@OH{}]1(F)(Br)(I)NCCS1", (-1, 7, 1, 2, 3, 4)),
        ("F[Co@OH{}]12(NCCS1)(OCCN2)Br", (0, 5, 9, 2, 6, 10)),
    ),
}


def _sphere(kind, number, order):
    """Replace each occurrence with a distinct ligand and compare full structures."""
    symbol = {"SP": "Pt", "TB": "Fe", "OH": "Co"}[kind]
    first, *rest, last = [f"[{20 + i}F]" for i in order]
    middle = "".join(f"({s})" for s in rest)
    mol = chem.MolFromSmiles(f"{first}[{symbol}@{kind}{number}]{middle}{last}")
    return chem.MolToSmiles(mol)


def _fill_hydrogens(real, hydrogens):
    hs = iter(hydrogens)
    bonds = tuple(j if j is not None else next(hs) for j in real)
    return (*bonds, *hs)


@pytest.mark.parametrize(
    ("kind", "number", "pattern", "lexical", "expanded"),
    [
        (kind, number, pattern, lexical, expanded)
        for kind, size in (("SP", 3), ("TB", 20), ("OH", 30))
        for number in range(1, size + 1)
        for pattern, lexical in CASES[kind]
        for expanded in ((False, True) if "{}H" in pattern else (False,))
    ],
)
def test_smiles_and_cdxml_have_the_same_coordination_sphere(
    kind, number, pattern, lexical, expanded
):
    board = Canvas()
    page = board.add_page(width=16, height=10)
    source = molecule_from_smiles(pattern.format(number))
    count = source.GetNumAtoms()
    for atom in source.GetAtoms():
        # Identify each physical ligand even when canonical writing changes
        # traversal or moves a ring digit to a different bond.
        atom.SetAtomMapNum(count - atom.GetIdx())
    page.molecule_from_rdkit(source, at=(8, 5), explicit_metal_hydrogens=expanded)
    (handle,) = Canvas.from_string(board.to_cdxml()).pages[0].find(Molecule)
    virtual = [i for i in lexical if i < 0]
    (metal,) = [a for a in handle.atoms if a.stereo_center]
    n_hydrogens = source.GetAtomWithIdx(handle.atoms.index(metal)).GetNumExplicitHs()
    counted = 0 if expanded else n_hydrogens
    assert len(metal.coordination_hydrogen_sites) == counted
    assert all(metal.coordination_sites[i] is None for i in metal.coordination_hydrogen_sites)
    reference = _sphere(kind, number, lexical)
    for mol in (
        handle.to_rdkit(),
        molecule_from_smiles(handle.to_smiles()),
        molecule_from_smiles(handle.to_smiles(canonical=False)),
    ):
        (center,) = [a for a in mol.GetAtoms() if a.HasProp("_chiralPermutation")]
        observed = center.GetIntProp("_chiralPermutation")
        assert center.GetNumExplicitHs() == counted
        # Only the new hydrogen vertices are unmapped. They can move in
        # canonical SMILES and exchange with each other, never a vacancy.
        ligands = [b.GetOtherAtom(center) for b in center.GetBonds()]
        real = tuple(count - a.GetAtomMapNum() if a.GetAtomMapNum() else None for a in ligands)
        assert sum(a.GetAtomicNum() == 1 for a in ligands) == n_hydrogens - counted

        assert reference in {
            _sphere(kind, observed, (*_fill_hydrogens(real, hydrogens), *empty))
            for hydrogens in permutations(virtual[:n_hydrogens])
            for empty in permutations(virtual[n_hydrogens:])
        }


def test_real_chemdraw_resave_retains_chelate_order_donors_and_hydrogens():
    board = Canvas.from_file(FIXTURES / "rdkit" / "Coord-check-33.cdxml")
    molecules = board.pages[0].find(Molecule)
    assert len(molecules) == 12
    assert [[a.stereo_center.tag for a in m.atoms if a.stereo_center] for m in molecules] == [
        ["@TB2"],
        ["@OH23"],
        ["@SP3"],
        ["@SP2"],
        ["@SP1"],
        ["@SP2"],
        ["@SP1"],
        ["@SP2", "@SP3"],
        ["@SP1"],
        ["@SP1"],
        ["@SP1"],
        ["@SP1"],
    ]
    cobalt = molecules[1].to_rdkit().GetAtomWithIdx(0)
    assert [b.GetBeginAtomIdx() for b in cobalt.GetBonds()] == [1, 5, 9, 10, 4, 8]
    assert all(b.GetEndAtomIdx() == 0 for b in cobalt.GetBonds())
    assert molecules[10].to_rdkit().GetAtomWithIdx(2).GetAtomicNum() == 1
    assert molecules[11].atoms[0].coordination_sites[-1] is None


def test_saved_platinum_hydride_distinguishes_hydrogen_from_an_open_site():
    board = Canvas.from_file(FIXTURES / "rdkit" / "Assay-Stage-Sites01.cdxml")
    drawings = board.pages[0].find(Molecule)[:3]
    metals = [m.atoms[1] for m in drawings]
    assert [pt.coordination_hydrogen_sites for pt in metals] == [(3,), (2,), (1,)]
    # The first two drawings have the same F and Cl positions. A vacancy
    # trans to F and a hydride trans to F describe different structures.
    assert [tuple(a.symbol if a else None for a in pt.coordination_sites) for pt in metals] == [
        ("F", "Cl", None, None),
        ("F", "Cl", None, None),
        ("F", None, "Cl", None),
    ]
    for number, drawing in enumerate(drawings, 1):
        assert f"@SP{number}H" in drawing.to_smiles(canonical=False)
        expanded = chem.AddHs(drawing.to_rdkit(), onlyOnAtoms=[1])
        # AddHs leaves the new atom at (0, 0) on the old 2D conformer.
        # Generate coordinates for the new graph, including the hydride.
        expanded.RemoveAllConformers()
        explicit = Canvas().add_page(width=8, height=6).molecule_from_rdkit(expanded, at=(4, 3))
        platinum = explicit.atoms[1]
        assert platinum.coordination_hydrogen_sites == ()
        (i,) = drawing.atoms[1].coordination_hydrogen_sites
        assert platinum.coordination_sites[i].symbol == "H"


def test_rebuild_keeps_metal_permutations_when_chemdraw_writes_a_tetrahedral_order():
    # ChemDraw 25.5 adds a four-entry BondOrdering to five of the nine TB
    # centres on this page. Those entries describe its projection of the
    # molecule. The TB permutation still refers to five sites.
    board = Canvas.from_file(FIXTURES / "rdkit" / "Assay-Stage-Sites01.cdxml")

    def inspect(canvas):
        rows = []
        for mol in canvas.pages[0].find(Molecule):
            metal = mol.atoms[1]
            rows.append((metal.stereo_center, metal.coordination_hydrogen_sites, mol.to_smiles()))
        return rows

    reference = inspect(board)
    assert sum(center.tag.startswith("@TB") for center, _, _ in reference) == 9
    for _ in range(2):
        board = Canvas.from_string(board.rebuild().to_cdxml())
        assert inspect(board) == reference
