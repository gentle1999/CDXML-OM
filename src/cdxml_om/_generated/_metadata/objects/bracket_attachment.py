# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the BracketAttachment ObjectSpec."""

from __future__ import annotations

from types import MappingProxyType

from cdxml_om.core.content_model import ContentModel

from ..properties import PROPERTY_METADATA
from ..provenance import cite
from ..types import ChildMetadata, ObjectMetadata

_CONTENT_MODEL_0000: ContentModel = ContentModel(
    kind="element",
    occurrence="mult",
    name="crossingbond",
    children=(),
)

OBJECT_METADATA_ENTRY = ObjectMetadata(
    python_name="BracketAttachment",
    xml_tag="bracketattachment",
    cdx_id=32792,
    cdx_constant="kCDXObj_BracketAttachment",
    category="document_object",
    id_scope="document",
    allowed_parents=("bracketed_group",),
    status="known",
    children=(
        ChildMetadata(
            object_type="crossing_bond",
            collection_name="crossing_bonds",
            min_occurs=0,
            max_occurs=None,
        ),
    ),
    properties=MappingProxyType(
        {
            "dtd.bracketattachment.graphic_id": PROPERTY_METADATA[
                "dtd.bracketattachment.graphic_id"
            ],
            "common.id": PROPERTY_METADATA["common.id"],
        }
    ),
    content_model=_CONTENT_MODEL_0000,
    provenance=(
        cite("revvity_dtd", "<!ELEMENT bracketattachment> and declared attributes/children"),
    ),
)
