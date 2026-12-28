# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: alt_group."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.altgroup.group_frame": PropertyMetadata(
            owners=("alt_group",),
            name="group_frame",
            xml_name="GroupFrame",
            storage="attribute",
            cdx_id=2817,
            cdx_constant="kCDXProp_NamedAlternativeGroup_GroupFrame",
            datatype="bounding_box",
            codec="bounding_box",
            required=False,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST altgroup GroupFrame>"),
                cite("sdk_page_altgroup", "table[2]/row[29]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.altgroup.text_frame": PropertyMetadata(
            owners=("alt_group",),
            name="text_frame",
            xml_name="TextFrame",
            storage="attribute",
            cdx_id=2816,
            cdx_constant="kCDXProp_NamedAlternativeGroup_TextFrame",
            datatype="bounding_box",
            codec="bounding_box",
            required=False,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST altgroup TextFrame>"),
                cite("sdk_page_altgroup", "table[2]/row[26]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.altgroup.valence": PropertyMetadata(
            owners=("alt_group",),
            name="valence",
            xml_name="Valence",
            storage="attribute",
            cdx_id=2818,
            cdx_constant="kCDXProp_NamedAlternativeGroup_Valence",
            datatype="integer",
            codec="integer",
            required=False,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST altgroup Valence>"),
                cite("sdk_page_altgroup", "table[2]/row[32]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
