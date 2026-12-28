# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the SequenceType enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="SequenceType",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="UNKNOWN",
            xml_value="Unknown",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="PEPTIDE",
            xml_value="Peptide",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="PEPTIDE1",
            xml_value="Peptide1",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="PEPTIDE3",
            xml_value="Peptide3",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="DNA",
            xml_value="DNA",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="RNA",
            xml_value="RNA",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="BIOPOLYMER",
            xml_value="Biopolymer",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST fragment SequenceType> enumeration"),
        cite(
            "chemdraw13_cyclic_peptide",
            ("Samples/Cyclic Peptide.cdxml, first fragment, SequenceType='Biopolymer'"),
        ),
    ),
)
