# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the CrossingBond ObjectSpec."""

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
    python_name="CrossingBond",
    xml_tag="crossingbond",
    cdx_id=32793,
    cdx_constant="kCDXObj_CrossingBond",
    category="document_object",
    id_scope="document",
    allowed_parents=("bracket_attachment",),
    status="known",
    children=(),
    properties=MappingProxyType(
        {
            "dtd.crossingbond.bond_id": PROPERTY_METADATA["dtd.crossingbond.bond_id"],
            "dtd.crossingbond.inner_atom_id": PROPERTY_METADATA["dtd.crossingbond.inner_atom_id"],
            "common.id": PROPERTY_METADATA["common.id"],
        }
    ),
    content_model=_CONTENT_MODEL_0000,
    provenance=(cite("revvity_dtd", "<!ELEMENT crossingbond> and declared attributes/children"),),
)
