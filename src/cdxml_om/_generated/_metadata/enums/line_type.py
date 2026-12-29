# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the LineType enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="LineType",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="SOLID",
            xml_value="Solid",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="DASHED",
            xml_value="Dashed",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="BOLD",
            xml_value="Bold",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="WAVY",
            xml_value="Wavy",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="DASHED_BOLD",
            xml_value="Dashed Bold",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST graphic LineType> enumeration"),
        cite("sdk_page_graphic", "table[2]/row[56]"),
        cite("chemdraw26_samples", "Samples/Shortcuts Cheat Sheet.cdxml: LineType='Dashed Bold'"),
    ),
)
