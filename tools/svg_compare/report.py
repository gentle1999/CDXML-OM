"""Assemble a self-contained comparison. Only pixel dimensions reach the renderer."""

from __future__ import annotations

import base64
import json
import struct
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path

from lxml import etree

from cdxml_om import CDXMLDocument
from cdxml_om.svg import render_page

_ASSETS = Path(__file__).parent


def png_size(reference: Path) -> tuple[int, int]:
    """Read only the PNG header. No pixel or DPI metadata affects the SVG."""
    with reference.open("rb") as stream:
        header = stream.read(33)
    if len(header) != 33 or header[:16] != bytes.fromhex("89504e470d0a1a0a0000000d49484452"):
        raise ValueError(f"not a PNG reference: {reference}")
    width, height = struct.unpack_from(">II", header, 16)
    if not width or not height:
        raise ValueError(f"invalid PNG dimensions: {reference}")
    return width, height


@dataclass(frozen=True, slots=True)
class Focus:
    label: str
    box: tuple[int, int, int, int]
    color: bool = False


@dataclass(frozen=True, slots=True)
class Negative:
    """One deliberately altered SVG can test multiple regions of a drawing."""

    label: str
    svg: str
    regions: tuple[int, ...]


def attributed_svg(svg: str, credit: str) -> str:
    """Attach credit to SVG downloads, including those supplied by drawing scripts."""
    if not credit:
        return svg
    root = etree.fromstring(svg.encode())
    description = etree.Element("{http://www.w3.org/2000/svg}desc")
    description.text = credit
    root.insert(0, description)
    return etree.tostring(root, encoding="unicode")


@dataclass(frozen=True, slots=True)
class Pair:
    source: Path
    reference: Path
    credit: str = ""
    page: int = 1
    label: str = ""
    regions: tuple[Focus, ...] = ()
    name: str = ""
    on_white: bool = False
    controls: tuple[Negative, ...] = ()

    def svg(self, raster_size: tuple[int, int] | None = None) -> tuple[str, tuple[str, ...]]:
        document = CDXMLDocument.from_file(self.source)
        if not 1 <= self.page <= len(document.pages):
            raise ValueError(f"page {self.page} unavailable in {self.source}")
        rendered = render_page(document.pages[self.page - 1], raster_size=raster_size)
        return attributed_svg(rendered.svg, self.credit), tuple(map(str, rendered.issues))

    def payload(self) -> dict[str, object]:
        w, h = png_size(self.reference)
        svg, issues = self.svg((w, h))
        image = self.reference.read_bytes()
        for region in self.regions:
            x, y, right, bottom = region.box
            if not (0 <= x < right <= w and 0 <= y < bottom <= h):
                raise ValueError(f"{region.label}: region outside {self.reference}")
        controls: list[dict[str, object]] = []
        seen: set[int] = set()
        for control in self.controls:
            if not control.regions:
                raise ValueError(f"{control.label}: no region for negative control")
            for index in control.regions:
                if index in seen or not 0 <= index < len(self.regions):
                    raise ValueError(f"{control.label}: duplicate or invalid region {index}")
                seen.add(index)
            credit = f"负对照 · {control.label} · {self.credit}"
            variant = attributed_svg(control.svg, credit)
            controls.append(
                {
                    "label": control.label,
                    "regions": control.regions,
                    "svg": base64.b64encode(variant.encode()).decode("ascii"),
                }
            )
        return {
            "name": self.name or self.source.stem,
            "label": self.label,
            "regions": [asdict(region) for region in self.regions],
            "controls": controls,
            "page": self.page,
            "onWhite": self.on_white,
            "credit": self.credit,
            "issues": issues,
            "width": w,
            "height": h,
            "sourceHash": sha256(self.source.read_bytes()).hexdigest(),
            "referenceHash": sha256(image).hexdigest(),
            "reference": base64.b64encode(image).decode("ascii"),
            "svg": base64.b64encode(svg.encode()).decode("ascii"),
        }


def write_report(pairs: Sequence[Pair], output: Path) -> None:
    """Bundle browser assets, attributed SVGs and unmodified reference bytes."""
    if not pairs:
        raise ValueError("at least one drawing and reference pair is required")
    if output.exists() and any(
        output.samefile(p) for pair in pairs for p in (pair.source, pair.reference)
    ):
        raise ValueError("report destination must differ from the inputs")
    items = json.dumps([pair.payload() for pair in pairs], ensure_ascii=False).replace(
        "<", "\\u003c"
    )
    html = (_ASSETS / "index.html").read_text(encoding="utf-8")
    for asset in ("style.css", "metrics.js", "compare.js"):
        html = html.replace(f"/* {asset} */", (_ASSETS / asset).read_text(encoding="utf-8"))
    output.write_text(html.replace("{{data}}", items), encoding="utf-8")
