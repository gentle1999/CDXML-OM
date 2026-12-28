# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the RxnStereo enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="RxnStereo",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="UNSPECIFIED",
            xml_value="Unspecified",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="INVERSION",
            xml_value="Inversion",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="RETENTION",
            xml_value="Retention",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST n RxnStereo> enumeration"),
        cite("sdk_page_n", "table[2]/row[68]"),
    ),
)
