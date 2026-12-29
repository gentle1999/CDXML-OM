"""Offline viewers containing the verified native PNGs and Canvas output."""

from __future__ import annotations

import base64
import gzip
import json
import re
from collections.abc import Callable, Iterable
from hashlib import sha256
from pathlib import Path

from .records import CorpusError

_TEMPLATE = Path(__file__).with_name("samples.html")
_GROUP = re.compile(r'(<g data-cdxml-tag="[^"]+")( data-cdxml-id="[^"]+")?')


def _pack(data: bytes) -> str:
    return base64.b64encode(gzip.compress(data, compresslevel=6, mtime=0)).decode("ascii")


def _svg_views(output: Path, name: str, folders: Iterable[str]) -> str:
    """Share identical paint bytes, preserving each viewport and group identity."""
    views: dict[str, tuple[str, list[str]]] = {}
    body = ""
    for folder in folders:
        svg = (output / folder / name).read_text(encoding="utf-8")
        prefix, sep, layers = svg.partition("<g ")
        if not sep:
            raise CorpusError(f"{name}: missing SVG groups")
        layers = sep + layers
        shared = _GROUP.sub(r"\1", layers)
        if body and shared != body:
            raise CorpusError(f"{name}: inconsistent SVG layers in {folder}")
        body = shared
        views[folder] = (prefix, [match[1] for match in _GROUP.findall(layers)])
    return _pack(json.dumps([body, views], ensure_ascii=False).encode("utf-8"))


def _html(template: str, assets: dict[str, dict[str, str]], summary: str) -> bytes:
    data = json.dumps(assets).replace("<", r"\u003c")
    return (
        template.replace("__ASSETS__", data)
        .replace("__REPORT__", summary.replace("<", r"\u003c"))
        .encode("utf-8")
    )


def write_galleries(
    output: Path, summary: str, native: Path | None, write: Callable[[Path, str, bytes], None]
) -> None:
    """Also emit a standalone page per drawing for hosts with small preview limits."""
    template = _TEMPLATE.read_text(encoding="utf-8")
    report = json.loads(summary)
    assets: dict[str, dict[str, str]] = {}
    documents: dict[str, dict[str, str]] = {}
    for name, result in report["samples"].items():
        stem = Path(name).stem
        row = assets[name] = {"svg": _svg_views(output, stem + ".svg", ("content", "", "created"))}
        documents[name] = {}
        for variant, folder in (("created", output / "created"), ("rebuilt", output)):
            data = (folder / name).read_bytes()
            if sha256(data).hexdigest() != result[variant + "_sha256"]:
                raise CorpusError(f"{name}: {variant} CDXML changed before embedding")
            documents[name][variant] = _pack(data)
        if native is not None:
            row["aligned"] = _svg_views(output, stem + ".svg", ("aligned", "created/aligned"))
            check = report["native"][name]
            if stamp := check["difference"].get("mask_sha256"):
                mask = (output / "differences" / (stem + ".png")).read_bytes()
                if sha256(mask).hexdigest() != stamp:
                    raise CorpusError(f"{name}: difference mask changed before embedding")
                row["mask"] = base64.b64encode(mask).decode("ascii")
            for variant in ("original", "created", "rebuilt"):
                folder = native if variant == "original" else native / variant
                image = (folder / (stem + ".png")).read_bytes()
                digest = sha256(image).hexdigest()
                if digest != check[variant]["sha256"]:
                    raise CorpusError(f"{name}: {variant} native PNG changed before embedding")
                # Deduplicate only after checking all three independent exports.
                if digest not in row:
                    row[digest] = base64.b64encode(image).decode("ascii")
            single = dict(
                report,
                samples={name: result},
                elements=result["elements"],
                references=result["references"],
                native={name: check},
                native_regressions=[name] if check["regressions"] else [],
                svg_diagnostics=result["artwork"]["diagnostics"],
                strict_svg=int(not result["artwork"]["diagnostics"]),
            )
            write(
                output / "single",
                stem + ".html",
                _html(template, {name: row | documents[name]}, json.dumps(single)),
            )
    html = _html(template, assets, summary)
    write(output, "index.html", html)
    native_first = html.replace(b'data-engine="svg"', b'data-engine="native"', 1)
    write(output, "compare.html", native_first if native else html)
    for name, row in assets.items():
        row.update(documents[name])
        if report["raster_width"] is not None:
            image = (output / Path(name).with_suffix(".png")).read_bytes()
            if sha256(image).hexdigest() != report["samples"][name]["png_sha256"]:
                raise CorpusError(f"{name}: project PNG changed before embedding")
            row["png"] = base64.b64encode(image).decode("ascii")
    write(output, "all-files.html", _html(template, assets, summary))
