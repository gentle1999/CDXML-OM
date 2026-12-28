# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: represent."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.represent.attribute_id": PropertyMetadata(
            owners=("represent",),
            name="attribute_id",
            xml_name="attribute",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="represent_attribute",
            codec="represent_attribute",
            required=True,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST represent attribute>"),
                cite("sdk_page_represent", "table[1]/row[5]"),
                cite(
                    "sdk_cdxml_represents_property",
                    "XML representation example for CDXRepresentsProperty",
                ),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.represent.object_reference": PropertyMetadata(
            owners=("represent",),
            name="object_reference",
            xml_name="object",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="object_id",
            codec="object_id",
            required=True,
            default=None,
            cardinality="one",
            reference_target="*",
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST represent object>"),
                cite("sdk_page_represent", "table[1]/row[2]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
