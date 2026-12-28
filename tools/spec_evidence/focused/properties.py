"""Source statements about bond order, font formats and 3D coordinates."""

from __future__ import annotations

from tools.schema_importer.candidate import (
    CandidateDocument,
    DTDAttributeCandidate,
    SDKEntryCandidate,
)
from tools.spec_evidence.records import EvidenceAcquisitionError, source_ref


def bond_facts(
    bond_order: DTDAttributeCandidate, bond_rows: list[dict[str, str | None]]
) -> list[dict[str, object]]:
    return [
        {
            "id": "bond_order_bit_values",
            "kind": "documented_xml_values_and_binary_bitmask",
            "owner_xml_names": ["b"],
            "xml_name": "Order",
            "cdx_constant": "kCDXProp_Bond_Order",
            "cdx_property_id": 0x0600,
            "binary_type": "INT16",
            "source_values": bond_rows,
            "source_statement": {
                "values_may_be_combined": True,
                "absent_property_semantics": "single bond",
                "unspecified_binary_value": "0xFFFF",
                "unspecified_binary_value_xml_representation": "omitted entirely",
                "chem_draw_documentation": (
                    "Ionic, hydrogen, and three-center bonds are documented as defined "
                    "for future compatibility, not currently supported by ChemDraw."
                ),
                "chem_draw_runtime_tested_here": False,
            },
            "pinned_dtd": {
                "declared_type": bond_order.declared_type,
                "required": bond_order.required,
                "default_kind": bond_order.default_kind,
                "default_value": bond_order.default_value,
                "enum_values": list(bond_order.enum_values),
            },
            "interpretation": (
                "Keep the SDK's bit-encoded binary values and CDXML Name tokens distinct; "
                "this is not an ordinal enum. The pinned DTD declares Order as CDATA."
            ),
            "source_refs": [
                source_ref("sdk_bond_order", "Bond_Order property value table and description"),
                source_ref("revvity_dtd", bond_order.locator),
                source_ref("sdk_page_b", "Properties table: Order / kCDXProp_Bond_Order / INT16"),
            ],
        },
    ]


def font_facts(font_charset: DTDAttributeCandidate) -> list[dict[str, object]]:
    return [
        {
            "id": "font_size_encodings",
            "kind": "separate_default_size_and_text_style_run_evidence",
            "properties": [
                {
                    "xml_name": "LabelSize",
                    "cdx_constant": "kCDXProp_LabelStyleSize",
                    "cdx_property_id": 0x081C,
                    "binary_type": "INT16",
                    "source": source_ref("sdk_label_style_size", "LabelStyleSize property summary"),
                },
                {
                    "xml_name": "CaptionSize",
                    "cdx_constant": "kCDXProp_CaptionStyleSize",
                    "cdx_property_id": 0x081D,
                    "binary_type": "INT16",
                    "source": source_ref(
                        "sdk_caption_style_size", "CaptionStyleSize property summary"
                    ),
                },
            ],
            "text_style_run": {
                "xml_element": "s",
                "xml_attribute": "size",
                "example_point_size": 12,
                "cdx_string_font_size_type": "UINT16",
                "cdx_string_font_size_unit": "twentieths of a point",
                "minimum_binary_resolution_points": 0.05,
                "source": source_ref("sdk_cdx_string", "CDXString Font style run and examples"),
            },
            "scope_note": (
                "The captured LabelSize/CaptionSize property pages state binary INT16 and "
                "that these properties are font-size defaults. The CDXString source defines "
                "20ths-of-a-point units for font style runs. It does not explicitly state "
                "that the separate LabelSize/CaptionSize property values use that same scale."
            ),
            "source_refs": [
                source_ref("sdk_label_style_size", "LabelStyleSize summary and description"),
                source_ref("sdk_caption_style_size", "CaptionStyleSize summary and description"),
                source_ref("sdk_cdx_string", "CDXString XML examples and Font style run table"),
            ],
        },
        {
            "id": "font_table_charset_encodings",
            "kind": "xml_lexical_value_vs_binary_integer",
            "xml_property": {
                "owner_xml_name": "font",
                "xml_name": "charset",
                "dtd_declared_type": font_charset.declared_type,
                "example_value": "iso-8859-1",
                "source": source_ref("revvity_dtd", "<!ATTLIST font charset CDATA #IMPLIED>"),
            },
            "binary_encoding": {
                "datatype": "CDXFontTable",
                "component_type": "UINT16",
                "component_meaning": "character set of this font",
            },
            "source_refs": [
                source_ref(
                    "sdk_cdx_font_table",
                    "CDXFontTable charset field and CDXML fonttable example",
                ),
                source_ref("revvity_dtd", "<!ATTLIST font charset CDATA #IMPLIED>"),
            ],
            "scope_note": (
                "The binary font-table structure stores a UINT16 character-set code, while "
                "the SDK's CDXML example uses the lexical token 'iso-8859-1'. Preserve the "
                "XML attribute as text; the source does not provide an XML-to-binary code map."
            ),
        },
    ]


