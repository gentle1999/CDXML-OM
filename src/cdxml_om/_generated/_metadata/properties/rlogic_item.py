# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: rlogic_item."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.rlogicitem.r_logic_group": PropertyMetadata(
            owners=("rlogic_item",),
            name="r_logic_group",
            xml_name="RLogicGroup",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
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
            provenance=(cite("revvity_dtd", "<!ATTLIST rlogicitem RLogicGroup>"),),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.rlogicitem.r_logic_if_then_group": PropertyMetadata(
            owners=("rlogic_item",),
            name="r_logic_if_then_group",
            xml_name="RLogicIfThenGroup",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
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
            provenance=(cite("revvity_dtd", "<!ATTLIST rlogicitem RLogicIfThenGroup>"),),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.rlogicitem.r_logic_occurrence": PropertyMetadata(
            owners=("rlogic_item",),
            name="r_logic_occurrence",
            xml_name="RLogicOccurrence",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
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
            provenance=(cite("revvity_dtd", "<!ATTLIST rlogicitem RLogicOccurrence>"),),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.rlogicitem.r_logic_rest_h": PropertyMetadata(
            owners=("rlogic_item",),
            name="r_logic_rest_h",
            xml_name="RLogicRestH",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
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
            provenance=(cite("revvity_dtd", "<!ATTLIST rlogicitem RLogicRestH>"),),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
