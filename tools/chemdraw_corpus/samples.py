"""Rebuild the pinned ChemDraw 26 sample set from Canvas logical objects."""

from __future__ import annotations

import json
import os
from collections import Counter
from dataclasses import asdict, dataclass
from functools import partial
from hashlib import sha256
from pathlib import Path
from typing import TypedDict

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas, Drawing
from cdxml_om.canvas.drawing import descendants
from tools.svg_compare import svg_without_cdxml_ids

from . import native
from .artwork import SOURCE_COLOR_SPACE, Snapshot, rasterize, render, snapshot
from .components import Components
from .creation import create_canvas
from .gallery import write_galleries
from .pixels import GRID, THRESHOLD
from .records import REPOSITORY_ROOT, CorpusError

MANIFEST = REPOSITORY_ROOT / "tests/roundtrip/chemdraw_samples.json"
MAC_SAMPLES = Path("/Applications/ChemDraw.app/Contents/Resources/SpecialPurpose/Samples")


class Sample(TypedDict):
    elements: dict[str, int]
    sha256: str


def inventory() -> dict[str, Sample]:
    samples: dict[str, Sample] = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return samples


def installed() -> Path:
    return Path(os.environ.get("CHEMDRAW_SAMPLES", MAC_SAMPLES)).expanduser()


def check_directory(directory: Path, expected: dict[str, Sample]) -> None:
    if not directory.is_dir():
        raise CorpusError(
            f"missing Samples directory {directory}. Set CHEMDRAW_SAMPLES or --samples-dir"
        )
    files = {p.name for p in directory.glob("*.cdxml")}
    if files != expected.keys():
        raise CorpusError(
            f"ChemDraw sample set changed: missing {sorted(expected.keys() - files)}, "
            f"unexpected {sorted(files - expected.keys())}"
        )


@dataclass(frozen=True)
class Result:
    sha256: str
    elements: dict[str, int]
    handles: dict[str, int]
    references: int
    original_errors: dict[str, int]
    created_sha256: str
    rebuilt_sha256: str
    artwork: Snapshot
    png_sha256: str | None


def rebuild_sample(
    path: Path, expected: Sample, output: Path | None = None, *, raster_width: int | None = None
) -> Result:
    if output is not None and output.resolve().is_relative_to(path.parent.resolve()):
        raise CorpusError("output directory must be outside the ChemDraw samples")
    source = path.read_bytes()
    digest = sha256(source).hexdigest()
    if digest != expected["sha256"]:
        raise CorpusError(f"{path.name}: sample SHA-256 changed")
    original = Components.read(source)
    if original.counts != expected["elements"]:
        raise CorpusError(f"{path.name}: unexpected component inventory {original.counts}")

    document = CDXMLDocument.from_string(source)
    errors = Counter(issue.code for issue in document.validate().errors)
    if errors.keys() - {"duplicate-id", "ambiguous-reference"}:
        raise CorpusError(f"{path.name}: unexpected input errors {errors}")
    reference = render(document)
    artwork = snapshot(reference)
    png = rasterize(reference.page.svg, raster_width) if raster_width is not None else None
    normalized = svg_without_cdxml_ids(reference.page.svg)

    def verify(label: str, drawing: Drawing) -> tuple[bytes, bytes, bytes]:
        data = drawing.to_cdxml().encode("utf-8")
        original.compare(Components.read(data))
        reopened = CDXMLDocument.from_string(data)
        if issues := reopened.validate().errors:
            raise CorpusError(f"{label}: validation failed: {issues[0].message}")
        result = render(reopened)
        artwork.compare(snapshot(result), label)
        # A CDXML reparse must not be required for pending layout or resources
        # to reach the SVG. Strict mode is used unless the baseline lists issues.
        svg = drawing.to_svg(strict=not artwork.diagnostics, source_color_space=SOURCE_COLOR_SPACE)
        if svg_without_cdxml_ids(svg) != normalized:
            raise CorpusError(f"{label}: SVG differs before saving")
        if raster_width is not None and png != rasterize(result.page.svg, raster_width):
            raise CorpusError(f"{label}: rasterized SVG changed")
        return data, result.page.svg.encode("utf-8"), result.content.svg.encode("utf-8")

    # First exercise public creation without opening the source as a Canvas.
    created, created_svg, _ = verify("Canvas.part", create_canvas(document).layout())
    canvas = Canvas.from_string(source, unit="pt")
    handles = Counter(
        type(item).__name__ for page in canvas.pages for item in (page, *descendants(page))
    )
    # layout() on this canvas would reuse the input tree. rebuild() allocates
    # another document from the editable handles, including their decorations.
    data, svg, content_svg = verify("Canvas.rebuild", canvas.rebuild())
    if output is not None:
        _write(output, path.name, data)
        _write(output, path.stem + ".svg", svg)
        _write(output / "content", path.stem + ".svg", content_svg)
        _write(output / "created", path.name, created)
        _write(output / "created", path.stem + ".svg", created_svg)
        if png is not None:
            _write(output, path.stem + ".png", png)
    return Result(
        digest,
        dict(original.counts),
        dict(handles),
        original.references,
        dict(errors),
        sha256(created).hexdigest(),
        sha256(data).hexdigest(),
        artwork,
        sha256(png).hexdigest() if png is not None else None,
    )


