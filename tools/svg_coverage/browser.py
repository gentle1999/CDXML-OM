"""Optional offline Chromium capture. The usual checks do not import Playwright."""

from __future__ import annotations

import base64
from collections.abc import Callable, Generator
from contextlib import contextmanager
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from typing import Any

from tools.chemdraw_corpus import REPOSITORY_ROOT
from tools.svg_compare import artwork_bytes

from .drawings import Drawing, render
from .regions import regions_for, variants
from .samples import Sample, references, samples

METRICS = REPOSITORY_ROOT / "tools/svg_compare/metrics.js"
MEASURE = Path(__file__).with_name("measure.js")


def algorithms() -> dict[str, str]:
    return {f.name: sha256(f.read_bytes()).hexdigest() for f in (METRICS, MEASURE)}


Measure = Callable[[dict[str, Any]], Any]


def compare_svg(
    sample: Sample,
    measure: Measure,
    svg: str,
    boxes: list[tuple[int, int, int, int]],
    *,
    full: bool,
) -> Any:
    if sample.reference is None:
        raise ValueError(f"{sample.name}: missing PNG")
    return measure(
        {
            "png": base64.b64encode(sample.reference.read_bytes()).decode("ascii"),
            "svg": base64.b64encode(svg.encode()).decode("ascii"),
            "boxes": boxes,
            "full": full,
            "onWhite": sample.on_white,
        },
    )


def _record(drawing: Drawing, measure: Measure) -> dict[str, object]:
    sample = drawing.sample
    if drawing.result.issues:
        raise ValueError(f"{sample.name}: clean render required")
    crops = regions_for(sample.name)
    actual = compare_svg(
        sample, measure, drawing.result.svg, [reg.box for reg in crops.values()], full=True
    )
    regions: dict[str, dict[str, object]] = {}
    for (key, region), pixels in zip(crops.items(), actual["regions"], strict=True):
        regions[key] = {"box": list(region.box), "pixels": pixels}
    for _, keys, variant in variants(drawing, crops):
        digest = sha256(artwork_bytes(variant)).hexdigest()
        result = compare_svg(sample, measure, variant, [crops[key].box for key in keys], full=False)
        for key, counts in zip(keys, result["regions"], strict=True):
            regions[key].update(control_svg=digest, control=counts)
    entry: dict[str, object] = {**drawing.hashes(), "pixels": actual["result"], "regions": regions}
    if sample.on_white:
        entry["on_white"] = True
    return entry


@contextmanager
def chromium(*, script: Path = MEASURE) -> Generator[tuple[str, Measure], None, None]:
    """Use a fresh offline page for each comparison."""
    try:
        api = import_module("playwright.sync_api")
    except ModuleNotFoundError as exc:
        raise ValueError(
            "measure needs Playwright and Chromium (see docs/svg-coverage.md)"
        ) from exc
    source = script.read_text(encoding="utf-8")
    with api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except api.Error as exc:
            raise ValueError(
                "cannot launch Chromium (see docs/svg-coverage.md): " + str(exc)
            ) from exc
        metrics = METRICS.read_text(encoding="utf-8")

        def measure(request: dict[str, Any]) -> Any:
            # A large drawing and all of its controls can exhaust Chromium's
            # image decoder on one page. Release each pair before the next.
            page = browser.new_page(offline=True)
            try:
                page.add_script_tag(content=metrics)
                return page.evaluate(source, request)
            finally:
                page.close()

        try:
            yield browser.version, measure
        except api.Error as exc:
            raise ValueError(f"Chromium measurement failed: {exc}") from exc
        finally:
            browser.close()


def capture() -> dict[str, object]:
    with chromium() as (version, measure):
        entries = {
            name: _record(render(sample), measure)
            for name, sample in sorted(references(samples()).items())
        }
        return {
            "schema_version": 1,
            "chromium": version,
            "algorithms": algorithms(),
            "pages": entries,
        }
