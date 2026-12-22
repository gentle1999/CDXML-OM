# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the ColoredMolecularArea ObjectSpec."""

from __future__ import annotations

from types import MappingProxyType

from cdxml_om.core.content_model import ContentModel

from ..properties import PROPERTY_METADATA
from ..provenance.revvity_dtd import P_edda57b6e5ed0a228932
from ..types import ObjectMetadata

_CONTENT_MODEL_0000: ContentModel = ContentModel(
    kind="empty",
    occurrence="once",
    name=None,
    children=(),
)

OBJECT_METADATA_ENTRY = ObjectMetadata(
    python_name="ColoredMolecularArea",
    xml_tag="coloredmoleculararea",
    cdx_id=None,
    cdx_constant=None,
    category="document_object",
    id_scope="document",
    allowed_parents=("fragment",),
    status="known",
    children=(),
    properties=MappingProxyType(
        {
            "common.id": PROPERTY_METADATA["common.id"],
            "dtd.geometry.basis_objects": PROPERTY_METADATA["dtd.geometry.basis_objects"],
            "dtd.CDXML.bgcolor": PROPERTY_METADATA["dtd.CDXML.bgcolor"],
        }
    ),
    content_model=_CONTENT_MODEL_0000,
    provenance=(P_edda57b6e5ed0a228932,),
)
