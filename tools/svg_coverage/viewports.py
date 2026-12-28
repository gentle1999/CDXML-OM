"""Compare the live default crop with the identical drawing on a larger canvas."""

from __future__ import annotations

import base64
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import astuple, dataclass
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
from typing import Protocol

from lxml import etree

from cdxml_om import CDXMLDocument
from cdxml_om.svg import SVGResult, render_page
from tools.chemdraw_corpus.records import exact_keys, mapping, read_json
from tools.svg_compare import artwork_bytes

from .browser import METRICS, chromium
from .samples import BASELINE

SCRIPT = Path(__file__).with_name("movements.js")


class ViewportCase(Protocol):
    @property
    def source(self) -> Path: ...

    @property
    def name(self) -> str: ...

    def edit(self) -> CDXMLDocument: ...


def _layers(result: SVGResult) -> bytes:
    root = etree.fromstring(result.svg.encode())
    for key in ("viewBox", "width", "height"):
        del root.attrib[key]
    return etree.tostring(root)


@dataclass(frozen=True, slots=True)
class Viewports:
    automatic: SVGResult
    content: SVGResult

    @classmethod
    def render(cls, document: CDXMLDocument, *, padding: float = 2.0) -> Viewports:
        page = document.pages[0]
        auto = render_page(page, strict=True)
        content = render_page(page, frame="content", padding=padding, strict=True)
        if _layers(auto) != _layers(content):
            raise ValueError("viewport selection changed the drawing")
        return cls(auto, content)

    def fingerprint(self, case: ViewportCase, document: CDXMLDocument) -> str:
        digest = sha256()
        for part in (
            case.name.encode(),
            case.source.read_bytes(),
            document.to_string().encode(),
            artwork_bytes(self.automatic.svg),
            artwork_bytes(self.content.svg),
        ):
            digest.update(sha256(part).digest())
        return digest.hexdigest()


def _algorithms() -> dict[str, str]:
    return {path.name: sha256(path.read_bytes()).hexdigest() for path in (METRICS, SCRIPT)}


def _capture(cases: list[ViewportCase], padding: float) -> tuple[str, dict[str, object]]:
    entries: dict[str, object] = {}
    with chromium(script=SCRIPT) as (version, measure):
        for case in cases:
            document = case.edit()
            view = Viewports.render(document, padding=padding)
            counts = measure(
                {
                    "svg": base64.b64encode(view.content.svg.encode()).decode("ascii"),
                    "frame": astuple(view.automatic.bounds),
                    "content": astuple(view.content.bounds),
                }
            )
            entries[case.name] = {"digest": view.fingerprint(case, document), **counts}
    return version, entries


def capture_viewports(
    cases: Iterable[ViewportCase], *, padding: float = 2.0, workers: int = 1
) -> dict[str, object]:
    """Keep a single browser per worker and distribute the largest drawings evenly."""
    ordered = list(cases)
    if workers == 1:
        version, entries = _capture(ordered, padding)
    else:
        groups = [ordered[i::workers] for i in range(workers)]
        with ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
            batches = list(pool.map(_capture, groups, [padding] * workers))
        version = batches[0][0]
        if any(v != version for v, _ in batches):
            raise ValueError("inconsistent Chromium versions across workers")
        entries = {k: v for _, batch in batches for k, v in batch.items()}
    return {
        "schema_version": 1,
        "chromium": version,
        "algorithms": _algorithms(),
        "cases": entries,
    }


def checked_digests(raw: object, cases: Iterable[ViewportCase]) -> dict[str, str]:
    """Reject missing, empty, malformed or clipped results before checking live output."""
    data = mapping(raw, "viewports")
    exact_keys(data, {"schema_version", "chromium", "algorithms", "cases"}, "viewports")
    if (
        type(data["schema_version"]) is not int
        or data["schema_version"] != 1
        or data["chromium"] != read_json(BASELINE)["chromium"]
        or data["algorithms"] != _algorithms()
    ):
        raise ValueError("stale viewport measurements or comparison environment")
    entries = mapping(data["cases"], "cases")
    names = [case.name for case in cases]
    if not names or len(set(names)) != len(names):
        raise ValueError("empty or duplicate viewport list")
    exact_keys(entries, set(names), "cases")
    digests: dict[str, str] = {}
    for name in names:
        record = mapping(entries[name], name)
        exact_keys(record, {"digest", "ink", "outside"}, name)
        ink, outside = record["ink"], record["outside"]
        if type(ink) is not int or ink <= 0 or type(outside) is not int or outside != 0:
            raise ValueError(f"{name}: empty or clipped drawing")
        digest = record["digest"]
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or not set(digest) <= set("0123456789abcdef")
        ):
            raise ValueError(f"{name}: invalid digest")
        digests[name] = digest
    return digests