def _write(directory: Path, name: str, data: bytes) -> None:
    if directory.is_symlink():
        raise CorpusError(f"unexpected output symlink: {directory}")
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / name
    if target.is_symlink() or target.exists() and target.stat().st_nlink > 1:
        raise CorpusError(f"unsafe output path: {target}")
    target.write_bytes(data)


def _aligned(output: Path, name: str, ref: native.Reference, result: Result) -> str:
    """Use the same fixed, native content crop for both actual Canvas files."""
    pixels = ref.image.width, ref.image.height

    def draw(folder: Path, expected: str) -> str:
        data = (folder / name).read_bytes()
        if sha256(data).hexdigest() != expected:
            raise CorpusError(f"{name}: generated CDXML changed before comparison")
        doc = CDXMLDocument.from_string(data)
        svg = doc.to_svg(
            frame=ref.frame,
            transparent_background=True,
            source_color_space=SOURCE_COLOR_SPACE,
            padding=0,
            raster_size=pixels,
        )
        _write(folder / "aligned", Path(name).with_suffix(".svg").name, svg.encode())
        return svg

    rebuilt = draw(output, result.rebuilt_sha256)
    created = draw(output / "created", result.created_sha256)
    # Only the non-painting source identifiers can differ. The identical
    # vector artwork needs rasterizing just once at the original resolution.
    if svg_without_cdxml_ids(rebuilt) != svg_without_cdxml_ids(created):
        raise CorpusError(f"{name}: the two aligned Canvas SVGs differ")
    return rebuilt


def _compare(
    output: Path,
    directory: Path,
    refs: dict[str, native.Reference],
    results: dict[str, Result],
    *,
    export: bool,
) -> dict[str, native.Comparison]:
    created = {name: result.created_sha256 for name, result in results.items()}
    rebuilt = {name: result.rebuilt_sha256 for name, result in results.items()}
    if export:
        native.capture(output / "created", directory / "created", created)
        native.capture(output, directory / "rebuilt", rebuilt)
    a = native.verify_capture(directory / "created", refs, created)
    b = native.verify_capture(directory / "rebuilt", refs, rebuilt)
    comparisons: dict[str, native.Comparison] = {}
    for name, ref in refs.items():
        path = directory / Path(name).with_suffix(".png")
        svg = _aligned(output, name, ref, results[name])
        result = native.measure(
            path,
            ref,
            svg,
            a[name],
            b[name],
            save_mask=partial(_write, output / "differences", path.name),
        )
        comparisons[name] = result
        diff = result.difference
        print(
            f"{name}: {diff.changed_pixels / diff.total_pixels:.3%} pixels differ "
            f"from ChemDraw by > {THRESHOLD}, MAE {diff.mean_absolute_error:.3f}"
            + (f", REGRESSION {result.regressions}" if result.regressions else ""),
            flush=True,
        )
    return comparisons


