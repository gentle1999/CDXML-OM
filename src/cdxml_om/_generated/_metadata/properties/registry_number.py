# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: registry_number."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.regnum.registry_authority": PropertyMetadata(
            owners=("registry_number",),
            name="registry_authority",
            xml_name="RegistryAuthority",
            storage="attribute",
            cdx_id=12,
            cdx_constant="kCDXProp_RegistryAuthority",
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
                cite("revvity_dtd", "<!ATTLIST regnum RegistryAuthority>"),
                cite("sdk_page_regnum", "table[1]/row[5]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.regnum.registry_number": PropertyMetadata(
            owners=("registry_number",),
            name="registry_number",
            xml_name="RegistryNumber",
            storage="attribute",
            cdx_id=11,
            cdx_constant="kCDXProp_RegistryNumber",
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
                cite("revvity_dtd", "<!ATTLIST regnum RegistryNumber>"),
                cite("sdk_page_regnum", "table[1]/row[2]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
