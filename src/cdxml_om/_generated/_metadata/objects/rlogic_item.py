# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the RLogicItem ObjectSpec."""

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
    python_name="RLogicItem",
    xml_tag="rlogicitem",
    cdx_id=None,
    cdx_constant=None,
    category="document_object",
    id_scope="document",
    allowed_parents=("rlogic",),
    status="known",
    children=(),
    properties=MappingProxyType(
        {
            "common.id": PROPERTY_METADATA["common.id"],
            "dtd.rlogicitem.r_logic_rest_h": PROPERTY_METADATA["dtd.rlogicitem.r_logic_rest_h"],
            "dtd.rlogicitem.r_logic_occurrence": PROPERTY_METADATA[
                "dtd.rlogicitem.r_logic_occurrence"
            ],
            "dtd.rlogicitem.r_logic_if_then_group": PROPERTY_METADATA[
                "dtd.rlogicitem.r_logic_if_then_group"
            ],
            "dtd.rlogicitem.r_logic_group": PROPERTY_METADATA["dtd.rlogicitem.r_logic_group"],
        }
    ),
    content_model=_CONTENT_MODEL_0000,
    provenance=(cite("revvity_dtd", "<!ELEMENT rlogicitem> and declared attributes/children"),),
)
