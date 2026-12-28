# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the UnsaturatedBonds enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="UnsaturatedBonds",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="UNSPECIFIED",
            xml_value="Unspecified",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="MUST_BE_ABSENT",
            xml_value="MustBeAbsent",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="MUST_BE_PRESENT",
            xml_value="MustBePresent",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST n UnsaturatedBonds> enumeration"),
        cite("sdk_page_n", "table[2]/row[62]"),
    ),
)
