"""Byte encodings and retained XML structure accepted by the public I/O API."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from lxml import etree

from cdxml_om import CDXMLDocument, Node, TextRun
from cdxml_om.core.geometry import Point2D

_XML_BODY = (
    "<CDXML><page id='1'><fragment id='2'>"
    "<n id='3' Element='6' Charge='-1' p='1.25 2.50'/>"
    "</fragment><t id='4'><s font='0'>café β</s></t></page></CDXML>"
)
XMLNode = Any


def _encoded_document(codec: str, declaration: str, bom: bytes = b"") -> bytes:
    xml = f"<?xml version='1.0' encoding='{declaration}'?>{_XML_BODY}"
    return bom + xml.encode(codec)


def _assert_known_content(document: CDXMLDocument) -> None:
    node = document.find(Node)[0]
    assert node.id == 3
    assert node.element == 6
    assert node.charge == -1
    assert node.position == Point2D(1.25, 2.5)
    assert document.find(TextRun)[0].content == "café β"


@pytest.mark.parametrize(
    ("codec", "declaration", "bom"),
    [
        ("utf-8", "UTF-8", b""),
        ("utf-8", "UTF-8", b"\xef\xbb\xbf"),
        ("utf-16-le", "UTF-16", b"\xff\xfe"),
        ("utf-16-be", "UTF-16", b"\xfe\xff"),
    ],
    ids=("utf8", "utf8-bom", "utf16le", "utf16be"),
)
def test_from_string_bytes_and_file_decode_declared_encodings(
    tmp_path: Path,
    codec: str,
    declaration: str,
    bom: bytes,
) -> None:
    source = _encoded_document(codec, declaration, bom)
    source_path = tmp_path / "encoded.cdxml"
    source_path.write_bytes(source)

    from_bytes = CDXMLDocument.from_string(source)
    from_file = CDXMLDocument.from_file(source_path)

    _assert_known_content(from_bytes)
    _assert_known_content(from_file)
    assert from_bytes.pages[0].id == from_file.pages[0].id


def test_unicode_string_uses_unicode_text_despite_stale_encoding_declaration() -> None:
    source = (
        "<?xml version='1.0' encoding='ISO-8859-1'?>"
        "<CDXML><page id='1'><t id='2'><s>café β</s></t></page></CDXML>"
    )

    document = CDXMLDocument.from_string(source)

    assert document.find(TextRun)[0].content == "café β"
    serialized = document.to_string()
    assert "encoding='UTF-8'" in serialized or 'encoding="UTF-8"' in serialized
    assert CDXMLDocument.from_string(serialized).find(TextRun)[0].content == "café β"


def test_file_output_declares_its_encoding_and_can_be_read_again(tmp_path: Path) -> None:
    document = CDXMLDocument.from_string(_encoded_document("utf-8", "UTF-8"))
    output = tmp_path / "converted-utf16.cdxml"

    document.to_file(output, encoding="UTF-16")

    serialized = output.read_bytes()
    assert serialized.startswith((b"\xff\xfe", b"\xfe\xff"))
    restored = CDXMLDocument.from_file(output)
    _assert_known_content(restored)


@pytest.mark.parametrize("encoding", ["US-ASCII", "ISO-8859-1", "Windows-1252"])
@pytest.mark.parametrize(
    "payload",
    ["<![CDATA[能量 ΔG]]>", "<!--能量 ΔG-->", "<?vendor 能量 ΔG?>", "<v/><![CDATA[能量 ΔG]]>"],
)
def test_lossy_legacy_encoding_never_overwrites_a_file(
    tmp_path: Path, encoding: str, payload: str
) -> None:
    doc = CDXMLDocument.from_string(f"<CDXML><vendor>{payload}</vendor></CDXML>")
    output = tmp_path / "existing.cdxml"
    output.write_bytes(b"original")
    original = doc.to_string()
    with pytest.raises(ValueError, match="UTF-8"):
        doc.to_string(encoding=encoding)
    with pytest.raises(ValueError, match="UTF-8"):
        doc.to_file(output, encoding=encoding)
    assert output.read_bytes() == b"original"
    assert doc.to_string() == original


@pytest.mark.parametrize("encoding", ["US-ASCII", "ISO-8859-1", "Windows-1252", "UTF-16"])
@pytest.mark.parametrize("pretty", [True, False])
def test_ordinary_text_can_use_references_alongside_literal_cdata(
    tmp_path: Path, encoding: str, pretty: bool
) -> None:
    source = (
        "<?before keep?><CDXML><vendor title='能量'>"
        "<![CDATA[literal &#916;]]> ΔG</vendor></CDXML><!--after-->"
    )
    doc = CDXMLDocument.from_string(source)
    output = tmp_path / "new.cdxml"
    text = doc.to_string(encoding=encoding, pretty_print=pretty)
    doc.to_file(output, encoding=encoding, pretty_print=pretty)
    assert output.read_bytes().decode(encoding) == text
    assert "<![CDATA[literal &#916;]]>" in text
    for restored in (CDXMLDocument.from_string(text), CDXMLDocument.from_file(output)):
        vendor = restored.tree.getroot()[0]
        assert vendor.get("title") == "能量"
        assert vendor.text == "literal &#916; ΔG"


def test_cdata_uses_the_requested_encoding_when_representable(tmp_path: Path) -> None:
    doc = CDXMLDocument.from_string("<CDXML><vendor><![CDATA[café]]></vendor></CDXML>")
    output = tmp_path / "latin.cdxml"
    doc.to_file(output, encoding="ISO-8859-1")
    assert b"<![CDATA[caf\xe9]]>" in output.read_bytes()
    assert CDXMLDocument.from_file(output).to_string() == doc.to_string()


def _node_signature(node: XMLNode) -> tuple[object, ...]:
    if node.tag is etree.Comment:
        return ("comment", node.text, node.tail)
    if node.tag is etree.ProcessingInstruction:
        return ("pi", node.target, node.text, node.tail)
    if node.tag is etree.Entity:
        return ("entity", node.name, node.tail)
    namespaces = tuple(sorted((prefix or "", uri) for prefix, uri in node.nsmap.items()))
    attributes = tuple(sorted(node.attrib.items()))
    return (
        "element",
        node.tag,
        namespaces,
        attributes,
        node.text,
        tuple(_node_signature(child) for child in node),
        node.tail,
    )


def _outside_root_signature(root: XMLNode, *, before: bool) -> tuple[tuple[object, ...], ...]:
    sibling = root.getprevious() if before else root.getnext()
    nodes: list[XMLNode] = []
    while sibling is not None:
        nodes.append(sibling)
        sibling = sibling.getprevious() if before else sibling.getnext()
    if before:
        nodes.reverse()
    return tuple(_node_signature(node) for node in nodes)


def _document_signature(document: CDXMLDocument) -> tuple[object, ...]:
    root = document.tree.getroot()
    return (
        document.tree.docinfo.doctype.split("[", maxsplit=1)[0].strip(),
        _outside_root_signature(root, before=True),
        _node_signature(root),
        _outside_root_signature(root, before=False),
    )


def test_typed_edit_retains_doctype_entities_mixed_namespaced_content_and_misc_nodes() -> None:
    source = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<!--before root--><?vendor pre?>"
        "<!DOCTYPE CDXML [<!ENTITY marker 'internal marker'>]>"
        "<CDXML xmlns:v='urn:vendor'><page id='1'><fragment id='2'>"
        "<n id='3' Element='6' Charge='-1' p='1 2'/>"
        "<v:payload v:mode='opaque'>left&marker;"
        "<![CDATA[<cdata> & text]]>middle"
        "<v:child code='x'>inside</v:child>right"
        "</v:payload><!--inside root--><?vendor inside?>"
        "</fragment></page></CDXML><!--after root--><?vendor post?>"
    )
    document = CDXMLDocument.from_string(source)
    document.find(Node)[0].charge = 1
    expected = _document_signature(document)

    serialized = document.to_string()

    assert serialized != source
    assert "<!ENTITY marker" in serialized
    assert "&marker;" in serialized
    assert "<![CDATA[<cdata> & text]]>" in serialized
    assert "urn:vendor" in serialized
    restored = CDXMLDocument.from_string(serialized)

    assert _document_signature(restored) == expected
    assert restored.find(Node)[0].charge == 1
    assert restored.find(Node)[0].raw_attributes["Charge"] == "1"
