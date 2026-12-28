# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: object_tag."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.objecttag.tracking": PropertyMetadata(
            owners=("object_tag",),
            name="tracking",
            xml_name="Tracking",
            storage="attribute",
            cdx_id=3331,
            cdx_constant="kCDXProp_ObjectTag_Tracking",
            datatype="boolean",
            codec="bool",
            required=False,
            default=True,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST objecttag Tracking>"),
                cite("sdk_page_objecttag", "table[2]/row[11]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
