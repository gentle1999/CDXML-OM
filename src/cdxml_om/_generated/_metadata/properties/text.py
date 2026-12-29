# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Properties grouped by logical schema owner: text."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from ..provenance import cite
from ..types import PropertyMetadata

PROPERTY_METADATA_GROUP: Final[Mapping[str, PropertyMetadata]] = MappingProxyType(
    {
        "dtd.t.justification": PropertyMetadata(
            owners=("text",),
            name="justification",
            xml_name="Justification",
            storage="attribute",
            cdx_id=1793,
            cdx_constant="kCDXProp_Justification",
            datatype="string",
            codec="string",
            required=False,
            default="Left",
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum="dtd.justification.8e038579",
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST t Justification>"),
                cite("sdk_page_t", "table[2]/row[29]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.t.label_alignment": PropertyMetadata(
            owners=("text",),
            name="label_alignment",
            xml_name="LabelAlignment",
            storage="attribute",
            cdx_id=1797,
            cdx_constant="kCDXProp_LabelAlignment",
            datatype="string",
            codec="string",
            required=False,
            default="Auto",
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum="dtd.label_justification.aa6f97a8",
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST t LabelAlignment>"),
                cite("sdk_page_t", "table[2]/row[41]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.t.line_starts": PropertyMetadata(
            owners=("text",),
            name="line_starts",
            xml_name="LineStarts",
            storage="attribute",
            cdx_id=1796,
            cdx_constant="kCDXProp_LineStarts",
            datatype="integer_list",
            codec="uint16_list",
            required=False,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("revvity_dtd", "<!ATTLIST t LineStarts>"),
                cite("sdk_page_t", "table[2]/row[38]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
        "dtd.t.word_wrap_width": PropertyMetadata(
            owners=("text",),
            name="word_wrap_width",
            xml_name="WordWrapWidth",
            storage="attribute",
            cdx_id=1795,
            cdx_constant="kCDXProp_WordWrapWidth",
            datatype="number",
            codec="number",
            required=False,
            default=None,
            cardinality="one",
            reference_target=None,
            reference_many=False,
            reference_null_sentinel=None,
            enum=None,
            status="known",
            provenance=(
                cite("chemdraw26_samples", "Samples/Condensation.cdxml: fractional WordWrapWidth"),
                cite("revvity_dtd", "<!ATTLIST t WordWrapWidth>"),
                cite("sdk_page_t", "table[2]/row[35]"),
            ),
            xml_aliases=(),
            resource_reference=None,
        ),
    }
)
