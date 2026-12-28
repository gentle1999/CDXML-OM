# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the NoGo enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="NoGo",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="UNSPECIFIED",
            xml_value="Unspecified",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="VALUE_NONE",
            xml_value="None",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="CROSS",
            xml_value="Cross",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="HASH",
            xml_value="Hash",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(cite("revvity_dtd", "<!ATTLIST arrow NoGo> enumeration"),),
)
