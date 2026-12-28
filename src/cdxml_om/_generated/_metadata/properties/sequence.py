# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: sequence."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.sequence.sequence_identifier": PropertyMetadata(
            owners=("sequence",),
            name="sequence_identifier",
            xml_name="SequenceIdentifier",
            storage="attribute",
            cdx_id=3584,
            cdx_constant="kCDXProp_Sequence_Identifier",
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
                cite("revvity_dtd", "<!ATTLIST sequence SequenceIdentifier>"),
                cite("sdk_page_sequence", "table[1]/row[2]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
