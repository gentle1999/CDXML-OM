"""Repeat the S31 comparison with the repository's existing offline Chromium metrics."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path

from tools.svg_compare import artwork_bytes
from tools.svg_compare.report import Focus, Negative, Pair, attributed_svg, write_report
from tools.svg_coverage.browser import algorithms, chromium, compare_svg
from tools.svg_coverage.evidence import Pixels
from tools.svg_coverage.regions import regions_for
from tools.svg_coverage.samples import FENG, FENG_CREDIT, Sample

from cdxml_om.canvas import EnergyProfile

from .draw import PREVIEW, build

PNG = FENG / "FigS31.png"
REFERENCE = Sample("FigS31", FENG / "FigS31.cdxml", PNG)
REGIONS = regions_for(REFERENCE.name)


def sources(svg: str) -> dict[str, object]:
    return {
        "png_sha256": sha256(PNG.read_bytes()).hexdigest(),
        "svg_sha256": sha256(artwork_bytes(svg)).hexdigest(),
        "algorithms": algorithms(),
        "boxes": {key: list(region.box) for key, region in REGIONS.items()},
        "pixels": list(PREVIEW),
    }


class _CanvasPair(Pair):
    """Use the drawn page itself as the frame with no extra content padding."""

    def svg(self, raster_size: tuple[int, int] | None = None) -> tuple[str, tuple[str, ...]]:
        svg = build().to_svg(raster_size=raster_size)
        return attributed_svg(svg, self.credit), ()


def _report(destination: Path, displaced: str) -> None:
    names = {
        "energy-crossing": "能量路径的交叉处",
        "energy-dashed-crossing": "虚线键与双键",
        "energy-conjugation": "共轭环内线",
        "energy-labels": "自由能标注",
        "energy-dashed-frame": "图例下边",
        "energy-dashed-frame-side": "图例左边",
        "energy-dashed-frame-right": "图例右边",
        "energy-dashed-frame-top": "图例上边",
    }
    pair = _CanvasPair(
        source=Path(__file__).with_name("draw.py"),
        reference=PNG,
        credit="Figure S31. " + FENG_CREDIT + " Reconstructed on a new canvas.",
        name="S31",
        label="从空白画布重绘自由能图",
        regions=tuple(Focus(names[k], region.box) for k, region in REGIONS.items()),
        controls=(
            Negative(
                "能量路径向右平移 0.15 cm", displaced, (list(REGIONS).index("energy-crossing"),)
            ),
        ),
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    write_report([pair], destination)


def measure(report: Path | None = None) -> dict[str, object]:
    canvas = build()
    drawing = canvas.layout()
    svg = drawing.to_svg(raster_size=PREVIEW)
    if PREVIEW != REFERENCE.raster_size:
        raise ValueError("unexpected ChemDraw PNG dimensions")

    # A visible negative control checks that the comparison detects misplaced levels.
    profile = next(x for x in canvas.pages[0].children if isinstance(x, EnergyProfile))
    profile.translate(0.15, 0)
    displaced = canvas.layout().to_svg(raster_size=PREVIEW)
    if report is not None:
        _report(report, displaced)
    boxes = [v.box for v in REGIONS.values()]
    with chromium() as (version, compare):
        actual = compare_svg(REFERENCE, compare, svg, boxes, full=True)
        control = compare_svg(REFERENCE, compare, displaced, boxes, full=True)

    full_size = PREVIEW[0] * PREVIEW[1]
    whole = Pixels.parse(actual["result"], "S31", full_size)
    negative = Pixels.parse(control["result"], "displaced profile", full_size)
    print(f"Chromium {version}   {PREVIEW[0]} × {PREVIEW[1]}")
    print(f"Exact F1 {whole.exact:.6%}   2 px F1 {whole.near:.6%}")
    print(f"Missed {whole.missed}   extra {whole.extra}   displaced 2 px F1 {negative.near:.6%}")
    regions = dict(zip(REGIONS, actual["regions"], strict=True))
    errors: list[str] = []
    if whole.missed or whole.extra:
        errors.append("whole figure")
    for name, counts in regions.items():
        left, top, right, bottom = REGIONS[name].box
        region = Pixels.parse(counts, name, (right - left) * (bottom - top), local=True)
        if region.missed or region.extra:
            errors.append(name)
        print(f"{name}   {region.near:.6%}")
    if negative.near >= 0.97:
        errors.append("undetected displacement")
    if errors:
        raise ValueError(f"S31 comparison failed for {', '.join(errors)}")
    return {
        "source": sources(svg),
        "chromium": version,
        "whole": actual["result"],
        "regions": regions,
        "displaced": control["result"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("build/feng-s31/measurements.json"))
    parser.add_argument("--report", type=Path, help="also write an offline comparison page")
    args = parser.parse_args()
    output = args.output
    result = measure(args.report)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
