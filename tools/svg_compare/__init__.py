"""Offline comparison of CDXML-OM drawings and reference PNGs."""

import re

from lxml import etree

from cdxml_om import __version__

_SVG = "{http://www.w3.org/2000/svg}"
_RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
_CREATOR = "{http://purl.org/dc/elements/1.1/}creator"
_TOOL = "{http://ns.adobe.com/xap/1.0/}CreatorTool"


def _program_credit(node: etree.Element) -> bool:
    for tag in (_SVG + "metadata", _RDF + "RDF"):
        if node.tag != tag or node.attrib or node.text or node.tail or len(node) != 1:
            return False
        node = node[0]
    if node.tag != _RDF + "Description" or node.text or node.tail or len(node):
        return False
    program = f"CDXML-OM {__version__}"
    return dict(node.attrib) == {
        _RDF + "about": "",
        _CREATOR: program,
        _TOOL: program,
    }


def artwork_bytes(svg: str) -> bytes:
    """Bind pixel evidence to the original layers across package releases.

    Only the renderer's exact, non-painting program credit is exempt. Retain
    unknown metadata, all object identities and any other changes verbatim.
    The browser always receives the complete output.
    """
    raw = svg.encode()
    if "<metadata>" not in svg:
        return raw
    root = etree.fromstring(raw, parser=etree.XMLParser(resolve_entities=False))
    if root.tag != _SVG + "svg" or not len(root) or not _program_credit(root[-1]):
        return raw
    if etree.tostring(root, encoding="UTF-8") != raw:
        return raw
    root.remove(root[-1])
    return etree.tostring(root, encoding="UTF-8")


def _without_source_ids(svg: str) -> etree.Element:
    root = etree.fromstring(svg.encode(), parser=etree.XMLParser(resolve_entities=False))
    for group in root.iter(_SVG + "g"):
        group.attrib.pop("data-cdxml-id", None)
    return root


def svg_without_cdxml_ids(svg: str) -> str:
    """Compare independent CDXML-OM renders that may number their objects differently.

    Only the renderer's source IDs on SVG groups are local to each projection.
    Keep SVG references, paint order, text and all other attributes intact.
    Use the original SVG for snapshot, identity and evidence checks.
    """
    return etree.tostring(_without_source_ids(svg), encoding="unicode")


def documentation_svg(svg: str) -> str:
    """Compare guide artwork across releases, retaining both program credit fields."""
    root = _without_source_ids(svg)
    credit = root.find(f"{_SVG}metadata/{_RDF}RDF/{_RDF}Description")
    if credit is not None:
        name = credit.get(_CREATOR, "")
        if credit.get(_TOOL) == name and re.fullmatch(r"CDXML-OM \d[\w.!+~-]*", name):
            credit.set(_CREATOR, "CDXML-OM")
            credit.set(_TOOL, "CDXML-OM")
    return etree.tostring(root, encoding="unicode")
