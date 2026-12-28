"""Parse archived SDK HTML independently of its transport and catalog layout."""

from __future__ import annotations

import re
import tempfile

from lxml import html

from tools.schema_importer.candidate import CandidateDocument
from tools.schema_importer.errors import ImporterError
from tools.schema_importer.sdk_importer import import_sdk_html
from tools.spec_evidence.records import CDXObjectIDFact, EvidenceAcquisitionError


def import_bytes(content: bytes, name: str) -> CandidateDocument:
    # The established importer hashes the exact local bytes and applies its
    # external-reference guard before parsing. This temporary file is discarded.
    with tempfile.NamedTemporaryFile(prefix="cdxml-sdk-", suffix=".html") as temporary:
        temporary.write(content)
        temporary.flush()
        try:
            return import_sdk_html(temporary.name)
        except ImporterError as exc:
            raise EvidenceAcquisitionError(f"cannot parse SDK page {name}: {exc}") from exc


def _cell_text(cell: html.HtmlElement) -> str:
    return " ".join(" ".join(cell.itertext()).split())


def _normalized_header(value: str) -> str:
    return " ".join(value.strip().rstrip(":").casefold().split())


def _direct_cells(row: html.HtmlElement) -> list[html.HtmlElement]:
    return [node for node in row.xpath("./th | ./td") if isinstance(node, html.HtmlElement)]


def _direct_rows(table: html.HtmlElement) -> list[html.HtmlElement]:
    rows: list[html.HtmlElement] = []
    for node in table.xpath(".//tr"):
        if not isinstance(node, html.HtmlElement):
            continue
        nearest_table = node.xpath("ancestor::table[1]")
        if nearest_table and nearest_table[0] is table:
            rows.append(node)
    return rows


def inventory_links(content: bytes) -> dict[str, str]:
    document = html.document_fromstring(
        content, parser=html.HTMLParser(no_network=True, recover=True, default_doctype=False)
    )
    links: dict[str, str] = {}
    for table in document.xpath("//table"):
        if not isinstance(table, html.HtmlElement):
            continue
        rows = _direct_rows(table)
        positions: dict[str, int] | None = None
        for row in rows:
            cells = _direct_cells(row)
            headers = tuple(_normalized_header(_cell_text(cell)) for cell in cells)
            if {"object", "value", "name", "cdxml name"}.issubset(headers):
                positions = {header: index for index, header in enumerate(headers)}
                continue
            if positions is None or len(cells) < len(positions):
                continue
            xml_name = _cell_text(cells[positions["cdxml name"]]).strip()
            if not xml_name:
                continue
            hrefs = cells[positions["object"]].xpath(".//a[1]/@href")
            if hrefs:
                links[xml_name] = hrefs[0]
    return links


def parse_object_id_fact(content: bytes) -> CDXObjectIDFact:
    document = html.document_fromstring(
        content, parser=html.HTMLParser(no_network=True, recover=True, default_doctype=False)
    )
    text = " ".join(" ".join(document.itertext()).split())
    if "CDXObjectID" not in text or "UINT32" not in text:
        raise EvidenceAcquisitionError("CDXObjectID source no longer states UINT32")
    if "unique within a CDX/CDXML file" not in text:
        raise EvidenceAcquisitionError("CDXObjectID source no longer states file-level uniqueness")
    return {
        "datatype": "CDXObjectID",
        "underlying_binary_type": "UINT32",
        "xml_example": '"1 2 3 4"',
        "id_resolution_statement": (
            "IDs should be unique within a CDX/CDXML file; if ambiguous, the reference "
            "resolves to the closest object with that ID."
        ),
        "locator": "CDXObjectID section; CDXML example",
    }


def focused_page_text(content: bytes) -> str:
    parser = html.HTMLParser(no_network=True, recover=True, default_doctype=False)
    document = html.document_fromstring(content, parser=parser)
    return " ".join(" ".join(document.itertext()).split())


def bond_order_rows(content: bytes) -> list[dict[str, str | None]]:
    parser = html.HTMLParser(no_network=True, recover=True, default_doctype=False)
    document = html.document_fromstring(content, parser=parser)
    for table in document.xpath("//table"):
        if not isinstance(table, html.HtmlElement):
            continue
        rows = _direct_rows(table)
        headers: dict[str, int] | None = None
        for row in rows:
            cells = _direct_cells(row)
            candidate = [_normalized_header(_cell_text(cell)) for cell in cells]
            if {"value", "cdxml name", "description"}.issubset(candidate):
                headers = {value: index for index, value in enumerate(candidate)}
                break
        if headers is None:
            continue
        result: list[dict[str, str | None]] = []
        for row in rows:
            cells = _direct_cells(row)
            if len(cells) <= max(headers.values()):
                continue
            value_text = _cell_text(cells[headers["value"]]).strip()
            if re.fullmatch(r"0[xX][0-9a-fA-F]+", value_text) is None:
                continue
            xml_token = _cell_text(cells[headers["cdxml name"]]).strip() or None
            result.append({"binary_value": value_text, "xml_token": xml_token})
        if result:
            return result
    raise EvidenceAcquisitionError("Bond_Order page has no parseable value/CDXML Name table")
