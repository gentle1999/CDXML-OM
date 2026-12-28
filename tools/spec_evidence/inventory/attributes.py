"""Join DTD owner-attribute pairs to the SDK by exact name, keeping variants separate."""

from __future__ import annotations

from collections import defaultdict

from tools.schema_importer.candidate import CandidateDocument
from tools.spec_evidence.inventory.pages import Inventory
from tools.spec_evidence.records import (
    OwnerAttributePair,
    SDKFact,
    SDKMatch,
    SDKNameMatch,
    SDKOnlyProperty,
    source_id_for_xml,
    source_ref,
)


def _match(owner: str, item: SDKFact) -> SDKMatch:
    return {
        "cdx_id": item["cdx_id"],
        "cdx_constant": item["cdx_constant"],
        "sdk_type": item["sdk_type"],
        "value_text": item["value_text"],
        "source": source_ref(source_id_for_xml(owner), item["locator"]),
    }


def attribute_pairs(
    dtd_candidate: CandidateDocument, inventory: Inventory
) -> list[OwnerAttributePair]:
    owner_attribute_pairs: list[OwnerAttributePair] = []
    for element in dtd_candidate.dtd_elements:
        sdk_page_source = source_id_for_xml(element.xml_name)
        sdk_properties = inventory.properties.get(element.xml_name, [])
        properties_by_name: dict[str, list[SDKFact]] = defaultdict(list)
        for property_entry in sdk_properties:
            xml_name = property_entry.get("xml_name")
            if isinstance(xml_name, str):
                properties_by_name[xml_name].append(property_entry)
        for attribute in element.attributes:
            matches = properties_by_name.get(attribute.name, [])
            case_variant_matches = [
                item
                for property_name, entries in properties_by_name.items()
                if property_name.casefold() == attribute.name.casefold()
                and property_name != attribute.name
                for item in entries
            ]
            sdk_matches = [_match(element.xml_name, item) for item in matches]
            sdk_case_variant_matches: list[SDKNameMatch] = [
                {
                    "xml_name": str(item.get("xml_name")),
                    "cdx_id": item["cdx_id"],
                    "cdx_constant": item["cdx_constant"],
                    "sdk_type": item["sdk_type"],
                    "source": source_ref(sdk_page_source, str(item.get("locator"))),
                }
                for item in case_variant_matches
            ]
            owner_attribute_pairs.append(
                {
                    "owner_xml_name": element.xml_name,
                    "xml_name": attribute.name,
                    "dtd_type": attribute.declared_type,
                    "required": attribute.required,
                    "default_kind": attribute.default_kind,
                    "default_value": attribute.default_value,
                    "enum_values": list(attribute.enum_values),
                    "dtd_source": source_ref("revvity_dtd", attribute.locator),
                    "sdk_mapping_status": (
                        "matched"
                        if len(matches) == 1
                        else "ambiguous"
                        if matches
                        else "case_variant_only"
                        if sdk_case_variant_matches
                        else "no_exact_sdk_property_entry"
                    ),
                    "sdk_matches": sdk_matches,
                    "sdk_case_variant_matches": sdk_case_variant_matches,
                    "reference_target": None,
                }
            )

    return owner_attribute_pairs


def extra_attributes(
    dtd_attr_names: dict[str, set[str]], inventory: Inventory
) -> list[SDKOnlyProperty]:
    sdk_only_properties: dict[tuple[str, str], SDKOnlyProperty] = {}
    for owner, properties in inventory.properties.items():
        for sdk_fact in properties:
            xml_name = sdk_fact.get("xml_name")
            if not isinstance(xml_name, str) or xml_name in dtd_attr_names.get(owner, set()):
                continue
            dtd_case_matches = [
                candidate
                for candidate in dtd_attr_names.get(owner, set())
                if candidate.casefold() == xml_name.casefold()
            ]
            if xml_name == "(not used)":
                classification = "binary_property_not_used_as_xml_attribute"
            elif owner == "CDXML" and xml_name in {"fonttable", "colortable"}:
                classification = "property_encoded_xml_child_element"
            elif dtd_case_matches:
                classification = "case_variant_of_dtd_xml_attribute"
            else:
                classification = "sdk_documented_xml_attribute_not_in_pinned_dtd"
            sdk_pair_key = (owner, xml_name)
            fact = sdk_only_properties.setdefault(
                sdk_pair_key,
                {
                    "owner_xml_name": owner,
                    "xml_name": xml_name,
                    "classification": classification,
                    "sdk_facts": [],
                },
            )
            fact["sdk_facts"].append(_match(owner, sdk_fact))
    return list(sdk_only_properties.values())
