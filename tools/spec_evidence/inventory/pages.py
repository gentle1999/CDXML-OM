"""Read the SDK object inventory and index the available detail pages by source ID."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from tools.schema_importer.candidate import SDKEntryCandidate
from tools.spec_evidence.archive import (
    INDEX_CAPTURE,
    INVENTORY_URL,
    NEAREST_CAPTURE,
    OBJECT_ID_URL,
    ORIGINAL_ROOT,
    PageRequest,
    fetch_page,
    fetch_pages,
)
from tools.spec_evidence.parsing import import_bytes, inventory_links, parse_object_id_fact
from tools.spec_evidence.records import (
    CDXObjectIDFact,
    EvidenceAcquisitionError,
    PinRecord,
    SDKFact,
    SourceRecord,
    entry_fact,
    source_id_for_xml,
)


@dataclass(frozen=True, slots=True)
class Inventory:
    entries: list[SDKEntryCandidate]
    properties: dict[str, list[SDKFact]]
    subobjects: dict[str, list[SDKFact]]
    sources: dict[str, SourceRecord]
    unavailable: dict[str, str]
    object_id: CDXObjectIDFact


def _detail_pages(
    inventory_entries: list[SDKEntryCandidate], links: dict[str, str]
) -> tuple[list[PageRequest], dict[str, str]]:
    pages: list[PageRequest] = []
    detail_unavailable: dict[str, str] = {}
    for entry in inventory_entries:
        if entry.xml_name is None:
            raise EvidenceAcquisitionError("inventory entry has no CDXML name")
        href = links.get(entry.xml_name)
        if href is None:
            detail_unavailable[entry.xml_name] = "AllCDXObjects has no page link for this entry."
            continue
        if href.startswith(("http:", "https:")) or ".." in Path(href).parts:
            raise EvidenceAcquisitionError(f"unexpected SDK object-page link {href!r}")
        if entry.xml_name == "arrow":
            detail_unavailable[entry.xml_name] = (
                "AllCDXObjects links Arrow.htm, but the archived page returned 404."
            )
            continue
        pages.append(
            PageRequest(
                source_id_for_xml(entry.xml_name), f"{ORIGINAL_ROOT}/{href}", NEAREST_CAPTURE
            )
        )
    pages.append(PageRequest("sdk_object_id", OBJECT_ID_URL, NEAREST_CAPTURE))
    return pages, detail_unavailable


def read_inventory(pins: dict[str, PinRecord]) -> Inventory:
    inventory_bytes, inventory_source = fetch_page(
        PageRequest("sdk_objects", INVENTORY_URL, INDEX_CAPTURE), pins
    )
    inventory_candidate = import_bytes(inventory_bytes, "AllCDXObjects.htm")
    if inventory_candidate.scope != "inventory":
        raise EvidenceAcquisitionError("AllCDXObjects snapshot was not recognized as inventory")
    links = inventory_links(inventory_bytes)
    inventory_entries = [
        entry for entry in inventory_candidate.sdk_entries if entry.relation == "inventory"
    ]
    if len(inventory_entries) != 38:
        raise EvidenceAcquisitionError(
            f"expected 38 SDK inventory entries, found {len(inventory_entries)}"
        )

    pages, unavailable = _detail_pages(inventory_entries, links)
    snapshots = fetch_pages(pages, pins)
    sources = {"sdk_objects": inventory_source}
    sources.update({source_id: record for source_id, (_, record) in snapshots.items()})
    page_entries_by_tag: dict[str, list[SDKFact]] = defaultdict(list)
    page_subobjects_by_tag: dict[str, list[SDKFact]] = defaultdict(list)
    for entry in inventory_entries:
        if entry.xml_name is None or entry.xml_name in unavailable:
            continue
        raw, _ = snapshots[source_id_for_xml(entry.xml_name)]
        candidate = import_bytes(raw, entry.xml_name)
        for item in candidate.sdk_entries:
            if item.relation == "property" and item.owner_xml_name:
                page_entries_by_tag[item.owner_xml_name].append(entry_fact(item))
            elif item.relation == "subobject" and item.owner_xml_name:
                page_subobjects_by_tag[item.owner_xml_name].append(entry_fact(item))
    return Inventory(
        inventory_entries,
        page_entries_by_tag,
        page_subobjects_by_tag,
        sources,
        unavailable,
        parse_object_id_fact(snapshots["sdk_object_id"][0]),
    )
