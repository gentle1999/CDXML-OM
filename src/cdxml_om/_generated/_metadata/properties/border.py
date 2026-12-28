# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: border."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.border.side": PropertyMetadata(
            owners=("border",),
            name="side",
            xml_name="Side",
            storage="attribute",
            cdx_id=2085,
            cdx_constant="kCDXProp_Side",
            datatype="string",
            codec="string",
            required=True,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum="dtd.side.5dd5ccc4",
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST border Side>"),
                cite("sdk_page_border", "table[1]/row[11]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
