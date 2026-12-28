# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Input records for parent-scoped creation."""

from collections.abc import Sequence as InputSequence
from typing import TypedDict

from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.models import CDXMLElement


class ReactionStepValues(TypedDict, total=False):
    id: int | None
    reactants: InputSequence[CDXMLElement] | None
    products: InputSequence[CDXMLElement] | None
    reaction_step_plusses: InputSequence[CDXMLElement] | None
    reaction_step_objects_below_arrow: InputSequence[CDXMLElement] | None
    reaction_step_objects_above_arrow: InputSequence[CDXMLElement] | None
    reaction_step_atom_map_manual: InputSequence[CDXMLElement] | None
    reaction_step_atom_map_auto: InputSequence[CDXMLElement] | None
    reaction_step_atom_map: InputSequence[CDXMLElement] | None
    arrows: InputSequence[CDXMLElement] | None


class ReactionSchemeValues(TypedDict, total=False):
    id: int | None


class StoichiometryGridValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    visible: bool | None
    superseded_by: CDXMLElement | None
    position: Point2D | tuple[float, float] | list[float] | None
    margin_width: float | None
    line_width: float | None
    label_size: float | None
    label_font: int | None
    label_face: int | None
    id: int | None
    color: int | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    bold_width: float | None


class SGComponentValues(TypedDict, total=False):
    component_is_header: bool | None
    width: float | None
    visible: bool | None
    id: int | None
    component_reference_id: str | None
    component_is_reactant: bool | None


class SGDatumValues(TypedDict, total=False):
    id: int | None
    visible: bool | None
    sg_property_type: str | None
    sg_data_value: str | None
    sg_data_type: str | None
    is_read_only: bool | None
    is_hidden: bool | None
    is_edited: bool | None
