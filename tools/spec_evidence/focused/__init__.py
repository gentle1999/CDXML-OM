"""Combine verified focused pages and pinned schema declarations in source order."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

from tools.schema_importer.common import PROJECT_ROOT
from tools.schema_importer.dtd_importer import import_dtd
from tools.spec_evidence.focused.pages import read_pages
from tools.spec_evidence.focused.properties import bond_facts, font_facts, geometry_facts
from tools.spec_evidence.focused.values import content_facts, list_facts, scalar_facts
from tools.spec_evidence.parsing import bond_order_rows, import_bytes
from tools.spec_evidence.records import (
    BASE_EVIDENCE_PATH,
    DTD_PATH,
    EvidenceAcquisitionError,
    PinRecord,
    Snapshot,
    SourceRecord,
    utc_now,
)


def _existing_source_records(path: Path) -> dict[str, SourceRecord]:
    try:
        payload: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise EvidenceAcquisitionError(
            f"cannot read baseline evidence catalog {path}: {exc}"
        ) from exc
    if not isinstance(payload, dict):
        raise EvidenceAcquisitionError("baseline evidence root must be an object")
    mapping = cast(dict[str, object], payload)
    source_value = mapping.get("sources")
    if not isinstance(source_value, list):
        raise EvidenceAcquisitionError("baseline evidence has no sources array")
    records: dict[str, SourceRecord] = {}
    for item in cast(list[object], source_value):
        if not isinstance(item, dict):
            continue
        row = cast(dict[str, object], item)
        source_id = row.get("id")
        if isinstance(source_id, str):
            records[source_id] = cast(SourceRecord, row)
    return records


def _source_records(
    existing_sources: dict[str, SourceRecord], downloaded: dict[str, Snapshot]
) -> list[SourceRecord]:
    focused_sources = [record for _, record in downloaded.values()]
    required_existing_ids = {
        "revvity_dtd",
        "sdk_objects",
        "sdk_document",
        "sdk_object_id",
        "sdk_page_n",
        "sdk_page_t",
        "sdk_page_curve",
        "sdk_page_b",
        "sdk_page_fragment",
        "sdk_page_objecttag",
        "sdk_page_spectrum",
    }
    missing_existing_ids = sorted(required_existing_ids - set(existing_sources))
    if missing_existing_ids:
        raise EvidenceAcquisitionError(
            f"baseline evidence catalog lacks focused source records: {missing_existing_ids}"
        )
    source_records = [existing_sources[source_id] for source_id in sorted(required_existing_ids)]
    source_records.extend(focused_sources)
    return source_records


def _facts(downloaded: dict[str, Snapshot]) -> list[dict[str, object]]:
    dtd_candidate = import_dtd(str(PROJECT_ROOT / DTD_PATH))
    bond_element = next(
        element for element in dtd_candidate.dtd_elements if element.xml_name == "b"
    )
    bond_order = next(
        attribute for attribute in bond_element.attributes if attribute.name == "Order"
    )
    font_element = next(
        element for element in dtd_candidate.dtd_elements if element.xml_name == "font"
    )
    font_charset = next(
        attribute for attribute in font_element.attributes if attribute.name == "charset"
    )
    geometry_entries = import_bytes(
        downloaded["sdk_geometry_properties"][0], "TableOfProperties.htm"
    ).sdk_entries
    bond_rows = bond_order_rows(downloaded["sdk_bond_order"][0])
    if len([row for row in bond_rows if row["xml_token"] is not None]) != 16:
        raise EvidenceAcquisitionError("Bond_Order source no longer lists 16 XML value tokens")
    return [
        *bond_facts(bond_order, bond_rows),
        *font_facts(font_charset),
        *geometry_facts(dtd_candidate, geometry_entries),
        *scalar_facts(),
        *list_facts(),
        *content_facts(),
    ]


def build_focused_evidence(
    pins: dict[str, PinRecord] | None = None,
    *,
    base_catalog: Path | None = None,
) -> dict[str, object]:
    """Fetch focused detailed SDK pages and record XML/binary-specific facts."""
    pin_registry = pins or {}
    existing_sources = _existing_source_records(
        PROJECT_ROOT / BASE_EVIDENCE_PATH if base_catalog is None else base_catalog
    )
    downloaded = read_pages(pin_registry)
    source_records = _source_records(existing_sources, downloaded)
    facts = _facts(downloaded)
    return {
        "format": "cdxml-om-focused-sdk-evidence",
        "format_version": 1,
        "generated_at": utc_now(),
        "method": (
            "Explicit development-time fetch of exact Internet Archive Memento URLs; "
            "only factual extractions and SHA-256 provenance are retained, not HTML."
        ),
        "sources": source_records,
        "facts": facts,
        "limitations": [
            "Historical SDK documentation is not a live ChemDraw runtime verification.",
            "SDK binary types and CDXML lexical representations remain separately scoped.",
            (
                "A source page's CDXML Name is not assumed to be a literal XML attribute "
                "when the page says otherwise."
            ),
            (
                "No semantic implementation or enum ordinal is inferred solely from a "
                "binary numeric type."
            ),
        ],
    }
