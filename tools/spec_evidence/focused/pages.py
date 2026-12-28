"""The archived page and required source markers for each focused property."""

from __future__ import annotations

from dataclasses import dataclass

from tools.spec_evidence.archive import ORIGINAL_ROOT, PageRequest, fetch_pages
from tools.spec_evidence.parsing import focused_page_text
from tools.spec_evidence.records import EvidenceAcquisitionError, PinRecord, Snapshot


@dataclass(frozen=True, slots=True)
class SourcePage:
    id: str
    path: str
    capture: str
    markers: tuple[str, ...]


PAGES = (
    SourcePage(
        "sdk_bond_order",
        "properties/Bond_Order.htm",
        "20160913174134",
        ("0xFFFF", "Unspecified order", "treated as a single bond"),
    ),
    SourcePage(
        "sdk_label_style_size",
        "properties/LabelStyleSize.htm",
        "20190326232657",
        ("LabelSize", "kCDXProp_LabelStyleSize", "INT16"),
    ),
    SourcePage(
        "sdk_caption_style_size",
        "properties/CaptionStyleSize.htm",
        "20190326232725",
        ("CaptionSize", "kCDXProp_CaptionStyleSize", "INT16"),
    ),
    SourcePage(
        "sdk_rotation_angle",
        "properties/RotationAngle.htm",
        "20190121160337",
        ("degrees * 65536", "zero degrees"),
    ),
    SourcePage(
        "sdk_date_and_time",
        "DataType/DateAndTime.htm",
        "20100503174608",
        ("14 byte structure", "7 INT16", "UTC"),
    ),
    SourcePage(
        "sdk_int16_list_with_counts",
        "DataType/INT16ListWithCounts.htm",
        "20100503142223",
        ("series of", "total number of values", "CDXML"),
    ),
    SourcePage(
        "sdk_generic_list",
        "DataType/CDXGenericList.htm",
        "20100503174307",
        ("CDXString", "NOT", "CDXML"),
    ),
    SourcePage(
        "sdk_element_list",
        "DataType/CDXElementList.htm",
        "20100503174256",
        ("UINT16", "NOT", "CDXML"),
    ),
    SourcePage(
        "sdk_formula",
        "DataType/CDXFormula.htm",
        "20100503174558",
        ("undefined", "neither reads nor writes"),
    ),
    SourcePage(
        "sdk_curve_points",
        "DataType/CDXCurvePoints.htm",
        "20100503174245",
        ("CDXPoint", "UINT16", "CDXML"),
    ),
    SourcePage(
        "sdk_curve_points_3d",
        "DataType/CDXCurvePoints3D.htm",
        "20100503174250",
        ("CDXPoint3D", "UINT16", "CDXML"),
    ),
    SourcePage(
        "sdk_curve_points_3d_property",
        "properties/Curve_Points3D.htm",
        "20190326230613",
        ("CurvePoints3D", "kCDXProp_Curve_Points3D", "CDXCurvePoints3D"),
    ),
    SourcePage(
        "sdk_node_attachments",
        "properties/Node_Attachments.htm",
        "20190327221555",
        (
            "Attachments",
            "kCDXProp_Node_Attachments",
            "CDXObjectIDArrayWithCounts",
            "list of IDs of the nodes",
        ),
    ),
    SourcePage(
        "sdk_object_tag_value",
        "properties/ObjectTag_Value.htm",
        "20190326232119",
        ("varies", "INT32", "FLOAT64", "unformatted string", "zero"),
    ),
    SourcePage(
        "sdk_object_tag_type",
        "properties/ObjectTag_Type.htm",
        "20190327000022",
        ("Unknown", "Double", "Long", "String", "Undefined"),
    ),
    SourcePage(
        "sdk_unformatted",
        "DataType/Unformatted.htm",
        "20100503174312",
        ("sequence of bytes", "hex-encoded"),
    ),
    SourcePage(
        "sdk_spectrum_data_point",
        "properties/Spectrum_DataPoint.htm",
        "20160913174112",
        ("temp_SpectrumDataPoint", "FLOAT64", "#PCDATA"),
    ),
    SourcePage(
        "sdk_spectrum_y_low",
        "properties/Spectrum_YLow.htm",
        "20160912170237",
        ("YLow", "not read", "future compatibility"),
    ),
    SourcePage(
        "sdk_cdx_string",
        "DataType/CDXString.htm",
        "20100502023322",
        ("20ths of a point", '<s font="3" size="12"'),
    ),
    SourcePage(
        "sdk_cdx_font_table",
        "DataType/CDXFontTable.htm",
        "20100503174301",
        ("character set of this font", "UINT16", 'charset="iso-8859-1"'),
    ),
    SourcePage(
        "sdk_font_table_property",
        "properties/FontTable.htm",
        "20160911223857",
        ("kCDXProp_FontTable", "used only in CDX files", "Font Table object"),
    ),
    SourcePage(
        "sdk_color_table_property",
        "properties/ColorTable.htm",
        "20190326231030",
        ("kCDXProp_ColorTable", "used only in CDX files", "Color Table object"),
    ),
    SourcePage(
        "sdk_coordinates",
        "DataType/CDXCoordinates.htm",
        "20100503094142",
        ("CDXPoint3D", "decimal values", 'CDXML: "72 144 216"'),
    ),
    SourcePage(
        "sdk_geometry_properties",
        "TableOfProperties.htm",
        "20100503094203",
        ("kCDXProp_3DCenter", "kCDXProp_3DMajorAxisEnd", "kCDXProp_3DMinorAxisEnd", "CDXPoint3D"),
    ),
)


def read_pages(pins: dict[str, PinRecord]) -> dict[str, Snapshot]:
    requests = [
        PageRequest(spec.id, f"{ORIGINAL_ROOT}/{spec.path}", spec.capture) for spec in PAGES
    ]
    downloaded = fetch_pages(requests, pins)
    for spec in PAGES:
        source_id = spec.id
        markers = spec.markers
        text = focused_page_text(downloaded[source_id][0]).casefold()
        missing = [marker for marker in markers if marker.casefold() not in text]
        if missing:
            raise EvidenceAcquisitionError(
                f"focused source {source_id} lacks expected factual markers: {missing}"
            )
    return downloaded
