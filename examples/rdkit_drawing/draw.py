"""Draw molecules and a reaction with a ChemDraw style sheet or two example styles."""

from __future__ import annotations

import argparse
from pathlib import Path

from cdxml_om.canvas import Canvas, StyleSheet

TEMPLATE = Path(__file__).with_name("teal.cdxml")


def build(sheet: StyleSheet) -> Canvas:
    """The drawing recipe uses centimetres and contains no document resource IDs."""
    from rdkit import Chem
    from rdkit.Chem import rdChemReactions

    board = Canvas(stylesheet=sheet)
    page = board.add_page(width=18, height=9)
    with board.transaction():
        aspirin = Chem.MolFromSmiles("CC(=O)Oc1ccccc1C(=O)O")
        page.molecule_from_rdkit(aspirin, at=(3, 2.05))
        page.text("Aspirin", at=(3, 4), align="center")

        page.molecule_from_smiles("C[C@@H](C(=O)O)O", at=(9, 2.05))
        page.text("Lactic acid", at=(9, 4), align="center")

        caffeine = Chem.MolFromSmiles("Cn1c(=O)c2c(ncn2C)n(C)c1=O")
        page.molecule_from_molblock(Chem.MolToMolBlock(caffeine), at=(15, 2.05))
        page.text("Caffeine", at=(15, 4), align="center")

        page.line((1, 4.65), (17, 4.65))
        reaction = rdChemReactions.ReactionFromSmarts(
            "[CH3:1][C:2](=[O:3])[OH:4].[CH3:5][CH2:6][OH:7]>>"
            "[CH3:1][C:2](=[O:3])[O:7][CH2:6][CH3:5].[OH2:4]",
            useSmiles=True,
        )
        page.reaction_from_rdkit(reaction, at=(9, 6.5))
        page.text("Esterification", at=(9, 8.25), align="center", italic=True)
    return board


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=Path("build/rdkit-drawing"))
    parser.add_argument(
        "--stylesheet",
        type=Path,
        help="Read a .cds or .cdxml template and write custom.cdxml and custom.svg",
    )
    args = parser.parse_args()
    directory = args.output
    if args.stylesheet:
        if args.stylesheet.resolve() == (directory / "custom.cdxml").resolve():
            parser.error("choose an output directory that keeps the source template intact")
        styles = (("custom", StyleSheet.from_file(args.stylesheet)),)
    else:
        styles = (("teal", StyleSheet.from_file(TEMPLATE)), ("compact", StyleSheet()))
    directory.mkdir(exist_ok=True, parents=True)
    for name, sheet in styles:
        board = build(sheet)
        board.save(directory / f"{name}.cdxml")
        board.save(directory / f"{name}.svg")


if __name__ == "__main__":
    main()
