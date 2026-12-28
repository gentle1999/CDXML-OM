# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the ArrowheadSide enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="ArrowheadSide",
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
            name="FULL",
            xml_value="Full",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="HALF_LEFT",
            xml_value="HalfLeft",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="HALF_RIGHT",
            xml_value="HalfRight",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(cite("revvity_dtd", "<!ATTLIST arrow ArrowheadTail> enumeration"),),
)
