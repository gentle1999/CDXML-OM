# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: group."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "group.integral": PropertyMetadata(
            owners=("group",),
            name="integral",
            xml_name="Integral",
            storage="attribute",
            cdx_id=4352,
            cdx_constant="kCDXProp_Group_Integral",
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
                cite("sdk_group", "Group Integral property (0x1100)"),
                cite("revvity_dtd", "group Integral (yes|no) default no"),
                cite("sdk_page_group", "table[2]/row[8]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
