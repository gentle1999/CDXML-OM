# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the SpectrumXType enum spec."""

from __future__ import annotations

from ..provenance import cite
from ..types import EnumMetadata, EnumValueMetadata

ENUM_METADATA_ENTRY = EnumMetadata(
    python_name="SpectrumXType",
    underlying_datatype="string",
    representation="str",
    values=(
        EnumValueMetadata(
            name="UNKNOWN",
            xml_value="Unknown",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="WAVENUMBERS",
            xml_value="Wavenumbers",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="MICRONS",
            xml_value="Microns",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="HERTZ",
            xml_value="Hertz",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="MASS_UNITS",
            xml_value="MassUnits",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="PARTS_PER_MILLION",
            xml_value="PartsPerMillion",
            cdx_value=None,
        ),
        EnumValueMetadata(
            name="OTHER",
            xml_value="Other",
            cdx_value=None,
        ),
    ),
    status="known",
    provenance=(
        cite("revvity_dtd", "<!ATTLIST spectrum XType> enumeration"),
        cite("sdk_page_spectrum", "table[2]/row[50]"),
    ),
)
