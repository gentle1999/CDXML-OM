# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: tlc_spot."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.tlcspot.rf": PropertyMetadata(
            owners=("tlc_spot",),
            name="rf",
            xml_name="Rf",
            storage="attribute",
            cdx_id=2736,
            cdx_constant="kCDXProp_TLC_Rf",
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
                cite("revvity_dtd", "<!ATTLIST tlcspot Rf>"),
                cite("sdk_page_tlcspot", "table[2]/row[17]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.tlcspot.show_rf": PropertyMetadata(
            owners=("tlc_spot",),
            name="show_rf",
            xml_name="ShowRf",
            storage="attribute",
            cdx_id=2738,
            cdx_constant="kCDXProp_TLC_ShowRf",
            datatype="boolean",
            codec="bool",
            required=False,
            default=False,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST tlcspot ShowRf>"),
                cite("sdk_page_tlcspot", "table[2]/row[23]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.tlcspot.tail_value": PropertyMetadata(
            owners=("tlc_spot",),
            name="tail_value",
            xml_name="Tail",
            storage="attribute",
            cdx_id=2737,
            cdx_constant="kCDXProp_TLC_Tail",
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
                cite("revvity_dtd", "<!ATTLIST tlcspot Tail>"),
                cite("sdk_page_tlcspot", "table[2]/row[20]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
