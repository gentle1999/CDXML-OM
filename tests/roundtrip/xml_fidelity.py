"""Independent XML comparisons shared by the CDXML fixture suites."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from lxml import etree

from cdxml_om import CDXMLDocument


def safe_tree(source: bytes) -> etree._ElementTree:
    parser = etree.XMLParser(
        resolve_entities=False,
        load_dtd=False,
        no_network=True,
        recover=False,
        remove_blank_text=False,
        remove_comments=False,
        remove_pis=False,
        strip_cdata=False,
    )
    return etree.parse(BytesIO(source), parser)


def element_fingerprint(
    element: etree._Element, *, moved_node: str | None = None
) -> tuple[object, ...]:
    if isinstance(element, etree._Comment):
        tag = "#comment"
    elif isinstance(element, etree._ProcessingInstruction):
        tag = f"#pi:{element.target}"
    elif isinstance(element, etree._Entity):
        tag = f"#entity:{element.name}"
    else:
        tag = element.tag
    attributes = dict(element.attrib)
    if moved_node is not None and tag == "n" and attributes.get("id") == moved_node:
        attributes.pop("p", None)
    return (
        tag,
        tuple(sorted(attributes.items())),
        element.text,
        element.tail,
        tuple(element_fingerprint(child, moved_node=moved_node) for child in element),
    )


def document_fingerprint(
    tree: etree._ElementTree, *, moved_node: str | None = None
) -> tuple[object, ...]:
    info = tree.docinfo
    dtd = info.internalDTD
    entities = (
        ()
        if dtd is None
        else tuple(sorted((e.name, e.content, e.orig, e.system_url) for e in dtd.iterentities()))
    )
    root = tree.getroot()
    return (
        (info.doctype, info.root_name, info.public_id, info.system_url, entities),
        tuple(reversed([element_fingerprint(n) for n in root.itersiblings(preceding=True)])),
        element_fingerprint(root, moved_node=moved_node),
        tuple(element_fingerprint(n) for n in root.itersiblings()),
    )


def round_trips(path: Path) -> list[tuple[CDXMLDocument, etree._ElementTree]]:
    """Check the source and two independent reloads, including the document prolog."""
    data = path.read_bytes()
    tree = safe_tree(data)
    expected = document_fingerprint(tree)
    doc = CDXMLDocument.from_file(path)
    copies = [(doc, tree)]
    for _ in range(2):
        xml = doc.to_string()
        tree = safe_tree(xml.encode("utf-8"))
        assert document_fingerprint(tree) == expected, path
        doc = CDXMLDocument.from_string(xml)
        copies.append((doc, tree))
    assert path.read_bytes() == data
    return copies
