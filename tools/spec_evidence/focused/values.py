"""Source statements about value encodings, counted arrays and XML content."""

from __future__ import annotations

from tools.spec_evidence.records import source_ref


def scalar_facts() -> list[dict[str, object]]:
    return [
        {
            "id": "rotation_angle",
            "kind": "fixed_point_angle",
            "xml_name": "RotationAngle",
            "cdx_constant": "kCDXProp_RotationAngle",
            "cdx_property_id": 0x0205,
            "binary_type": "INT32",
            "encoding": "degrees multiplied by 65536",
            "absent_property_semantics": "zero degrees / not rotated",
            "source_refs": [
                source_ref(
                    "sdk_rotation_angle", "RotationAngle property description and absent clause"
                ),
                source_ref("sdk_page_t", "Text property table: RotationAngle / INT32"),
            ],
        },
        {
            "id": "cdx_date",
            "kind": "binary_datetime_no_xml_lexical_contract",
            "sdk_datatype": "CDXDate",
            "binary_encoding": {
                "length_bytes": 14,
                "components": ["year", "month", "day", "hour", "minute", "second", "milliseconds"],
                "component_type": "INT16",
                "timezone": "UTC",
            },
            "cdxml_lexical_format": None,
            "source_refs": [
                source_ref("sdk_date_and_time", "CDX Date and Time Data Type description"),
                source_ref(
                    "sdk_document", "Properties table: CreationDate / ModificationDate / CDXDate"
                ),
            ],
            "interpretation": (
                "Do not infer a CDXML date string parser from the binary 14-byte type page; "
                "the cited type page does not define a CDXML lexical form."
            ),
        },
    ]


def list_facts() -> list[dict[str, object]]:
    return [
        {
            "id": "attachments_array_with_counts",
            "kind": "typed_object_id_array",
            "owner_xml_name": "n",
            "xml_name": "Attachments",
            "cdx_constant": "kCDXProp_Node_Attachments",
            "cdx_property_id": 0x0432,
            "binary_type": "CDXObjectIDArrayWithCounts",
            "reference_target_xml_name": "n",
            "cdx_encoding": {
                "items": "UINT32 object IDs",
                "count_prefix": "UINT16 before the series of IDs",
            },
            "cdxml_encoding": {
                "same_as": "CDXObjectIDArray",
                "count_prefix": False,
                "example": "1 2 3 4",
            },
            "property_description": (
                "IDs of nodes which are multiply or variably attached to this node"
            ),
            "source_refs": [
                source_ref(
                    "sdk_node_attachments", "Node_Attachments property type and description"
                ),
                source_ref(
                    "sdk_object_id", "CDXObjectIDArrayWithCounts CDX and CDXML descriptions"
                ),
                source_ref(
                    "sdk_page_n", "Properties table: Attachments / CDXObjectIDArrayWithCounts"
                ),
            ],
        },
        {
            "id": "line_starts_counted_list",
            "kind": "typed_integer_list",
            "owner_xml_name": "t",
            "xml_name": "LineStarts",
            "cdx_constant": "kCDXProp_LineStarts",
            "cdx_property_id": 0x0704,
            "binary_type": "INT16ListWithCounts",
            "cdx_encoding": {
                "items": "UINT16 values",
                "count_prefix": "UINT16 before the series of values",
            },
            "cdxml_encoding": {"count_prefix": False, "example": "1 2 3 4"},
            "source_refs": [
                source_ref("sdk_page_t", "Properties table: LineStarts / INT16ListWithCounts"),
                source_ref("sdk_int16_list_with_counts", "INT16 List With Counts Data Type"),
            ],
        },
        {
            "id": "curve_point_arrays",
            "kind": "typed_numeric_point_arrays",
            "properties": [
                {
                    "owner_xml_name": "curve",
                    "xml_name": "CurvePoints",
                    "cdx_constant": "kCDXProp_Curve_Points",
                    "cdx_property_id": 0x0A23,
                    "binary_type": "CDXCurvePoints",
                    "dimensions": 2,
                    "cdx_count_prefix": "UINT16 point count",
                    "cdxml_example": "1 2 3 4",
                    "source_refs": [
                        source_ref("sdk_page_curve", "Properties table: CurvePoints"),
                        source_ref("sdk_curve_points", "CDX Curve Points Data Type"),
                    ],
                },
                {
                    "owner_xml_name": "curve",
                    "xml_name": "CurvePoints3D",
                    "cdx_constant": "kCDXProp_Curve_Points3D",
                    "cdx_property_id": 0x0A2E,
                    "binary_type": "CDXCurvePoints3D",
                    "dimensions": 3,
                    "cdx_count_prefix": "UINT16 point count",
                    "cdxml_example": "1 2 3 4 5 6",
                    "source_refs": [
                        source_ref(
                            "sdk_curve_points_3d_property", "Curve_Points3D property summary"
                        ),
                        source_ref("sdk_page_curve", "Properties table: CurvePoints3D"),
                        source_ref("sdk_curve_points_3d", "CDX Curve Points 3D Data Type"),
                    ],
                },
            ],
            "cdxml_count_prefix": False,
        },
        {
            "id": "element_generic_and_formula_lists",
            "kind": "typed_list_family",
            "datatypes": [
                {
                    "name": "CDXElementList",
                    "binary_item_type": "UINT16 atomic-number values",
                    "binary_count_prefix": "signed INT16 count; negative means NOT list",
                    "cdxml_not_prefix": "NOT",
                    "example": "NOT 9 17 35",
                    "source": source_ref("sdk_element_list", "CDX Element List Data Type"),
                },
                {
                    "name": "CDXGenericList",
                    "binary_item_type": "CDXString values",
                    "binary_count_prefix": "signed INT16 count; negative means NOT list",
                    "cdxml_not_prefix": "NOT",
                    "example": "NOT R X A",
                    "source": source_ref("sdk_generic_list", "CDX Generic List Data Type"),
                },
                {
                    "name": "CDXFormula",
                    "binary_encoding": None,
                    "meaning": "undefined; declared for future expansion",
                    "chem_draw_reads_or_writes": False,
                    "source": source_ref("sdk_formula", "CDX Formula Data Type statement"),
                },
            ],
            "source_refs": [
                source_ref("sdk_page_n", "Properties table: ElementList and GenericList"),
                source_ref("sdk_page_fragment", "Properties table: Formula"),
            ],
            "caution": (
                "Do not assign formula chemistry semantics or parse an undefined CDXFormula type."
            ),
        },
    ]


