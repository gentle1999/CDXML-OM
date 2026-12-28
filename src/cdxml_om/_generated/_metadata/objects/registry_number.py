# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the RegistryNumber ObjectSpec."""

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
    python_name="RegistryNumber",
    xml_tag="regnum",
    cdx_id=32780,
    cdx_constant="kCDXObj_RegistryNumber",
    category="document_object",
    id_scope="document",
    allowed_parents=("fragment",),
    status="known",
    children=(),
    properties=MappingProxyType(
        {
            "common.id": PROPERTY_METADATA["common.id"],
            "dtd.regnum.registry_number": PROPERTY_METADATA["dtd.regnum.registry_number"],
            "dtd.regnum.registry_authority": PROPERTY_METADATA["dtd.regnum.registry_authority"],
        }
    ),
    content_model=_CONTENT_MODEL_0000,
    provenance=(cite("revvity_dtd", "<!ELEMENT regnum> and declared attributes/children"),),
)
