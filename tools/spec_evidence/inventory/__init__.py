"""Assemble a factual catalog for the complete pinned DTD and SDK inventory."""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from tools.schema_importer.candidate import CandidateDocument
from tools.schema_importer.common import PROJECT_ROOT
from tools.schema_importer.dtd_importer import import_dtd
from tools.spec_evidence.archive import INDEX_CAPTURE, NEAREST_CAPTURE
from tools.spec_evidence.inventory.attributes import attribute_pairs, extra_attributes
from tools.spec_evidence.inventory.findings import contradictions, id_semantics, schema_anomalies
from tools.spec_evidence.inventory.pages import Inventory, read_inventory
from tools.spec_evidence.records import (
    DTD_PATH,
    EvidenceAcquisitionError,
    OwnerAttributePair,
    PinRecord,
    SourceRecord,
    source_id_for_xml,
    utc_now,
)


def _elements(dtd_candidate: CandidateDocument, inventory: Inventory) -> list[dict[str, object]]:
    parents_by_tag: dict[str, list[str]] = defaultdict(list)
    for parent in dtd_candidate.dtd_elements:
        for child in parent.children:
            parents_by_tag[child].append(parent.xml_name)
    sdk_by_tag = {
        entry.xml_name: entry for entry in inventory.entries if entry.xml_name is not None
    }
    elements: list[dict[str, object]] = []
    for element in dtd_candidate.dtd_elements:
        sdk_entry = sdk_by_tag.get(element.xml_name)
        if sdk_entry is None:
            mapping: dict[str, object] | None = None
        else:
            detail_id = source_id_for_xml(element.xml_name)
            mapping = {
                "namespace": sdk_entry.namespace,
                "display_name": sdk_entry.display_name,
                "cdx_id": sdk_entry.cdx_id,
                "cdx_constant": sdk_entry.cdx_constant,
                "inventory_locator": sdk_entry.locator,
                "inventory_source_id": "sdk_objects",
                "detail_source_id": detail_id if detail_id in inventory.sources else None,
                "detail_status": inventory.unavailable.get(element.xml_name, "captured"),
            }
        elements.append(
            {
                "xml_name": element.xml_name,
                "declaration": element.locator,
                "dtd_children": list(element.children),
                "dtd_parent_xml_names": parents_by_tag.get(element.xml_name, []),
                "attributes": len(element.attributes),
                "sdk_mapping": mapping,
                "sdk_subobject_evidence": inventory.subobjects.get(element.xml_name, []),
            }
        )

    return elements


def _baseline(
    dtd_candidate: CandidateDocument,
    inventory: Inventory,
    owner_attribute_pairs: list[OwnerAttributePair],
) -> dict[str, object]:
    inventory_entries = inventory.entries
    namespace_counts = Counter(entry.namespace for entry in inventory_entries)
    dtd_type_counts = Counter(
        attribute.declared_type
        for element in dtd_candidate.dtd_elements
        for attribute in element.attributes
    )
    sdk_type_counts = Counter(
        str(match["sdk_type"])
        for pair in owner_attribute_pairs
        for match in pair["sdk_matches"]
        if match["sdk_type"] is not None
    )
    return {
        "dtd_source_id": "revvity_dtd",
        "dtd_sha256": dtd_candidate.source.sha256,
        "dtd_element_count": len(dtd_candidate.dtd_elements),
        "nonroot_element_count": len(dtd_candidate.dtd_elements) - 1,
        "owner_attribute_pair_count": len(owner_attribute_pairs),
        "dtd_attribute_type_counts": dict(sorted(dtd_type_counts.items())),
        "sdk_inventory_count": len(inventory_entries),
        "sdk_inventory_namespace_counts": dict(sorted(namespace_counts.items())),
        "matched_sdk_owner_attribute_pair_count": sum(
            pair["sdk_mapping_status"] == "matched" for pair in owner_attribute_pairs
        ),
        "sdk_type_counts_for_exact_matches": dict(sorted(sdk_type_counts.items())),
    }


