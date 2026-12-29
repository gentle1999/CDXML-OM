# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the AminoAcidTermini enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="AminoAcidTermini",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="HOH",
            xml_value="HOH",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="NH2_COOH",
            xml_value="NH2COOH",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="H_OH",
            xml_value="H/OH",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST CDXML AminoAcidTermini> enumeration"),
        cite("chemdraw26_samples", "Samples/RTKRAS Pathway.cdxml: AminoAcidTermini='H/OH'"),
    ),
)
