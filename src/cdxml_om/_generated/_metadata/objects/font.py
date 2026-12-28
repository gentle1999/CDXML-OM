# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the Font ObjectSpec."""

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
    python_name="Font",
    xml_tag="font",
    cdx_id=None,
    cdx_constant=None,
    category="local_resource",
    id_scope="local",
    allowed_parents=("font_table",),
    status="known",
    children=(),
    properties=MappingProxyType(
        {
            "font.charset": PROPERTY_METADATA["font.charset"],
            "font.name": PROPERTY_METADATA["font.name"],
            "font.id": PROPERTY_METADATA["font.id"],
        }
    ),
    content_model=_CONTENT_MODEL_0000,
    provenance=(
        cite("revvity_dtd", "<!ELEMENT font> and declared attributes/children"),
        cite("sdk_font", "Font properties and table-local identifier"),
    ),
)
