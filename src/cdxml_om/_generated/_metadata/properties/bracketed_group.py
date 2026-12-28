# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: bracketed_group."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.bracketedgroup.bracketed_object_i_ds": PropertyMetadata(
            owners=("bracketed_group",),
            name="bracketed_object_ids",
            xml_name="BracketedObjectIDs",
            storage="attribute",
            cdx_id=2599,
            cdx_constant="kCDXProp_BracketedObjects",
            datatype="object_id",
            codec="object_id_list",
            required=False,
            default=None,
            cardinality="many",
            reference_target="*",
            reference_many=True,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST bracketedgroup BracketedObjectIDs>"),
                cite("sdk_page_bracketedgroup", "table[2]/row[14]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.bracketedgroup.component_order": PropertyMetadata(
            owners=("bracketed_group",),
            name="component_order",
            xml_name="ComponentOrder",
            storage="attribute",
            cdx_id=2601,
            cdx_constant="kCDXProp_Bracket_ComponentOrder",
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
                cite("revvity_dtd", "<!ATTLIST bracketedgroup ComponentOrder>"),
                cite("sdk_page_bracketedgroup", "table[2]/row[20]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.bracketedgroup.repeat_count": PropertyMetadata(
            owners=("bracketed_group",),
            name="repeat_count",
            xml_name="RepeatCount",
            storage="attribute",
            cdx_id=2600,
            cdx_constant="kCDXProp_Bracket_RepeatCount",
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
                cite("revvity_dtd", "<!ATTLIST bracketedgroup RepeatCount>"),
                cite("sdk_page_bracketedgroup", "table[2]/row[17]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.bracketedgroup.sru_label": PropertyMetadata(
            owners=("bracketed_group",),
            name="sru_label",
            xml_name="SRULabel",
            storage="attribute",
            cdx_id=2602,
            cdx_constant="kCDXProp_Bracket_SRULabel",
            datatype="string",
            codec="string",
            required=False,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST bracketedgroup SRULabel>"),
                cite("sdk_page_bracketedgroup", "table[2]/row[23]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
