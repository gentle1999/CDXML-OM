"""Parse the public SVG output as XML. Tests do not import renderer internals."""

from __future__ import annotations

from lxml import etree
from tests.paths import FIXTURES

from cdxml_om import CDXMLDocument, __version__

NS = "{http://www.w3.org/2000/svg}"
SAVED = FIXTURES / "chemdraw/experiments/02/saved"
COLLECTED = FIXTURES / "chemdraw/experiments/03/collected"


def artwork(source: str) -> etree.Element:
    """Check the only non-graphics subtree before testing the painted layers."""
    svg = etree.fromstring(source.encode())
    (metadata,) = svg.findall(NS + "metadata")
    (rdf,) = metadata
    (description,) = rdf
    prefix = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
    assert rdf.tag == prefix + "RDF"
    assert description.tag == prefix + "Description" and len(description) == 0
    program = f"CDXML-OM {__version__}"
    assert dict(description.attrib) == {
        prefix + "about": "",
        "{http://purl.org/dc/elements/1.1/}creator": program,
        "{http://ns.adobe.com/xap/1.0/}CreatorTool": program,
    }
    assert not list(metadata.itertext())
    svg.remove(metadata)
    return svg


def render(content: str, *, root: str = "", resources: str = "") -> etree.Element:
    document = CDXMLDocument.from_string(f"<CDXML {root}>{resources}<page>{content}</page></CDXML>")
    return artwork(document.to_svg(strict=True))


def saved(name: str) -> etree.Element:
    doc = CDXMLDocument.from_file(SAVED / f"{name}.cdxml")
    return artwork(doc.to_svg(strict=True))


def by_id(svg: etree.Element, identifier: int) -> etree.Element:
    (match,) = svg.findall(f".//{NS}g[@data-cdxml-id='{identifier}']")
    return match


def coords(element: etree.Element) -> tuple[float, ...]:
    return tuple(float(element.attrib[key]) for key in ("x1", "y1", "x2", "y2"))
