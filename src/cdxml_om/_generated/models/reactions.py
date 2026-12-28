# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Statically generated classes for the canonical CDXML schema subset."""

from __future__ import annotations

from typing import ClassVar

from cdxml_om.core.fields import (
    ChildCollection,
    Field,
    InputField,
    ReadOnlyField,
    RefField,
    RefListField,
    ResourceRefField,
)
from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.resources import BuiltinColor

from .drawing import EmbeddedObject
from .resources import Color, Font
from .text import Annotation, ObjectTag


class ReactionStep(CDXMLElement):
    __spec_id__: ClassVar[str] = "reaction_step"
    __slots__ = ()
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    reactants: RefListField[CDXMLElement] = RefListField(property_id="reaction_step.reactants")
    products: RefListField[CDXMLElement] = RefListField(property_id="reaction_step.products")
    reaction_step_plusses: RefListField[CDXMLElement] = RefListField(
        property_id="dtd.step.reaction_step_plusses"
    )
    reaction_step_objects_below_arrow: RefListField[CDXMLElement] = RefListField(
        property_id="dtd.step.reaction_step_objects_below_arrow"
    )
    reaction_step_objects_above_arrow: RefListField[CDXMLElement] = RefListField(
        property_id="dtd.step.reaction_step_objects_above_arrow"
    )
    reaction_step_atom_map_manual: RefListField[CDXMLElement] = RefListField(
        property_id="dtd.step.reaction_step_atom_map_manual"
    )
    reaction_step_atom_map_auto: RefListField[CDXMLElement] = RefListField(
        property_id="dtd.step.reaction_step_atom_map_auto"
    )
    reaction_step_atom_map: RefListField[CDXMLElement] = RefListField(
        property_id="dtd.step.reaction_step_atom_map"
    )
    arrows: RefListField[CDXMLElement] = RefListField(property_id="reaction_step.arrows")


class ReactionScheme(CDXMLElement):
    __spec_id__: ClassVar[str] = "reaction_scheme"
    __slots__ = ()
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    reaction_steps: ChildCollection[ReactionStep] = ChildCollection(
        object_type="reaction_step",
        collection_name="reaction_steps",
    )


class StoichiometryGrid(CDXMLElement):
    __spec_id__: ClassVar[str] = "stoichiometry_grid"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    position: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="node.position"
    )
    margin_width: Field[float | None] = Field(property_id="dtd.CDXML.margin_width")
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    label_size: Field[float | None] = Field(property_id="dtd.CDXML.label_size")
    label_font: Field[int | None] = Field(property_id="dtd.CDXML.label_font")
    label_font_resource: ResourceRefField[Font | None] = ResourceRefField(
        property_id="dtd.CDXML.label_font"
    )
    label_face: Field[int | None] = Field(property_id="dtd.CDXML.label_face")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    bold_width: Field[float | None] = Field(property_id="dtd.CDXML.bold_width")
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )
    sg_components: ChildCollection[SGComponent] = ChildCollection(
        object_type="sg_component",
        collection_name="sg_components",
    )


class SGComponent(CDXMLElement):
    __spec_id__: ClassVar[str] = "sg_component"
    __slots__ = ()
    component_is_header: InputField[bool, None] = InputField(
        property_id="dtd.sgcomponent.component_is_header"
    )
    width: Field[float | None] = Field(property_id="dtd.page.width")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    component_reference_id: Field[str | None] = Field(
        property_id="dtd.sgcomponent.component_reference_id"
    )
    component_is_reactant: InputField[bool, None] = InputField(
        property_id="dtd.sgcomponent.component_is_reactant"
    )
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    sg_data: ChildCollection[SGDatum] = ChildCollection(
        object_type="sg_datum",
        collection_name="sg_data",
    )


class SGDatum(CDXMLElement):
    __spec_id__: ClassVar[str] = "sg_datum"
    __slots__ = ()
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    sg_property_type: Field[str | None] = Field(property_id="dtd.sgdatum.sg_property_type")
    sg_data_value: Field[str | None] = Field(property_id="dtd.sgdatum.sg_data_value")
    sg_data_type: Field[str | None] = Field(property_id="dtd.sgdatum.sg_data_type")
    is_read_only: InputField[bool, None] = InputField(property_id="dtd.sgdatum.is_read_only")
    is_hidden: InputField[bool, None] = InputField(property_id="dtd.sgdatum.is_hidden")
    is_edited: InputField[bool, None] = InputField(property_id="dtd.sgdatum.is_edited")
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    embedded_objects: ChildCollection[EmbeddedObject] = ChildCollection(
        object_type="embedded_object",
        collection_name="embedded_objects",
    )
