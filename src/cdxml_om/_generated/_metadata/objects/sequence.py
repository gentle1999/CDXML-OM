# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the Sequence ObjectSpec."""

from __future__ import annotations

from types import MappingProxyType

from cdxml_om.core.content_model import ContentModel

from ..properties import PROPERTY_METADATA
from ..provenance import cite
from ..types import ChildMetadata, ObjectMetadata

_CONTENT_MODEL_0000: ContentModel = ContentModel(
    kind="element",
    occurrence="mult",
    name="t",
    children=(),
)

OBJECT_METADATA_ENTRY = ObjectMetadata(
    python_name="Sequence",
    xml_tag="sequence",
    cdx_id=32787,
    cdx_constant="kCDXObj_Sequence",
    category="document_object",
    id_scope="none",
    allowed_parents=("page",),
    status="known",
    children=(
        ChildMetadata(
            object_type="text",
            collection_name="texts",
            min_occurs=0,
            max_occurs=None,
        ),
    ),
    properties=MappingProxyType(
        {
            "dtd.sequence.sequence_identifier": PROPERTY_METADATA[
                "dtd.sequence.sequence_identifier"
            ],
        }
    ),
    content_model=_CONTENT_MODEL_0000,
    provenance=(cite("revvity_dtd", "<!ELEMENT sequence> and declared attributes/children"),),
)
