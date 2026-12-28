"""Render guide artwork to docs/assets or to a separate review directory."""

import argparse
from pathlib import Path

from . import diagrams, drawings

ASSETS = drawings.ROOT / "docs" / "assets"
CREDIT = (
    "Adapted from supporting Figure S31 by Bin Feng, Guorong Li, Yafei Gao, "
    "Nobuyuki Yamamoto, Maren Pink, Qian Peng and Jeremy M. Smith. "
    "© 2026 The Authors. https://doi.org/10.1002/anie.4646822 · CC BY 4.0 "
    "https://creativecommons.org/licenses/by/4.0/ · Redrawn with CDXML-OM."
)


def write(output: Path, name: str, svg: str) -> None:
    """Keep the printed page legible when the surrounding Markdown uses a dark theme."""
    if name == "FigS31":
        svg = svg.replace(">", f"><desc>{CREDIT}</desc>", 1)
    path = output / f"{name}.svg"
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(svg.replace("<svg ", '<svg style="background:white" ', 1) + "\n", "utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ASSETS)
    args = parser.parse_args()
    for name, svg in (drawings.from_examples() | drawings.render_samples()).items():
        write(args.output, name, svg)
    for name, svg in diagrams.illustrations():
        write(args.output, name, svg)


if __name__ == "__main__":
    main()
