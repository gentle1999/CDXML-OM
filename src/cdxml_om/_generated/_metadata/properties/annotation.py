# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: annotation."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.annotation.content": PropertyMetadata(
            owners=("annotation",),
            name="content",
            xml_name="Content",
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
            provenance=(cite("revvity_dtd", "<!ATTLIST annotation Content>"),),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.annotation.keyword": PropertyMetadata(
            owners=("annotation",),
            name="keyword",
            xml_name="Keyword",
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
            provenance=(cite("revvity_dtd", "<!ATTLIST annotation Keyword>"),),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
