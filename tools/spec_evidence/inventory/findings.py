"""Retain source-specific ID semantics and unresolved SDK/DTD discrepancies."""

from __future__ import annotations

from tools.schema_importer.candidate import CandidateDocument
from tools.spec_evidence.inventory.pages import Inventory
from tools.spec_evidence.records import CDXObjectIDFact, SDKFact, source_ref


def id_semantics(
    node_id: SDKFact, object_id_fact: CDXObjectIDFact, root_attributes: set[str]
) -> dict[str, object]:
    return {
        "xml_root": {
            "xml_name": "CDXML",
            "cdx_object_id": 32768,
            "cdx_constant": "kCDXObj_Document",
            "dtd_declares_id_attribute": "id" in root_attributes,
            "source": source_ref("sdk_objects", "inventory:CDXML"),
        },
        "generic_object_id": {
            **object_id_fact,
            "source": source_ref("sdk_object_id", object_id_fact["locator"]),
        },
        "historical_object_id_property": {
            "owner_xml_name": "n",
            "xml_name": "id",
            "sdk_type": node_id.get("sdk_type"),
            "binary_type_value_text": node_id.get("value_text"),
            "source": source_ref("sdk_page_n", str(node_id.get("locator"))),
        },
        "interpretation": (
            "Preserve the object-page id property type and generic CDXObjectID reference "
            "type as separate source claims; the sources do not explain whether their "
            "UINT16/UINT32 difference is historical object-ID storage versus reference width."
        ),
    }


def schema_anomalies(
    dtd_candidate: CandidateDocument, inventory: Inventory
) -> list[dict[str, object]]:
    dtd_elements = {element.xml_name for element in dtd_candidate.dtd_elements}
    undeclared_child_refs = [
        {"owner_xml_name": element.xml_name, "child_xml_name": child}
        for element in dtd_candidate.dtd_elements
        for child in element.children
        if child not in dtd_elements
    ]
    return [
        {
            "id": "altgroup_undeclared_bracket_child",
            "status": "unresolved_source_anomaly",
            "owner_xml_name": "altgroup",
            "child_xml_name": "bracket",
            "dtd_content_model": (
                "<!ELEMENT altgroup (objecttag | annotation | t | fragment | "
                "group | graphic | bracket)+>"
            ),
            "dtd_child_declaration_present": False,
            "dtd_source": source_ref(
                "revvity_dtd", "line 410: <!ELEMENT altgroup (... | bracket)+>"
            ),
            "sdk_subobject_evidence": inventory.subobjects.get("altgroup", []),
            "other_undeclared_child_references": [
                item
                for item in undeclared_child_refs
                if item != {"owner_xml_name": "altgroup", "child_xml_name": "bracket"}
            ],
            "resolution": None,
        },
        {
            "id": "curve_closed_spacing_duplicate_cdx_id",
            "status": "unresolved_source_anomaly",
            "owner_xml_name": "curve",
            "claims": [
                {
                    "xml_name": "Closed",
                    "cdx_id": 2616,
                    "cdx_constant": "kCDXProp_Closed",
                    "sdk_type": "CDXBoolean",
                    "locator": "Properties table: row 56",
                },
                {
                    "xml_name": "CurveSpacing",
                    "cdx_id": 2616,
                    "cdx_constant": "kCDXProp_Curve_Spacing",
                    "sdk_type": "UINT16",
                    "locator": "Properties table: row 59",
                },
            ],
            "source": source_ref(
                "sdk_page_curve",
                "Properties table: rows 56 and 59 both report 0x0A38",
            ),
            "cross_check": {
                "source_url": (
                    "http://www.cambridgesoft.com/services/documentation/sdk/"
                    "chemdraw/cdx/TableOfProperties.htm"
                ),
                "result": "same_duplicate_assignments",
                "independent_source": False,
                "note": (
                    "The archived global property table repeats both assignments; "
                    "it is part of the same SDK source family, not independent "
                    "confirmation. The linked detailed property pages were unavailable."
                ),
            },
            "resolution": None,
        },
    ]


def contradictions(node_id: SDKFact, object_id_fact: CDXObjectIDFact) -> list[dict[str, object]]:
    return [
        {
            "id": "object_id_width_context",
            "status": "unresolved_contextual_difference",
            "claims": [
                {
                    "claim": "Node object page lists XML id as UINT16",
                    "source": source_ref("sdk_page_n", str(node_id.get("locator"))),
                },
                {
                    "claim": "Generic CDXObjectID datatype is UINT32",
                    "source": source_ref("sdk_object_id", object_id_fact["locator"]),
                },
                {
                    "claim": "DTD id values are CDATA XML attributes, with no id on CDXML root",
                    "source": source_ref(
                        "revvity_dtd", "id attributes across element declarations"
                    ),
                },
            ],
            "resolution": None,
        },
        {
            "id": "inventory_namespace_collision",
            "status": "resolved_by_namespace_evidence",
            "claims": [
                {
                    "claim": (
                        "colortable and fonttable carry kCDXProp constants, not object constants"
                    ),
                    "source": source_ref("sdk_objects", "inventory rows: colortable/fonttable"),
                },
                {
                    "claim": (
                        "color, font, and s inventory entries have no CDX constant or numeric ID"
                    ),
                    "source": source_ref("sdk_objects", "inventory rows: color/font/s"),
                },
            ],
            "resolution": (
                "Keep object, property, and XML-only namespaces distinct; these rows do not "
                "supply binary object IDs for the XML tags."
            ),
        },
    ]
