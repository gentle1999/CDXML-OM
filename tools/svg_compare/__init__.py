"""Offline comparison of CDXML-OM drawings and reference PNGs."""

from lxml import etree

from cdxml_om import __version__

_SVG = "{http://www.w3.org/2000/svg}"
_RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"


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
        "{http://purl.org/dc/elements/1.1/}creator": program,
        "{http://ns.adobe.com/xap/1.0/}CreatorTool": program,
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


def svg_without_cdxml_ids(svg: str) -> str:
    """Compare independent CDXML-OM renders that may number their objects differently.

    Only the renderer's source IDs on SVG groups are local to each projection.
    Keep SVG references, paint order, text and all other attributes intact.
    Use the original SVG for snapshot, identity and evidence checks.
    """
    root = etree.fromstring(svg.encode(), parser=etree.XMLParser(resolve_entities=False))
    for group in root.iter("{http://www.w3.org/2000/svg}g"):
        group.attrib.pop("data-cdxml-id", None)
    return etree.tostring(root, encoding="unicode")
