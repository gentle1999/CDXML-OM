# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the Represent ObjectSpec."""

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
    python_name="Represent",
    xml_tag="represent",
    cdx_id=None,
    cdx_constant=None,
    category="property_element",
    id_scope="none",
    allowed_parents=("graphic",),
    status="known",
    children=(),
    properties=MappingProxyType(
        {
            "dtd.represent.attribute_id": PROPERTY_METADATA["dtd.represent.attribute_id"],
            "dtd.represent.object_reference": PROPERTY_METADATA["dtd.represent.object_reference"],
        }
    ),
    content_model=_CONTENT_MODEL_0000,
    provenance=(cite("revvity_dtd", "<!ELEMENT represent> and declared attributes/children"),),
)
