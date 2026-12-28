"""Compare default creation with an untouched file and a deliberately tidied copy."""

from __future__ import annotations

import argparse
from pathlib import Path

from cdxml_om.canvas import Canvas, Molecule, StyleSheet

SHEET = StyleSheet(
    bond_length=21,
    line_width=1,
    label_size=12,
    caption_size=15,
    foreground="#243854",
    label_color="#006E68",
)


def source_mol():
    """Supply a deliberately uneven drawing, with positions in the original atom order."""
    from rdkit import Chem

    mol = Chem.MolFromSmiles("CCOc1ccc(O)cc1")
    pose = Chem.Conformer(mol.GetNumAtoms())
    pose.Set3D(False)
    xy = [
        (0, 0.4),
        (1, 1.5),
        (1.9, 0.4),
        (3, 0.45),
        (3.7, 1.8),
        (5.5, 2.1),
        (6.1, 0.1),
        (7.6, 0.45),
        (5, -0.65),
        (3.4, -0.8),
    ]
    for index, (x, y) in enumerate(xy):
        pose.SetAtomPosition(index, (x, y, 0))
    mol.AddConformer(pose)
    return mol


def draw(*, preserve_input: bool = False) -> Canvas:
    canvas = Canvas(unit="pt", stylesheet=SHEET)
    page = canvas.add_page(width=432, height=396)
    options = {"clean_up": False} if preserve_input else {}
    with canvas.transaction():
        page.molecule_from_rdkit(source_mol(), at=(216, 66), bond_length=28, **options)
        step = page.reaction_from_smiles("CC(=O)O.CCO>[H+]>CC(=O)OCC.O", at=(216, 192), **options)
        chain = page.biopolymer_from_sequence(
            "GlyAlaSerLeuThrValAspLys",
            kind="Peptide3",
            at=(216, 330),
            residues_per_line=4,
            residues_per_block=2,
            **options,
        )
        if preserve_input:
            # Simulate an existing document with some hand-positioned objects.
            step.reactants[0].parent.translate(-8, 13)
            step.products[0].parent.translate(2, -14)
            step.arrow.end = (step.arrow.end[0] - 7, 9)
            step.pluses[-1].translate(4, 9)
            chain.atoms[2].translate(0, -11)
            chain.atoms[5].translate(0, 10)
    return canvas


def tidy_copy(source: Path) -> Canvas:
    """Loading is passive. Only the three explicit commands change the copy."""
    canvas = Canvas.from_file(source, unit="pt")
    assert canvas.to_cdxml() == source.read_text(encoding="utf-8")
    page = canvas.pages[0]
    structure, chain = (item for item in page.children if isinstance(item, Molecule))
    with canvas.transaction():
        canvas.clean_up_structure(structure, bond_length=28)
        canvas.clean_up_reaction(page.reactions[0])
        canvas.clean_up_biopolymer(chain, residues_per_line=4, residues_per_block=2)
    return canvas


def save(canvas: Canvas, directory: Path, name: str) -> None:
    assert canvas.to_document().validate().is_valid
    canvas.save(directory / f"{name}.cdxml")
    canvas.save(directory / f"{name}.svg", strict=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=Path("build/cleanup"))
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    save(draw(preserve_input=True), output, "original")
    save(draw(), output, "automatic")
    save(tidy_copy(output / "original.cdxml"), output, "manual")


if __name__ == "__main__":
    main()
