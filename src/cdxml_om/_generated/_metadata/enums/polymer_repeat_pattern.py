# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the PolymerRepeatPattern enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="PolymerRepeatPattern",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="HEAD_TO_TAIL",
            xml_value="HeadToTail",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="HEAD_TO_HEAD",
            xml_value="HeadToHead",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="EITHER_UNKNOWN",
            xml_value="EitherUnknown",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST graphic PolymerRepeatPattern> enumeration"),
        cite("sdk_page_graphic", "table[2]/row[89]"),
    ),
)
