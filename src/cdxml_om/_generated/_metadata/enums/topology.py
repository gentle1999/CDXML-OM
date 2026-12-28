# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the Topology enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="Topology",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="UNSPECIFIED",
            xml_value="Unspecified",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="RING",
            xml_value="Ring",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="CHAIN",
            xml_value="Chain",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="RING_OR_CHAIN",
            xml_value="RingOrChain",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST b Topology> enumeration"),
        cite("sdk_page_b", "table[2]/row[41]"),
    ),
)
