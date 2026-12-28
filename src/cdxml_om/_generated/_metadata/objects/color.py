# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the Color ObjectSpec."""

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
    python_name="Color",
    xml_tag="color",
    cdx_id=None,
    cdx_constant=None,
    category="local_resource",
    id_scope="none",
    allowed_parents=("color_table",),
    status="known",
    children=(),
    properties=MappingProxyType(
        {
            "color.r": PROPERTY_METADATA["color.r"],
            "color.b": PROPERTY_METADATA["color.b"],
            "color.g": PROPERTY_METADATA["color.g"],
        }
    ),
    content_model=_CONTENT_MODEL_0000,
    provenance=(
        cite("revvity_dtd", "<!ELEMENT color> and declared attributes/children"),
        cite("sdk_color", "Color RGB components are fractional values from 0 through 1"),
    ),
)