def geometry_facts(
    dtd_candidate: CandidateDocument, geometry_entries: tuple[SDKEntryCandidate, ...]
) -> list[dict[str, object]]:
    geometry_constants = {
        "kCDXProp_3DCenter",
        "kCDXProp_3DMajorAxisEnd",
        "kCDXProp_3DMinorAxisEnd",
    }
    geometry_rows = {
        entry.cdx_constant: entry
        for entry in geometry_entries
        if entry.cdx_constant in geometry_constants
    }
    if set(geometry_rows) != geometry_constants:
        raise EvidenceAcquisitionError("geometry property table lacks one of the expected 3D rows")
    geometry_attributes = {
        name: [
            (element, attribute)
            for element in dtd_candidate.dtd_elements
            for attribute in element.attributes
            if attribute.name == name
        ]
        for name in ("Center3D", "MajorAxisEnd3D", "MinorAxisEnd3D")
    }
    return [
        {
            "id": "point3d_lexical_contract",
            "kind": "xml_point3d_numeric_triple",
            "sdk_datatype": "CDXPoint3D",
            "cdxml_component_order": ["x", "y", "z"],
            "cdxml_components": "three numeric coordinate values",
            "coordinate_unit": "points",
            "decimal_values_allowed": True,
            "example": "72 144 216",
            "source_refs": [
                source_ref("sdk_coordinates", "CDXPoint3D section and three-component example"),
            ],
            "source_caveat": (
                "The page's CDXPoint3D paragraph calls the XML form CDXPoint2D in one sentence, "
                "but immediately gives three x/y/z values. The three-value lexical example is "
                "recorded without relying on that apparent copy error."
            ),
        },
        {
            "id": "axis_point3d_property_name_reconciliation",
            "kind": "unresolved_sdk_property_name_mismatch",
            "sdk_property_rows": [
                {
                    "cdx_constant": constant,
                    "cdx_id": geometry_rows[constant].cdx_id,
                    "sdk_xml_name": geometry_rows[constant].xml_name,
                    "sdk_type": geometry_rows[constant].type_name,
                    "locator": geometry_rows[constant].locator,
                }
                for constant in (
                    "kCDXProp_3DCenter",
                    "kCDXProp_3DMajorAxisEnd",
                    "kCDXProp_3DMinorAxisEnd",
                )
            ],
            "dtd_attributes": [
                {
                    "xml_name": name,
                    "owners": [element.xml_name for element, _ in attributes],
                    "declared_type": attributes[0][1].declared_type if attributes else None,
                    "source_refs": [
                        source_ref("revvity_dtd", attribute.locator) for _, attribute in attributes
                    ],
                }
                for name, attributes in geometry_attributes.items()
            ],
            "resolution": None,
            "scope_note": (
                "The global SDK property table types all three records as CDXPoint3D, but gives "
                "all three the CDXML Name Center3D and lists no owning XML object. DTD Center3D "
                "has an exact lexical-name match; MajorAxisEnd3D and MinorAxisEnd3D do not. "
                "Do not infer owner-to-CDX-ID associations or silently correct the SDK name."
            ),
            "source_refs": [
                source_ref(
                    "sdk_geometry_properties", "Properties table: rows for the three 3D properties"
                ),
                source_ref("sdk_coordinates", "CDXPoint3D section and three-component example"),
            ],
        },
    ]
