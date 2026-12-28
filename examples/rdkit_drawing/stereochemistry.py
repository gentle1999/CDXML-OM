"""Draw a stereo comparison sheet and inspect it again after saving in ChemDraw."""

from __future__ import annotations

import argparse
from pathlib import Path

from cdxml_om.canvas import Canvas, Molecule, StyleSheet

# The metal complexes are deliberately simple test graphs. Identical ligand
# sequences on each pair make changes in the local permutation easy to see.
# Each row contains its title, the SMILES template and two (token, caption) pairs.
# The restricted single bond is set on the molecule because plain SMILES
# cannot express its direction.
PAIRS = (
    (
        "Pt  /  square planar",
        "N->[Pt{}+2](<-N)(<-[Cl-])<-[Cl-]",
        ("@SP1", "cis   @SP1"),
        ("@SP2", "trans   @SP2"),
    ),
    ("Fe  /  trigonal bipyramidal", "F[Fe{}](Cl)(Br)(I)N", ("@TB1", "@TB1"), ("@TB2", "@TB2")),
    ("Co  /  octahedral", "F[Co{}](Cl)(Br)(I)(N)O", ("@OH1", "@OH1"), ("@OH2", "@OH2")),
    (
        "Co  /  donor arrows",
        "N->[Co{}+3](<-O)(<-[Cl-])(<-[Br-])(<-[I-])<-[F-]",
        ("@OH1", "@OH1"),
        ("@OH2", "@OH2"),
    ),
    ("Allene", "FC(Cl)=[C{}]=C(Br)I", ("@AL1", "@AL1"), ("@AL2", "@AL2")),
    ("Restricted biaryl", "Cc1cccc(Cl)c1-c1c(C)cccc1Cl", (None, "CW"), (None, "CCW")),
    ("Tetrahedral carbon", "C[C{}H](O)F", ("@", "R"), ("@@", "S")),
    ("Alkene", "C/C=C{}Cl", ("/", "E"), ("\\", "Z")),
)


def build() -> Canvas:
    """Make four rows, with two stereoisomer pairs per row."""
    from rdkit import Chem

    ink = "#18354A"
    teal = "#006D70"
    doc = Canvas(
        unit="pt",
        stylesheet=StyleSheet(
            bond_length=21,
            label_size=10,
            caption_size=10,
            bold_width=2.8,
            line_width=0.85,
        ),
    )
    page = doc.add_page(width=576, height=724)
    with doc.transaction():
        page.text("Stereochemistry", at=(18, 29), color=ink, size=19, bold=True)
        page.text("RDKit   /   CDXML-OM", at=(558, 28), color=teal, align="right")
        for i, (name, pattern, first, second) in enumerate(PAIRS):
            left = 18 + (i % 2) * 278
            y = 51 + (i // 2) * 168
            page.line((left, y), (left + 262, y), color="#91B8B7")
            page.text(name, at=(left, y + 19), color=ink, bold=True, size=11)
            for side, (token, label) in enumerate((first, second)):
                x = left + 62 + side * 138
                if token is None:
                    mol = Chem.MolFromSmiles(pattern)
                    axis = next(
                        bond
                        for bond in mol.GetBonds()
                        if not bond.IsInRing()
                        and bond.GetBeginAtom().GetIsAromatic()
                        and bond.GetEndAtom().GetIsAromatic()
                    )
                    axis.SetStereo(
                        (Chem.BondStereo.STEREOATROPCW, Chem.BondStereo.STEREOATROPCCW)[side]
                    )
                    page.molecule_from_rdkit(mol, at=(x, y + 83), bond_length=17)
                else:
                    length = 32 if "->" in pattern else 23
                    page.molecule_from_smiles(
                        pattern.format(token), at=(x, y + 83), bond_length=length
                    )
                page.text(label, at=(x, y + 146), color=teal, align="center", bold=True)
    return doc


def inspect(path: Path) -> None:
    """Read the current structure, including tags omitted by RDKit's SMILES writer."""
    from rdkit import Chem

    board = Canvas.from_file(path)
    for molecule in board.pages[0].find(Molecule):
        mol = molecule.to_rdkit()
        centers = [a.stereo_center.tag for a in molecule.atoms if a.stereo_center]
        axes = [str(b.GetStereo()) for b in mol.GetBonds() if "ATROP" in str(b.GetStereo())]
        # Plain SMILES cannot carry an atropisomeric axis. Show its direction separately.
        text = (
            Chem.MolToSmiles(mol, canonical=False) if axes else molecule.to_smiles(canonical=False)
        )
        print(text, *centers, *axes)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path, default=Path("build/rdkit-stereo"))
    parser.add_argument("--read", type=Path, help="Inspect an existing or re-saved CDXML file")
    args = parser.parse_args()
    if args.read:
        inspect(args.read)
        return
    args.output.mkdir(exist_ok=True, parents=True)
    board = build()
    board.save(args.output / "stereochemistry.cdxml")
    board.save(args.output / "stereochemistry.svg")
    inspect(args.output / "stereochemistry.cdxml")


if __name__ == "__main__":
    main()
