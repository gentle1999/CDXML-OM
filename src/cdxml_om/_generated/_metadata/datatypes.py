# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Generated datatype metadata."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from .provenance import cite
from .types import DatatypeMetadata

DATATYPE_METADATA: Final[Mapping[str, DatatypeMetadata]] = MappingProxyType(
    {
        "object_id": DatatypeMetadata(
            python_type="int",
            kind="integer",
            codec="object_id",
            minimum=0,
            maximum=4294967295,
            status="known",
            provenance=(cite("sdk_object_id", "CDXObjectID datatype is UINT32"),),
        ),
        "integer": DatatypeMetadata(
            python_type="int",
            kind="integer",
            codec="integer",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(cite("sdk_intro", "CDXML properties are quoted text values"),),
        ),
        "line_height": DatatypeMetadata(
            python_type="LineHeight",
            kind="float",
            codec="line_height",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite(
                    "chemdraw26_samples",
                    (
                        "Samples/Hotkeys Cheat Sheet.cdxml: fractional LabelLineHeight "
                        "and LineHeight"
                    ),
                ),
                cite(
                    "sdk_line_height_property",
                    (
                        "LineHeight property page: numeric screen-unit values; automatic "
                        "height is numeric 1 in the SDK representation"
                    ),
                ),
                cite(
                    "sdk_label_line_height_property",
                    (
                        "LabelLineHeight property page: numeric screen-unit values; "
                        "automatic height is numeric 1 in the SDK representation"
                    ),
                ),
                cite(
                    "sdk_caption_line_height_property",
                    (
                        "CaptionLineHeight property page: numeric screen-unit values; "
                        "automatic height is numeric 1 in the SDK representation"
                    ),
                ),
                cite(
                    "chemdraw25_mol_salt",
                    (
                        "tests/fixtures/chemdraw/manual/molecules/"
                        "mol-salt-multi-fragment.cdxml, SHA-256 "
                        "f18e1d99d31bdfffdba283c264c991e823b5bce58ba24d8ad217d3b365f435b9"
                        ": CDXML LabelLineHeight and text LineHeight use the literal "
                        "token 'auto'"
                    ),
                ),
            ),
        ),
        "caption_line_height": DatatypeMetadata(
            python_type="CaptionLineHeight",
            kind="float",
            codec="caption_line_height",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite(
                    "chemdraw26_samples", "Samples/Condensation.cdxml: fractional CaptionLineHeight"
                ),
                cite(
                    "sdk_caption_line_height_property",
                    "CaptionLineHeight property page: numeric screen-unit values",
                ),
                cite(
                    "chemdraw25_f01",
                    (
                        "tests/fixtures/chemdraw/experiments/01/saved/F01.cdxml: "
                        "CaptionLineHeight='variable'"
                    ),
                ),
            ),
        ),
        "enhanced_stereo_type": DatatypeMetadata(
            python_type="EnhancedStereoType",
            kind="integer",
            codec="enhanced_stereo_type",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite(
                    "chemdraw25_n16",
                    (
                        "tests/fixtures/chemdraw/automated/25.5.0.5789-windows-x64/"
                        "stereo/stereo-enhanced-abs.cdxml: EnhancedStereoType='Absolute'"
                    ),
                ),
                cite(
                    "chemdraw25_n17",
                    (
                        "tests/fixtures/chemdraw/automated/25.5.0.5789-windows-x64/"
                        "stereo/stereo-enhanced-and.cdxml: EnhancedStereoType='And'"
                    ),
                ),
                cite(
                    "chemdraw25_n18",
                    (
                        "tests/fixtures/chemdraw/automated/25.5.0.5789-windows-x64/"
                        "stereo/stereo-enhanced-or.cdxml: EnhancedStereoType='Or'"
                    ),
                ),
            ),
        ),
        "rectangle_type": DatatypeMetadata(
            python_type="RectangleType",
            kind="integer",
            codec="rectangle_type",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite(
                    "chemdraw26_samples",
                    (
                        "Samples/Shortcuts Cheat Sheet, Alcohol Metabolism, "
                        "Constitutional Isomerism, Cyclic Peptide, GPCR Pathway and "
                        "RTKRAS Pathway: shadow, shading and bold combinations"
                    ),
                ),
                cite(
                    "chemdraw25_f11",
                    (
                        "tests/fixtures/chemdraw/experiments/01/saved/F11.cdxml: "
                        "RectangleType='Plain'"
                    ),
                ),
                cite(
                    "chemdraw25_r01",
                    (
                        "tests/fixtures/chemdraw/experiments/03/controls/saved/"
                        "R01.cdxml: RectangleType='Filled'"
                    ),
                ),
                cite(
                    "chemdraw25_r02",
                    (
                        "tests/fixtures/chemdraw/experiments/03/controls/saved/"
                        "R02.cdxml: RectangleType='RoundEdge', 'Dashed', 'RoundEdge "
                        "Dashed'"
                    ),
                ),
            ),
        ),
        "number": DatatypeMetadata(
            python_type="int | float",
            kind="float",
            codec="number",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite("chemdraw26_samples", "Samples/Condensation.cdxml: fractional WordWrapWidth"),
            ),
        ),
        "angular_size": DatatypeMetadata(
            python_type="int | float",
            kind="float",
            codec="angular_size",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite(
                    "chemdraw25_r02",
                    (
                        "tests/fixtures/chemdraw/experiments/03/controls/saved/"
                        "R02.cdxml: graphic and arrow AngularSize values include 90, "
                        "62.5 and -87.6"
                    ),
                ),
            ),
        ),
        "oval_type": DatatypeMetadata(
            python_type="OvalType",
            kind="integer",
            codec="oval_type",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite(
                    "chemdraw26_samples",
                    (
                        "Samples/Cell Structure, Alcohol Metabolism: Filled and Shaded "
                        "with and without Circle"
                    ),
                ),
                cite(
                    "chemdraw25_f12",
                    ("tests/fixtures/chemdraw/experiments/01/saved/F12.cdxml: OvalType=''"),
                ),
                cite(
                    "chemdraw25_n49",
                    (
                        "tests/fixtures/chemdraw/experiments/03/collected/"
                        "advanced-plasmid-map.cdxml: OvalType='Circle'"
                    ),
                ),
            ),
        ),
        "represent_attribute": DatatypeMetadata(
            python_type="RepresentAttribute",
            kind="integer",
            codec="represent_attribute",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite(
                    "sdk_cdxml_represents_property",
                    (
                        "CDXRepresentsProperty page documents an XML property name for "
                        "represent@attribute and gives Charge as its example; numeric "
                        "binary details are not used as XML lexical semantics"
                    ),
                ),
                cite(
                    "chemdraw25_mol_zwitterion",
                    (
                        "tests/fixtures/chemdraw/manual/molecules/"
                        "mol-formal-charge-zwitterion.cdxml, SHA-256 "
                        "ba1cb40ba75f5a1e9d7328564de4183b9d8904b9be5f705484a950d65d60cebf"
                        ": represent@attribute='Charge'"
                    ),
                ),
            ),
        ),
        "local_id": DatatypeMetadata(
            python_type="int",
            kind="integer",
            codec="integer",
            minimum=0,
            maximum=65535,
            status="known",
            provenance=(
                cite("sdk_intro", "Font IDs are UINT16 and scoped to their FontTable"),
                cite("revvity_dtd", "font id is CDATA #REQUIRED"),
            ),
        ),
        "string": DatatypeMetadata(
            python_type="str",
            kind="string",
            codec="string",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(cite("sdk_intro", "CDXML properties are quoted text values"),),
        ),
        "spectrum_data": DatatypeMetadata(
            python_type="str",
            kind="string",
            codec="spectrum_data",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite("sdk_spectrum_data_point", "Spectrum data is direct character data"),
                cite(
                    "spectrum_numeric_probe",
                    (
                        "probe_spectrum_sdk_required_fields.cdxml: spectrum id=3 has "
                        "four space-separated numeric samples"
                    ),
                ),
            ),
        ),
        "hex_bytes": DatatypeMetadata(
            python_type="bytes",
            kind="structured",
            codec="hex_bytes",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite(
                    "chemdraw25_embedded_image",
                    (
                        "document-embedded-image.cdxml: embeddedobject PNG stores the "
                        "hexadecimal bytes of a PNG file"
                    ),
                ),
                cite(
                    "chemdraw25_f01",
                    "F01.cdxml: MacPrintInfo contains 120 bytes as hexadecimal pairs",
                ),
            ),
        ),
        "float": DatatypeMetadata(
            python_type="float",
            kind="float",
            codec="float",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(cite("sdk_intro", "CDXML numeric property values are quoted text"),),
        ),
        "unit_interval": DatatypeMetadata(
            python_type="float",
            kind="float",
            codec="float",
            minimum=0,
            maximum=1,
            status="known",
            provenance=(cite("sdk_color", "Color RGB components range from 0 to 1"),),
        ),
        "boolean": DatatypeMetadata(
            python_type="bool",
            kind="boolean",
            codec="bool",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(cite("revvity_dtd", "Boolean attributes use yes/no lexical values"),),
        ),
        "point_2d": DatatypeMetadata(
            python_type="Point2D",
            kind="geometry",
            codec="point_2d",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(cite("sdk_coordinates", "Point2D coordinates are x, y"),),
        ),
        "point_3d": DatatypeMetadata(
            python_type="Point3D",
            kind="geometry",
            codec="point_3d",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(cite("sdk_coordinates", "Point3D coordinates are x, y, z"),),
        ),
        "bounding_box": DatatypeMetadata(
            python_type="BoundingBox",
            kind="geometry",
            codec="bounding_box",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite("sdk_coordinates", "BoundingBox coordinates are left, top, right, bottom"),
            ),
        ),
        "curve_points_2d": DatatypeMetadata(
            python_type="tuple[Point2D, ...]",
            kind="geometry",
            codec="curve_points2d",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite(
                    "sdk_curve_points",
                    (
                        "CDXCurvePoints is a flat sequence of 2D coordinate pairs; XML "
                        "examples have no count prefix"
                    ),
                ),
            ),
        ),
        "curve_points_3d": DatatypeMetadata(
            python_type="tuple[Point3D, ...]",
            kind="geometry",
            codec="curve_points3d",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite(
                    "sdk_curve_points_3d",
                    (
                        "CDXCurvePoints3D is a flat sequence of 3D coordinate triples; "
                        "XML examples have no count prefix"
                    ),
                ),
            ),
        ),
        "integer_list": DatatypeMetadata(
            python_type="tuple[int, ...]",
            kind="sequence",
            codec="uint16_list",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite(
                    "sdk_int16_list_with_counts",
                    (
                        "INT16ListWithCounts XML values omit the count prefix and "
                        "contain UINT16 items"
                    ),
                ),
            ),
        ),
        "element_list": DatatypeMetadata(
            python_type="ElementList",
            kind="structured",
            codec="element_list",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite(
                    "sdk_element_list",
                    (
                        "CDXElementList XML values are whitespace-separated UINT16 "
                        "values with optional NOT prefix"
                    ),
                ),
            ),
        ),
        "generic_list": DatatypeMetadata(
            python_type="GenericList",
            kind="structured",
            codec="generic_list",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite(
                    "sdk_generic_list",
                    "CDXGenericList XML values are strings with optional NOT prefix",
                ),
            ),
        ),
        "object_tag_value": DatatypeMetadata(
            python_type="int | float | str",
            kind="structured",
            codec="object_tag_value",
            minimum=None,
            maximum=None,
            status="known",
            provenance=(
                cite(
                    "sdk_object_tag_type",
                    ("ObjectTag Type selects the Value storage type; absent Type is Undefined"),
                ),
                cite(
                    "sdk_object_tag_value",
                    (
                        "ObjectTag Value maps Long to INT32, Double to FLOAT64, and "
                        "String to lexical text"
                    ),
                ),
            ),
        ),
    }
)
