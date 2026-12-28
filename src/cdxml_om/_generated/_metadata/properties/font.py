# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: font."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "font.charset": PropertyMetadata(
            owners=("font",),
            name="charset",
            xml_name="charset",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="string",
            codec="string",
            required=False,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "font charset is preserved as a lexical string"),
                cite("sdk_page_font", "table[1]/row[5]"),
                cite(
                    "sdk_font_charset_xml",
                    ("CDXFontTable datatype page: CDXML charset values are encoding names"),
                ),
                cite("sdk_page_font", "Font page table row 5: INT16 is the binary storage type"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "font.id": PropertyMetadata(
            owners=("font",),
            name="id",
            xml_name="id",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="local_id",
            codec="integer",
            required=True,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("sdk_font", "Font object ID is UINT16 scoped to a FontTable"),
                cite("revvity_dtd", "font id CDATA #REQUIRED"),
                cite("sdk_page_font", "table[1]/row[8]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "font.name": PropertyMetadata(
            owners=("font",),
            name="name",
            xml_name="name",
            storage="attribute",
            cdx_id=None,
            cdx_constant=None,
            datatype="string",
            codec="string",
            required=True,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("sdk_font", "Font name string"),
                cite("revvity_dtd", "font name CDATA #REQUIRED"),
                cite("sdk_page_font", "table[1]/row[2]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