def content_facts() -> list[dict[str, object]]:
    return [
        {
            "id": "object_tag_value_by_tag_type",
            "kind": "context_dependent_binary_union",
            "owner_xml_name": "objecttag",
            "xml_name": "Value",
            "cdx_constant": "kCDXProp_ObjectTag_Value",
            "cdx_property_id": 0x0D05,
            "binary_type": "varies",
            "tag_type_cases": [
                {"value": 0, "xml_token": "Unknown", "binary_value_type": None},
                {"value": 1, "xml_token": "Double", "binary_value_type": "FLOAT64"},
                {"value": 2, "xml_token": "Long", "binary_value_type": "INT32"},
                {"value": 3, "xml_token": "String", "binary_value_type": "Unformatted"},
            ],
            "absent_tag_type_semantics": "Undefined",
            "absent_value_property_semantics": "zero",
            "empty_xml_value_semantics": None,
            "source_refs": [
                source_ref("sdk_object_tag_type", "ObjectTag_Type enumeration and absent clause"),
                source_ref(
                    "sdk_object_tag_value",
                    "ObjectTag_Value type-dependent description and absent clause",
                ),
                source_ref("sdk_unformatted", "CDX Unformatted Data Type XML representation"),
                source_ref("sdk_page_objecttag", "ObjectTag properties table"),
            ],
            "caution": (
                "The source specifies omission semantics for the property, not the meaning of "
                "an explicitly present empty Value attribute. Do not hex-decode arbitrary "
                "printable unformatted values based only on byte-oriented cases."
            ),
        },
        {
            "id": "spectrum_data_is_pcdata",
            "kind": "cdx_property_to_xml_character_data",
            "owner_xml_name": "spectrum",
            "cdx_constant": "kCDXProp_Spectrum_DataPoint",
            "cdx_property_id": 0x0A86,
            "binary_type": "FLOAT64 array",
            "sdk_property_page_xml_name": "temp_SpectrumDataPoint",
            "literal_xml_attribute_or_element_name": False,
            "cdxml_representation": "data stored directly within spectrum object as #PCDATA",
            "properties_page_says_used_explicitly_only_for_cdx": True,
            "source_refs": [
                source_ref("sdk_spectrum_data_point", "Spectrum_DataPoint property description"),
                source_ref("sdk_page_spectrum", "Properties table: DataPoint shown as not used"),
            ],
        },
        {
            "id": "spectrum_y_low_compatibility",
            "kind": "documented_nonimplemented_compatibility_property",
            "owner_xml_name": "spectrum",
            "xml_name": "YLow",
            "cdx_constant": "kCDXProp_Spectrum_YLow",
            "cdx_property_id": 0x0A88,
            "binary_type": "FLOAT64",
            "first_written_read": False,
            "chem_draw_reads_or_writes": False,
            "description_context": "defined for future compatibility; omission has no consequence",
            "source_refs": [
                source_ref("sdk_spectrum_y_low", "Spectrum_YLow absent clause"),
                source_ref("sdk_page_spectrum", "Properties table: YLow"),
            ],
        },
        {
            "id": "xml_child_table_properties",
            "kind": "cdx_property_saved_as_cdxml_child_object",
            "properties": [
                {
                    "xml_tag": "fonttable",
                    "cdx_constant": "kCDXProp_FontTable",
                    "cdx_property_id": 0x0100,
                    "cdx_type": "CDXFontTable",
                    "cdxml_saved_as": "Font Table object",
                    "source": source_ref(
                        "sdk_font_table_property", "FontTable property CDX/CDXML distinction"
                    ),
                },
                {
                    "xml_tag": "colortable",
                    "cdx_constant": "kCDXProp_ColorTable",
                    "cdx_property_id": 0x0300,
                    "cdx_type": "CDXColorTable",
                    "cdxml_saved_as": "Color Table object",
                    "source": source_ref(
                        "sdk_color_table_property", "ColorTable property CDX/CDXML distinction"
                    ),
                },
            ],
            "xml_only_inventory_names": ["color", "font", "s"],
            "inventory_source": source_ref(
                "sdk_objects", "AllCDXObjects rows for fonttable/colortable/color/font/s"
            ),
            "document_source": source_ref("sdk_document", "Document subobject table"),
        },
    ]