def _sources(dtd_path: Path, dtd_sha256: str, inventory: Inventory) -> list[SourceRecord]:
    source_records: list[SourceRecord] = [
        {
            "id": "revvity_dtd",
            "original_url": "https://static.chemistry.revvitycloud.com/cdxml/CDXML.dtd",
            "snapshot_url": None,
            "captured_at": None,
            "retrieved_at": "2026-10-04",
            "sha256": dtd_sha256,
            "bytes": dtd_path.stat().st_size,
            "snapshot_kind": "checked-in primary DTD snapshot; internal header revision 48",
            "redistribution": "source is checked in at schema/sources/revvity-CDXML.dtd",
        }
    ]
    source_records.extend(inventory.sources.values())
    return source_records


def build_evidence(pins: dict[str, PinRecord] | None = None) -> dict[str, object]:
    pin_registry = pins or {}
    retrieved_at = utc_now()
    dtd_path = PROJECT_ROOT / DTD_PATH
    dtd_candidate = import_dtd(str(dtd_path))

    inventory = read_inventory(pin_registry)
    elements = _elements(dtd_candidate, inventory)
    owner_attribute_pairs = attribute_pairs(dtd_candidate, inventory)
    dtd_elements = {element.xml_name: element for element in dtd_candidate.dtd_elements}
    dtd_attr_names: dict[str, set[str]] = {
        name: {attribute.name for attribute in element.attributes}
        for name, element in dtd_elements.items()
    }
    sdk_only_properties = extra_attributes(dtd_attr_names, inventory)
    sdk_inventory_names = {
        entry.xml_name for entry in inventory.entries if entry.xml_name is not None
    }
    dtd_names = set(dtd_elements)
    root_attributes = dtd_attr_names.get("CDXML", set())
    node_id_rows = inventory.properties.get("n", [])
    node_id = next((item for item in node_id_rows if item.get("xml_name") == "id"), None)
    if node_id is None:
        raise EvidenceAcquisitionError("Node SDK page lacks its historical id property row")
    if len(owner_attribute_pairs) != 762:
        raise EvidenceAcquisitionError("expected 762 DTD owner/attribute pairs")
    if len(elements) != 53:
        raise EvidenceAcquisitionError("expected 53 DTD elements including CDXML root")
    if "CDXML" not in sdk_inventory_names or "id" in root_attributes:
        raise EvidenceAcquisitionError("CDXML root inventory/id assertion failed")
    return {
        "format": "cdxml-om-spec-evidence",
        "format_version": 1,
        "generated_at": retrieved_at,
        "retrieval": {
            "method": "explicit development acquisition against Internet Archive Mementos",
            "archive_timestamp_request": NEAREST_CAPTURE,
            "sdk_index_timestamp": INDEX_CAPTURE,
            "raw_html_policy": (
                "raw SDK HTML is hashed and parsed in memory, not copied to the repository"
            ),
            "parser": (
                "tools.schema_importer.sdk_importer.import_sdk_html; "
                "HTML-only recovery diagnostics retained"
            ),
        },
        "sources": _sources(dtd_path, dtd_candidate.source.sha256, inventory),
        "baseline": _baseline(dtd_candidate, inventory, owner_attribute_pairs),
        "id_semantics": id_semantics(node_id, inventory.object_id, root_attributes),
        "elements": elements,
        "owner_attribute_pairs": owner_attribute_pairs,
        "sdk_only_properties": sdk_only_properties,
        "sdk_only_property_classification_counts": dict(
            sorted(Counter(item["classification"] for item in sdk_only_properties).items())
        ),
        "sdk_only_inventory_elements": sorted(sdk_inventory_names - dtd_names),
        "dtd_elements_without_sdk_inventory": sorted(dtd_names - sdk_inventory_names),
        "schema_anomalies": schema_anomalies(dtd_candidate, inventory),
        "contradictions": contradictions(node_id, inventory.object_id),
        "limitations": [
            "A missing exact SDK row is not proof that an XML feature is invalid or unsupported.",
            (
                "SDK page properties are joined only by exact owner XML name and exact "
                "CDXML Name; no alias or semantic type is inferred."
            ),
            (
                "reference_target remains null unless an explicit type or direct statement "
                "supplies it; targets are not inferred from attribute names."
            ),
            "SDK enum ordinals are not synthesized from DTD lexical enumeration tokens.",
        ],
    }
