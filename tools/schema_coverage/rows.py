"""Match pinned feature definitions to generated models, codecs and independent tests."""

from __future__ import annotations

from dataclasses import asdict

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated._metadata.types import PropertyMetadata
from cdxml_om._generated.schema_registry import OBJECT_BY_XML_TAG
from cdxml_om.core.codecs import supports_property_codec
from cdxml_om.core.fields import FieldDescriptor
from cdxml_om.core.models import CDXMLElement
from tools.schema_importer.candidate import (
    ContentModelCandidate,
    DTDAttributeCandidate,
    DTDElementCandidate,
)

from .cases import Case, SDKCase
from .catalog import FeatureCatalog
from .operations import assess_case, element_operations, outcome_state, property_operations

Row = dict[str, object]
_SPEC_IDS = {obj.xml_tag: key for key, obj in OBJECT_METADATA.items()}


def _empty_case(case_id: str | None = None) -> Case:
    return Case(case_id=case_id, pytest_nodeid=None, assertions=(), chemdraw_evidence=())


def _contains_pcdata(model: ContentModelCandidate | None) -> bool:
    return model is not None and (
        model.kind == "pcdata" or any(_contains_pcdata(child) for child in model.children)
    )


def _typed(model: type[CDXMLElement], prop_id: str, prop: PropertyMetadata) -> bool:
    descriptor = getattr(model, prop.name, None)
    return isinstance(descriptor, FieldDescriptor) and descriptor.property_id == prop_id


def _element(element: DTDElementCandidate, case: Case, outcomes: dict[str, str]) -> Row:
    tag = element.xml_name
    model = OBJECT_BY_XML_TAG.get(tag)
    spec_id = _SPEC_IDS.get(tag) if model is not None else None
    if tag == "CDXML" and model is None:
        mapping = "document-root-facade"
    elif spec_id is not None:
        mapping = "generated-model"
    else:
        mapping = "unmapped"
    return {
        "xml_name": tag,
        "known": True,
        "canonical_object_known": spec_id is not None,
        "canonical_object_id": spec_id,
        "implemented": mapping != "unmapped",
        "typed": spec_id is not None and getattr(model, "__spec_id__", None) == spec_id,
        "mapping": mapping,
        "dtd_declaration_type": element.declaration_type,
        "dtd_children": list(element.children),
        "dtd_content_model": asdict(element.content_model)
        if element.content_model is not None
        else None,
        "operation_applicability": {
            "element_create_remove": "not_applicable_document_root"
            if tag == "CDXML"
            else "required",
        },
        "chemdraw_evidence": list(case["chemdraw_evidence"]),
        **assess_case(
            case, element_operations(tag, case), outcomes, required=("dispatch", "mutation")
        ),
    }


def _property(tag: str, name: str) -> Row:
    model = OBJECT_BY_XML_TAG.get(tag)
    spec_id = _SPEC_IDS.get(tag)
    prop_id: str | None = None
    prop: PropertyMetadata | None = None
    typed = False
    if model is not None and spec_id is not None:
        matches = [
            (key, item)
            for key, item in OBJECT_METADATA[spec_id].properties.items()
            if (item.xml_name == name or name in item.xml_aliases) and spec_id in item.owners
        ]
        if len(matches) == 1:
            prop_id, prop = matches[0]
            typed = _typed(model, prop_id, prop)
    return {
        "owner_xml_name": tag,
        "xml_name": name,
        "known": True,
        "canonical_property_known": prop_id is not None,
        "canonical_property_id": prop_id,
        "implemented": typed
        and prop_id is not None
        and prop is not None
        and prop.storage == "attribute"
        and supports_property_codec(prop_id),
        "typed": typed,
        "runtime_codec": ("enum" if prop.enum is not None else prop.codec)
        if prop is not None
        else None,
    }


def _attribute(
    tag: str,
    attr: DTDAttributeCandidate,
    case: Case,
    outcomes: dict[str, str],
) -> Row:
    return {
        **_property(tag, attr.name),
        "dtd_type": attr.declared_type,
        "dtd_required": attr.required,
        "dtd_default_kind": attr.default_kind,
        "dtd_default_value": attr.default_value,
        "dtd_enum_values": list(attr.enum_values),
        "chemdraw_evidence": list(case["chemdraw_evidence"]),
        **assess_case(case, property_operations(case, "attribute"), outcomes),
    }


def _character(
    element: DTDElementCandidate,
    case: Case,
    outcomes: dict[str, str],
) -> Row:
    tag = element.xml_name
    spec_id, model = _SPEC_IDS.get(tag), OBJECT_BY_XML_TAG.get(tag)
    prop_id: str | None = None
    typed = False
    if spec_id is not None and model is not None:
        matches = [
            (key, item)
            for key, item in OBJECT_METADATA[spec_id].properties.items()
            if item.storage == "text" and spec_id in item.owners
        ]
        if len(matches) == 1:
            prop_id, prop = matches[0]
            typed = _typed(model, prop_id, prop)
    return {
        "xml_name": tag,
        "known": True,
        "canonical_text_storage_known": prop_id is not None,
        "canonical_property_id": prop_id,
        "implemented": typed and prop_id is not None and supports_property_codec(prop_id),
        "typed": typed,
        "dtd_content_model": asdict(element.content_model)
        if element.content_model is not None
        else None,
        "chemdraw_evidence": list(case["chemdraw_evidence"]),
        **assess_case(case, property_operations(case, "character"), outcomes),
    }


def sdk_row(tag: str, name: str, case: SDKCase, outcomes: dict[str, str]) -> Row:
    """The raw preservation test cannot give credit to a typed operation, or vice versa."""
    raw_id = case["raw_pytest_nodeid"]
    raw = outcome_state((raw_id,), outcomes)
    return {
        **_property(tag, name),
        **assess_case(case, property_operations(case, "sdk"), outcomes),
        "raw_preservation_nodeid": raw_id,
        "raw_preservation_tested": raw["passed"],
        "raw_preservation_test": raw,
    }


def feature_rows(
    elements: tuple[DTDElementCandidate, ...],
    catalog: FeatureCatalog,
    outcomes: dict[str, str],
) -> dict[str, list[Row]]:
    element_rows: list[Row] = []
    attributes: list[Row] = []
    characters: list[Row] = []
    for element in elements:
        tag = element.xml_name
        element_rows.append(_element(element, catalog.elements.get(tag) or _empty_case(), outcomes))
        for attr in element.attributes:
            case = catalog.attributes.get((tag, attr.name)) or _empty_case()
            attributes.append(_attribute(tag, attr, case, outcomes))
        if _contains_pcdata(element.content_model):
            case = catalog.characters.get(tag) or _empty_case(f"feature-character:{tag}")
            characters.append(_character(element, case, outcomes))
    return {
        "elements": element_rows,
        "owner_attribute_pairs": attributes,
        "character_data": characters,
        "sdk_extension_pairs": [
            sdk_row(tag, name, case, outcomes)
            for (tag, name), case in sorted(catalog.extensions.items())
        ],
    }
