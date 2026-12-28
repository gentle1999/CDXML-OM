"""Construct only SVG elements and attributes controlled by the renderer."""

from __future__ import annotations

from lxml import etree

from cdxml_om._version import PROGRAM
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.paths import Cubic, Path, Quadratic
from cdxml_om.geometry.primitives import Vec, number

SVG = "http://www.w3.org/2000/svg"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"
_RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
_DC = "http://purl.org/dc/elements/1.1/"
_XMP = "http://ns.adobe.com/xap/1.0/"


def child(parent: etree.Element, tag: str, **attributes: str | float | None) -> etree.Element:
    attrs = {
        key.replace("_", "-"): value if isinstance(value, str) else number(value)
        for key, value in attributes.items()
        if value is not None
    }
    return etree.SubElement(parent, f"{{{SVG}}}{tag}", attrs)


def add_metadata(svg: etree.Element) -> None:
    """Use RDF property attributes so only the artwork contributes SVG text."""
    rdf = etree.SubElement(
        child(svg, "metadata"),
        f"{{{_RDF}}}RDF",
        nsmap={"rdf": _RDF, "dc": _DC, "xmp": _XMP},
    )
    etree.SubElement(
        rdf,
        f"{{{_RDF}}}Description",
        {f"{{{_RDF}}}about": "", f"{{{_DC}}}creator": PROGRAM, f"{{{_XMP}}}CreatorTool": PROGRAM},
    )


def rotate(item: etree.Element, degrees: float, center: Vec) -> None:
    """An angle that vanishes at SVG precision needs no identity transform."""
    if degrees and (angle := number(degrees)) not in {"0", "360", "-360"}:
        item.set("transform", f"rotate({angle} {center})")


def group(source: CDXMLElement) -> etree.Element:
    result = etree.Element(f"{{{SVG}}}g")
    result.set("data-cdxml-tag", source.xml_tag)
    if (identifier := source.id_text) is not None:
        result.set("data-cdxml-id", identifier)
    return result


def line(
    parent: etree.Element,
    a: Vec,
    b: Vec,
    color: str,
    width: float,
    *,
    dash: str | None = None,
    cap: str | None = None,
) -> etree.Element:
    return child(
        parent,
        "line",
        x1=a.x,
        y1=a.y,
        x2=b.x,
        y2=b.y,
        stroke=color,
        stroke_width=width,
        stroke_dasharray=dash,
        stroke_linecap=cap,
    )


def path(
    parent: etree.Element,
    d: str,
    color: str,
    width: float,
    *,
    fill: str = "none",
) -> etree.Element:
    return child(parent, "path", d=d, stroke=color, stroke_width=width, fill=fill)


def path_data(shape: Path) -> str:
    commands = [f"M {shape.start}"]
    for segment in shape.segments:
        if isinstance(segment, Vec):
            commands.append(f"L {segment}")
        elif isinstance(segment, Cubic):
            commands.append(f"C {segment.first} {segment.second} {segment.end}")
        elif isinstance(segment, Quadratic):
            commands.append(
                f"T {segment.end}" if segment.smooth else f"Q {segment.control} {segment.end}"
            )
        else:
            commands.append(
                f"A {number(segment.rx)} {number(segment.ry)} {number(segment.rotation)}"
                f" {int(segment.large)} {int(segment.clockwise)} {segment.end}"
            )
    if shape.closed:
        commands.append("Z")
    return " ".join(commands)
