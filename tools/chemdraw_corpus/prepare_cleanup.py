"""Stage the same starting drawings and today's cleaned copies for native recording.

Run with the project's optional RDKit dependencies. Both the source archive and
the destination remain independent of any open ChemDraw session.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from zipfile import ZipFile

from lxml import etree

from cdxml_om.canvas import Canvas, Molecule

REFERENCE = Path(__file__).resolve().parents[2] / "tests/fixtures/rdkit/native-cleanup.zip"
STAGES = ("paired", "repeat", "reproject", "reclean", "bare")


def _remove_stereo_hints(canvas: Canvas) -> Canvas:
    """Demand native 2D evidence only for the coordination controls."""
    tree = etree.fromstring(canvas.to_cdxml().encode())
    etree.strip_elements(tree, "annotation")
    if tree.find(".//*[@xyz]") is not None:
        raise ValueError("the native command retained depth in a 2D control")
    return Canvas.from_string(etree.tostring(tree), unit="pt")


def prepare(destination: Path, stage: str = "paired") -> None:
    """Create fresh files for record_cleanup.ps1 from the archived input or actual saves."""
    if stage not in STAGES:
        raise ValueError(f"Unknown recording stage {stage}")
    destination.mkdir(parents=True, exist_ok=False)
    originals = destination / "input"
    results = destination / "project"
    originals.mkdir()
    if stage == "paired":
        results.mkdir()
    with ZipFile(REFERENCE) as archive:
        for entry in sorted(archive.namelist()):
            if not entry.startswith("input/") or not entry.endswith(".cdxml"):
                continue
            name = Path(entry).name
            key = Path(name).stem
            if stage == "repeat":
                (originals / name).write_bytes(archive.read(f"chemdraw/{key}-project-again.cdxml"))
                continue
            if stage in ("reproject", "reclean", "bare"):
                if not name.startswith("S"):
                    continue
                source = archive.read(
                    f"repeat/{key}-native-again.cdxml"
                    if stage == "reclean"
                    else f"chemdraw/{key}-native.cdxml"
                )
            else:
                source = archive.read(entry)
                (originals / name).write_bytes(source)
            canvas = Canvas.from_string(source, unit="pt")
            if stage == "bare":
                if not _has_coordination(canvas):
                    continue
                for suffix, raw in (
                    ("", source),
                    ("-again", archive.read(f"repeat/{key}-native-again.cdxml")),
                ):
                    stripped = _remove_stereo_hints(Canvas.from_string(raw, unit="pt"))
                    (structure,) = stripped.find(Molecule)
                    stripped.clean_up_structure(structure)
                    stripped.save(originals / f"{key}{suffix}.cdxml")
                continue
            match name[0]:
                case "S":
                    (molecule,) = canvas.find(Molecule)
                    canvas.clean_up_structure(molecule)
                case "R":
                    (step,) = canvas.pages[0].reactions
                    canvas.clean_up_reaction(step)
                case "B":
                    (chain,) = canvas.find(Molecule)
                    canvas.clean_up_biopolymer(chain)
                case _:
                    raise ValueError(f"Unknown cleanup case {name}")
            if not canvas.to_document().validate().is_valid:
                raise ValueError(f"Invalid drawing after cleanup of {name}")
            if stage in ("reproject", "reclean"):
                if _has_coordination(canvas):
                    canvas = _remove_stereo_hints(canvas)
                canvas.save(originals / name)
            else:
                canvas.save(results / name)


def _has_coordination(canvas: Canvas) -> bool:
    (molecule,) = canvas.find(Molecule)
    return any(atom.stereo_center for atom in molecule.atoms)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="a new directory")
    parser.add_argument("--stage", choices=STAGES, default="paired")
    args = parser.parse_args()
    prepare(args.destination, args.stage)
