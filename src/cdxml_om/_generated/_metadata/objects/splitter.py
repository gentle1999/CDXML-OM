# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the Splitter ObjectSpec."""

from __future__ import annotations

from types import MappingProxyType

from cdxml_om.core.content_model import ContentModel

from ..properties import PROPERTY_METADATA
from ..provenance import cite
from ..types import ObjectMetadata

_CONTENT_MODEL_0000: ContentModel = ContentModel(
    kind="empty",
    occurrence="once",
    name=None,
    children=(),
)

OBJECT_METADATA_ENTRY = ObjectMetadata(
    python_name="Splitter",
    xml_tag="splitter",
    cdx_id=32789,
    cdx_constant="kCDXObj_Splitter",
    category="document_object",
    id_scope="none",
    allowed_parents=("page",),
    status="known",
    children=(),
    properties=MappingProxyType(
        {
            "node.position": PROPERTY_METADATA["node.position"],
            "dtd.page.page_definition": PROPERTY_METADATA["dtd.page.page_definition"],
        }
    ),
    content_model=_CONTENT_MODEL_0000,
    provenance=(cite("revvity_dtd", "<!ELEMENT splitter> and declared attributes/children"),),
)
