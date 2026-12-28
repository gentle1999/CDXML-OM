# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Metadata for the ReactionStep ObjectSpec."""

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
    python_name="ReactionStep",
    xml_tag="step",
    cdx_id=32782,
    cdx_constant="kCDXObj_ReactionStep",
    category="document_object",
    id_scope="document",
    allowed_parents=("page", "group", "reaction_scheme"),
    status="known",
    children=(),
    properties=MappingProxyType(
        {
            "common.id": PROPERTY_METADATA["common.id"],
            "reaction_step.reactants": PROPERTY_METADATA["reaction_step.reactants"],
            "reaction_step.products": PROPERTY_METADATA["reaction_step.products"],
            "dtd.step.reaction_step_plusses": PROPERTY_METADATA["dtd.step.reaction_step_plusses"],
            "dtd.step.reaction_step_objects_below_arrow": PROPERTY_METADATA[
                "dtd.step.reaction_step_objects_below_arrow"
            ],
            "dtd.step.reaction_step_objects_above_arrow": PROPERTY_METADATA[
                "dtd.step.reaction_step_objects_above_arrow"
            ],
            "dtd.step.reaction_step_atom_map_manual": PROPERTY_METADATA[
                "dtd.step.reaction_step_atom_map_manual"
            ],
            "dtd.step.reaction_step_atom_map_auto": PROPERTY_METADATA[
                "dtd.step.reaction_step_atom_map_auto"
            ],
            "dtd.step.reaction_step_atom_map": PROPERTY_METADATA["dtd.step.reaction_step_atom_map"],
            "reaction_step.arrows": PROPERTY_METADATA["reaction_step.arrows"],
        }
    ),
    content_model=_CONTENT_MODEL_0000,
    provenance=(cite("revvity_dtd", "<!ELEMENT step> and declared attributes/children"),),
)
