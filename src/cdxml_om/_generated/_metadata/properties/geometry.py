# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: geometry."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.geometry.geometric_feature": PropertyMetadata(
            owners=("geometry",),
            name="geometric_feature",
            xml_name="GeometricFeature",
            storage="attribute",
            cdx_id=2944,
            cdx_constant="kCDXProp_GeometricFeature",
            datatype="string",
            codec="string",
            required=False,
            default="Unknown",
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum="dtd.geometric_feature.4250a286",
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST geometry GeometricFeature>"),
                cite("sdk_page_geometry", "table[2]/row[29]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.geometry.relation_value": PropertyMetadata(
            owners=("geometry",),
            name="relation_value",
            xml_name="RelationValue",
            storage="attribute",
            cdx_id=2945,
            cdx_constant="kCDXProp_RelationValue",
            datatype="float",
            codec="float",
            required=False,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST geometry RelationValue>"),
                cite("sdk_page_geometry", "table[2]/row[32]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "sdk.geometry.point_is_directed": PropertyMetadata(
            owners=("geometry",),
            name="point_is_directed",
            xml_name="PointIsDirected",
            storage="attribute",
            cdx_id=2952,
            cdx_constant="kCDXProp_PointIsDirected",
            datatype="boolean",
            codec="bool",
            required=False,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite(
                    "sdk_page_geometry",
                    (
                        "table[2]/row[38]: PointIsDirected / kCDXProp_PointIsDirected / "
                        "0x0B88 (CDXBooleanImplied)"
                    ),
                ),
                cite(
                    "revvity_dtd",
                    ("Pinned DTD has no declared geometry@PointIsDirected attribute pair"),
                ),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
