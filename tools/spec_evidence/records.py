"""Typed evidence rows, source identifiers and common citation fields."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import TypedDict

from tools.schema_importer.candidate import SDKEntryCandidate

DTD_PATH = Path("schema/sources/revvity-CDXML.dtd")
BASE_EVIDENCE_PATH = Path("schema/sources/sdk/evidence.json")


class EvidenceAcquisitionError(RuntimeError):
    """A pinned evidence source could not be retrieved or parsed."""


class SourceRecord(TypedDict):
    id: str
    original_url: str
    snapshot_url: str | None
    captured_at: str | None
    retrieved_at: str
    sha256: str
    bytes: int
    snapshot_kind: str
    redistribution: str


class PinRecord(TypedDict, total=False):
    snapshot_url: str
    sha256: str


class EvidenceRef(TypedDict):
    source_id: str
    locator: str


class SDKFact(TypedDict):
    namespace: str
    relation: str
    display_name: str | None
    value_text: str | None
    cdx_id: int | None
    cdx_constant: str | None
    xml_name: str | None
    sdk_type: str | None
    owner_xml_name: str | None
    locator: str


class SDKMatch(TypedDict):
    cdx_id: int | None
    cdx_constant: str | None
    sdk_type: str | None
    value_text: str | None
    source: EvidenceRef


class SDKNameMatch(TypedDict):
    xml_name: str
    cdx_id: int | None
    cdx_constant: str | None
    sdk_type: str | None
    source: EvidenceRef


class OwnerAttributePair(TypedDict):
    owner_xml_name: str
    xml_name: str
    dtd_type: str
    required: bool
    default_kind: str
    default_value: str | None
    enum_values: list[str]
    dtd_source: EvidenceRef
    sdk_mapping_status: str
    sdk_matches: list[SDKMatch]
    sdk_case_variant_matches: list[SDKNameMatch]
    reference_target: str | None


class SDKOnlyProperty(TypedDict):
    owner_xml_name: str
    xml_name: str
    classification: str
    sdk_facts: list[SDKMatch]


class CDXObjectIDFact(TypedDict):
    datatype: str
    underlying_binary_type: str
    xml_example: str
    id_resolution_statement: str
    locator: str


def source_id_for_xml(xml_name: str) -> str:
    if xml_name == "CDXML":
        return "sdk_document"
    normalized = re.sub(r"[^a-z0-9]+", "_", xml_name.casefold()).strip("_")
    return f"sdk_page_{normalized}"


def entry_fact(entry: SDKEntryCandidate) -> SDKFact:
    return {
        "namespace": entry.namespace,
        "relation": entry.relation,
        "display_name": entry.display_name,
        "value_text": entry.value_text,
        "cdx_id": entry.cdx_id,
        "cdx_constant": entry.cdx_constant,
        "xml_name": entry.xml_name,
        "sdk_type": entry.type_name,
        "owner_xml_name": entry.owner_xml_name,
        "locator": entry.locator,
    }


def source_ref(source_id: str, locator: str) -> EvidenceRef:
    return {"source_id": source_id, "locator": locator}


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


Snapshot = tuple[bytes, SourceRecord]
