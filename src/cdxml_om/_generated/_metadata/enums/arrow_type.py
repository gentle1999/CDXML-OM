# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the ArrowType enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="ArrowType",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="NO_HEAD",
            xml_value="NoHead",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="HALF_HEAD",
            xml_value="HalfHead",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="FULL_HEAD",
            xml_value="FullHead",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="RESONANCE",
            xml_value="Resonance",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="EQUILIBRIUM",
            xml_value="Equilibrium",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="HOLLOW",
            xml_value="Hollow",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="RETRO_SYNTHETIC",
            xml_value="RetroSynthetic",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="NO_GO",
            xml_value="NoGo",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="DIPOLE",
            xml_value="Dipole",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST graphic ArrowType> enumeration"),
        cite("sdk_page_graphic", "table[2]/row[59]"),
    ),
)
