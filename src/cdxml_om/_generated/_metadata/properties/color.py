# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: color."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "color.b": PropertyMetadata(
            owners=("color",),
            name="b",
            xml_name="b",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="unit_interval",
            codec="float",
            required=True,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("sdk_color", "Color blue component range 0..1"),
                cite("revvity_dtd", "color b CDATA #REQUIRED"),
                cite("sdk_page_color", "table[1]/row[2]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "color.g": PropertyMetadata(
            owners=("color",),
            name="g",
            xml_name="g",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="unit_interval",
            codec="float",
            required=True,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("sdk_color", "Color green component range 0..1"),
                cite("revvity_dtd", "color g CDATA #REQUIRED"),
                cite("sdk_page_color", "table[1]/row[5]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "color.r": PropertyMetadata(
            owners=("color",),
            name="r",
            xml_name="r",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="unit_interval",
            codec="float",
            required=True,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("sdk_color", "Color red component range 0..1"),
                cite("revvity_dtd", "color r CDATA #REQUIRED"),
                cite("sdk_page_color", "table[1]/row[8]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
