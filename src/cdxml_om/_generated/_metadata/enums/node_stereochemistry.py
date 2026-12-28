# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the NodeStereochemistry enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="NodeStereochemistry",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="U",
            xml_value="U",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="N",
            xml_value="N",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="R",
            xml_value="R",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="S",
            xml_value="S",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="R_2",
            xml_value="r",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="S_2",
            xml_value="s",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="U_2",
            xml_value="u",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="M",
            xml_value="M",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="P",
            xml_value="P",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="A",
            xml_value="a",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="FIELD",
            xml_value="+",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="FIELD_2",
            xml_value="-",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="FIELD_3",
            xml_value="?",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST n AS> enumeration"),
        cite("sdk_page_n", "table[2]/row[104]"),
    ),
)
