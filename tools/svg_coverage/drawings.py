"""Render the same page used by the comparison tool and retain both XML trees."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256

from lxml import etree

from cdxml_om import CDXMLDocument
from cdxml_om.svg import SVGResult, render_page
from tools.svg_compare import artwork_bytes

from .samples import Sample


@dataclass(frozen=True)
class Drawing:
    sample: Sample
    source: etree.Element
    svg: etree.Element
    result: SVGResult

    def hashes(self) -> dict[str, str]:
        png = self.sample.reference
        if png is None:
            raise ValueError(f"{self.sample.name}: missing reference")
        return {
            "cdxml": sha256(self.sample.source.read_bytes()).hexdigest(),
            "png": sha256(png.read_bytes()).hexdigest(),
            "svg": sha256(artwork_bytes(self.result.svg)).hexdigest(),
        }


def render(sample: Sample) -> Drawing:
    data = sample.source.read_bytes()
    source = etree.fromstring(data, parser=etree.XMLParser(resolve_entities=False, no_network=True))
    document = CDXMLDocument.from_string(data)
    if len(document.pages) != 1:
        raise ValueError(f"{sample.name}: expected one logical page")
    result = render_page(document.pages[0], raster_size=sample.raster_size)
    return Drawing(sample, source, etree.fromstring(result.svg.encode()), result)
