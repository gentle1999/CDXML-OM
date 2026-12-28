# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: cross_reference."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.crossreference.cross_reference_container": PropertyMetadata(
            owners=("cross_reference",),
            name="cross_reference_container",
            xml_name="CrossReferenceContainer",
            storage="attribute",
            cdx_id=3840,
            cdx_constant="kCDXProp_CrossReference_Container",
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
                cite("revvity_dtd", "<!ATTLIST crossreference CrossReferenceContainer>"),
                cite("sdk_page_crossreference", "table[1]/row[2]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.crossreference.cross_reference_document": PropertyMetadata(
            owners=("cross_reference",),
            name="cross_reference_document",
            xml_name="CrossReferenceDocument",
            storage="attribute",
            cdx_id=3841,
            cdx_constant="kCDXProp_CrossReference_Document",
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
                cite("revvity_dtd", "<!ATTLIST crossreference CrossReferenceDocument>"),
                cite("sdk_page_crossreference", "table[1]/row[5]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.crossreference.cross_reference_identifier": PropertyMetadata(
            owners=("cross_reference",),
            name="cross_reference_identifier",
            xml_name="CrossReferenceIdentifier",
            storage="attribute",
            cdx_id=3842,
            cdx_constant="kCDXProp_CrossReference_Identifier",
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
                cite("revvity_dtd", "<!ATTLIST crossreference CrossReferenceIdentifier>"),
                cite("sdk_page_crossreference", "table[1]/row[8]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.crossreference.cross_reference_sequence": PropertyMetadata(
            owners=("cross_reference",),
            name="cross_reference_sequence",
            xml_name="CrossReferenceSequence",
            storage="attribute",
            cdx_id=3843,
            cdx_constant="kCDXProp_CrossReference_Sequence",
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
                cite("revvity_dtd", "<!ATTLIST crossreference CrossReferenceSequence>"),
                cite("sdk_page_crossreference", "table[1]/row[11]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
