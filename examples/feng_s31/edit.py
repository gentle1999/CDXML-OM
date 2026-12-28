"""Edit the same intermediate on the original S31 or on the blank-page redraw.

Adapted from Bin Feng et al., Angew. Chem. Int. Ed. 65 (2026), e4646822,
https://doi.org/10.1002/anie.4646822 (CC BY 4.0). The horizontal adjustment
changes only the drawing. See README.md for the original authors and license.
"""

from __future__ import annotations

import argparse
from math import dist
from pathlib import Path

from cdxml_om.canvas import Canvas, EnergyProfile, Level, Text

REFERENCE = Path(__file__).resolve().parents[2] / "tests/fixtures/literature/feng-2026/FigS31.cdxml"


def edit(canvas: Canvas) -> Level:
    """Move the blue intermediate and its two existing captions 2.54 mm right."""
    canvas.unit = "mm"
    (blue,) = (
        route
        for profile in canvas.find(EnergyProfile)
        for route in profile.paths
        if route.color == (0, 0, 255)
    )
    intermediate = blue.levels[2]

    # The original contains two copies of "2-Kα". Only the one beside the
    # level belongs to the profile. Keep the name under the molecule in place.
    for value in ("3.2", "2-Kα"):
        (caption,) = (
            t
            for t in canvas.find(Text)
            if t.value == value and dist(t.page_position, intermediate.page_position) < 8
        )
        intermediate.attach(caption)
    intermediate.translate(2.54, 0)
    return intermediate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=Path("build/feng-s31"))
    parser.add_argument("--source", type=Path, default=REFERENCE)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    canvas = Canvas.from_file(args.source)
    with canvas.transaction() as tx:
        edit(canvas)
        drawing = tx.flush()
    # Saving writes immediately. Only write the preview once the transaction commits.
    drawing.save(args.output / "FigS31.edited.cdxml")
    drawing.save(args.output / "FigS31.edited.svg", frame="auto", padding=2)


if __name__ == "__main__":
    main()