def run(
    directory: Path,
    output: Path,
    *,
    raster_width: int | None = None,
    native_dir: Path | None = None,
    export_native: bool = False,
    structure_only: bool = False,
) -> int:
    samples = inventory()
    check_directory(directory, samples)
    if output.resolve().is_relative_to(directory.resolve()):
        raise CorpusError("output directory must be outside the ChemDraw samples")
    hashes = {name: spec["sha256"] for name, spec in samples.items()}
    return _regress(
        directory,
        output,
        samples,
        {} if structure_only else native.references(hashes),
        native_dir or output / "native",
        raster_width=raster_width,
        export_native=export_native,
    )


def example(source: Path, *, export_native: bool) -> int:
    """Run the same checks separately for the independent component drawing."""
    data = source.read_bytes()
    digest = sha256(data).hexdigest()
    samples = {source.name: Sample(sha256=digest, elements=dict(Components.read(data).counts))}
    refs = native.references(
        {source.name: digest},
        path=MANIFEST.with_name("chemdraw_components_native.json"),
    )
    output = source.parent / "example"
    directory = output / "source"
    _write(directory, source.name, data)
    return _regress(
        directory,
        output,
        samples,
        refs,
        source.parent / "native" / "example",
        raster_width=1600,
        export_native=export_native,
    )


def _regress(
    directory: Path,
    output: Path,
    samples: dict[str, Sample],
    refs: dict[str, native.Reference],
    images: Path,
    *,
    raster_width: int | None,
    export_native: bool,
) -> int:
    output.mkdir(parents=True, exist_ok=True)
    if refs:
        if images.resolve().is_relative_to(directory.resolve()):
            raise CorpusError("native output must be outside the ChemDraw samples")
        if export_native:
            hashes = {name: spec["sha256"] for name, spec in samples.items()}
            native.capture(directory, images, hashes, originals=refs)
        native.verify_capture(images, refs)
    results: dict[str, Result] = {}
    counts: Counter[str] = Counter()
    for name, sample in samples.items():
        result = rebuild_sample(directory / name, sample, output, raster_width=raster_width)
        results[name] = result
        counts.update(result.elements)
        print(
            f"{name}: {sum(result.elements.values())} elements, "
            f"{result.references} reference slots",
            flush=True,
        )
    checks = _compare(output, images, refs, results, export=export_native) if refs else {}
    failures = [name for name, check in checks.items() if check.regressions]
    report = {
        "samples": {name: asdict(result) for name, result in results.items()},
        "elements": dict(counts),
        "raster_width": raster_width,
        "strict_svg": sum(not result.artwork.diagnostics for result in results.values()),
        "svg_diagnostics": dict(
            sum(
                (Counter(result.artwork.diagnostics) for result in results.values()), Counter[str]()
            )
        ),
        "references": sum(result.references for result in results.values()),
        "native": {name: asdict(check) for name, check in checks.items()},
        "native_regressions": failures,
        "comparison": {
            "reference": "ChemDraw PNG" if checks else None,
            "renderer": "resvg" if checks else None,
            "source_color_space": SOURCE_COLOR_SPACE,
            "background": "white",
            "dpi": 300,
            "threshold": THRESHOLD,
            "grid": GRID,
        },
    }
    summary = json.dumps(report, indent=2, sort_keys=True) + "\n"
    _write(output, "report.json", summary.encode("utf-8"))
    write_galleries(output, summary, images if checks else None, _write)
    print(
        f"{len(samples)} drawings, {counts.total()} elements, {len(counts)} tags. "
        f"ChemDraw comparisons: {len(checks)}, regressions: {len(failures)}. Report in {output}"
    )
    return int(bool(failures))
