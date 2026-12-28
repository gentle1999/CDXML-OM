# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the ReactionScheme ObjectSpec."""

from __future__ import annotations

from types import MappingProxyType

from cdxml_om.core.content_model import ContentModel

from ..properties import PROPERTY_METADATA
from ..provenance import cite
from ..types import ChildMetadata, ObjectMetadata

_CONTENT_MODEL_0000: ContentModel = ContentModel(
    kind="element",
    occurrence="plus",
    name="step",
    children=(),
)

OBJECT_METADATA_ENTRY = ObjectMetadata(
    python_name="ReactionScheme",
    xml_tag="scheme",
    cdx_id=32781,
    cdx_constant="kCDXObj_ReactionScheme",
    category="document_object",
    id_scope="document",
    allowed_parents=("page", "group"),
    status="known",
    children=(
        ChildMetadata(
            object_type="reaction_step",
            collection_name="reaction_steps",
            min_occurs=1,
            max_occurs=None,
        ),
    ),
    properties=MappingProxyType(
        {
            "common.id": PROPERTY_METADATA["common.id"],
        }
    ),
    content_model=_CONTENT_MODEL_0000,
    provenance=(cite("revvity_dtd", "<!ELEMENT scheme> and declared attributes/children"),),
)
