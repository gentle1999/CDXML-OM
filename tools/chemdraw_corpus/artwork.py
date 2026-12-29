"""Internal SVG consistency checks across two independent Canvas constructions."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import sha256
from importlib import import_module
from typing import Final, cast

from lxml import etree

from cdxml_om import CDXMLDocument
from cdxml_om.svg import SVGResult, render_page
from tools.svg_compare import documentation_svg

from .records import CorpusError

# The sample gallery uses one palette for page, content and native frames.
SOURCE_COLOR_SPACE: Final = "mac-generic-rgb"


@dataclass(frozen=True)
class Snapshot:
    view_box: str
    groups: dict[str, int]
    diagnostics: dict[str, int]
    sha256: str
    content_sha256: str

    def compare(self, actual: Snapshot, name: str) -> None:
        for field, expected in asdict(self).items():
            value = getattr(actual, field)
            if expected != value:
                raise CorpusError(f"{name}: SVG {field} changed: {expected} != {value}")


@dataclass(frozen=True)
class Rendered:
    page: SVGResult
    content: SVGResult


def render(document: CDXMLDocument) -> Rendered:
    if len(document.pages) != 1:
        raise CorpusError("expected exactly one top-level sample page")
    page = document.pages[0]
    return Rendered(
        render_page(page, frame="page", padding=0, source_color_space=SOURCE_COLOR_SPACE),
        render_page(page, frame="content", padding=2, source_color_space=SOURCE_COLOR_SPACE),
    )


def snapshot(result: Rendered) -> Snapshot:
    # Only local CDXML identities and the creator version may vary. Preserve
    # SVG paint order, coordinates, resources, path data and text exactly.
    data = documentation_svg(result.page.svg).encode("utf-8")
    root = etree.fromstring(data, parser=etree.XMLParser(resolve_entities=False, no_network=True))
    groups = Counter(tag for member in root.iter() if (tag := member.get("data-cdxml-tag")))
    if not groups:
        raise CorpusError("SVG has no painted components")
    issues = Counter(f"{i.tag}: {i.message}" for i in result.page.issues)
    if result.content.issues != result.page.issues:
        raise CorpusError("the two SVG frames have different rendering diagnostics")
    content = documentation_svg(result.content.svg).encode("utf-8")
    return Snapshot(
        root.attrib["viewBox"],
        dict(groups),
        dict(issues),
        sha256(data).hexdigest(),
        sha256(content).hexdigest(),
    )


def rasterize(svg: str, width: int) -> bytes:
    """Render the actual exported SVG with the local fonts and a white page."""
    try:
        renderer = import_module("resvg_py")
    except ImportError as exc:
        raise CorpusError(
            "PNG comparison needs resvg-py. Run uv run --with resvg-py==0.6.0 ..."
        ) from exc
    if not 1 <= width <= 8192:
        raise CorpusError("raster width must be between 1 and 8192")
    return cast(
        bytes, renderer.svg_to_bytes(svg_string=svg, dpi=96, width=width, background="#ffffff")
    )
