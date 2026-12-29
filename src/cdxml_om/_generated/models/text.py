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
    ResourceRefField,
)
from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.resources import BuiltinColor
from cdxml_om.core.values import CaptionLineHeight, LineHeight
from cdxml_om.core.views import NumericValue

from ..enums import (
    CaptionJustification,
    Justification,
    LabelJustification,
    PositioningType,
    TagType,
)
from .resources import Color, Font


class Text(CDXMLElement):
    __spec_id__: ClassVar[str] = "text"
    __slots__ = ()
    chem_prop_name: Field[str | None] = Field(property_id="dtd.CDXML.chem_prop_name")
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    word_wrap_width: Field[int | float | None] = Field(property_id="dtd.t.word_wrap_width")
    warning: Field[str | None] = Field(property_id="dtd.t.warning")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    rotation_angle: Field[float | None] = Field(property_id="dtd.t.rotation_angle")
    position: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="node.position"
    )
    line_height: Field[LineHeight | None] = Field(property_id="dtd.t.line_height")
    line_starts: Field[tuple[int, ...] | None] = Field(property_id="dtd.t.line_starts")
    label_size: Field[float | None] = Field(property_id="dtd.CDXML.label_size")
    label_line_height: Field[LineHeight | None] = Field(property_id="dtd.CDXML.label_line_height")
    label_justification: InputField[LabelJustification, None] = InputField(
        property_id="dtd.CDXML.label_justification"
    )
    label_font: Field[int | None] = Field(property_id="dtd.CDXML.label_font")
    label_font_resource: ResourceRefField[Font | None] = ResourceRefField(
        property_id="dtd.CDXML.label_font"
    )
    label_face: Field[int | None] = Field(property_id="dtd.CDXML.label_face")
    label_color: Field[int | None] = Field(property_id="dtd.CDXML.label_color")
    label_color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="dtd.CDXML.label_color"
    )
    label_alignment: InputField[LabelJustification, None] = InputField(
        property_id="dtd.t.label_alignment"
    )
    justification: InputField[Justification, None] = InputField(property_id="dtd.t.justification")
    interpret_chemically: InputField[bool, None] = InputField(
        property_id="dtd.CDXML.interpret_chemically"
    )
    ignore_warnings: InputField[bool, None] = InputField(property_id="text.ignore_warnings")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    caption_size: Field[float | None] = Field(property_id="dtd.CDXML.caption_size")
    caption_line_height: Field[CaptionLineHeight | None] = Field(
        property_id="dtd.CDXML.caption_line_height"
    )
    caption_justification: InputField[CaptionJustification, None] = InputField(
        property_id="dtd.CDXML.caption_justification"
    )
    caption_font: Field[int | None] = Field(property_id="dtd.CDXML.caption_font")
    caption_font_resource: ResourceRefField[Font | None] = ResourceRefField(
        property_id="dtd.CDXML.caption_font"
    )
    caption_face: Field[int | None] = Field(property_id="dtd.CDXML.caption_face")
    caption_color: Field[int | None] = Field(property_id="dtd.CDXML.caption_color")
    caption_color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="dtd.CDXML.caption_color"
    )
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    runs: ChildCollection[TextRun] = ChildCollection(
        object_type="text_run",
        collection_name="runs",
    )
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )


class TextRun(CDXMLElement):
    __spec_id__: ClassVar[str] = "text_run"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="text_run.alpha")
    size: Field[float | None] = Field(property_id="text_run.size")
    font_id: Field[int | None] = Field(property_id="text_run.font_id")
    font_resource: ResourceRefField[Font | None] = ResourceRefField(property_id="text_run.font_id")
    face: Field[int | None] = Field(property_id="text_run.face")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    content: Field[str] = Field(property_id="text_run.content")


class ObjectTag(CDXMLElement):
    __spec_id__: ClassVar[str] = "object_tag"
    __slots__ = ()
    display_name: Field[str | None] = Field(property_id="dtd.objecttag.display_name")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    value: InputField[int | float | str, None] = InputField(property_id="dtd.objecttag.value")
    numeric_value = NumericValue(value)
    tracking: InputField[bool, None] = InputField(property_id="dtd.objecttag.tracking")
    tag_type: Field[TagType | None] = Field(property_id="dtd.objecttag.tag_type")
    positioning_type: InputField[PositioningType, None] = InputField(
        property_id="dtd.objecttag.positioning_type"
    )
    positioning_offset: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.objecttag.positioning_offset"
    )
    positioning_angle: Field[int | None] = Field(property_id="dtd.objecttag.positioning_angle")
    persistent: InputField[bool, None] = InputField(property_id="dtd.objecttag.persistent")
    name: Field[str] = Field(property_id="dtd.objecttag.name")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    texts: ChildCollection[Text] = ChildCollection(
        object_type="text",
        collection_name="texts",
    )


class CrossReference(CDXMLElement):
    __spec_id__: ClassVar[str] = "cross_reference"
    __slots__ = ()
    cross_reference_container: Field[str | None] = Field(
        property_id="dtd.crossreference.cross_reference_container"
    )
    cross_reference_sequence: Field[str] = Field(
        property_id="dtd.crossreference.cross_reference_sequence"
    )
    cross_reference_identifier: Field[str] = Field(
        property_id="dtd.crossreference.cross_reference_identifier"
    )
    cross_reference_document: Field[str | None] = Field(
        property_id="dtd.crossreference.cross_reference_document"
    )
    texts: ChildCollection[Text] = ChildCollection(
        object_type="text",
        collection_name="texts",
    )


class RegistryNumber(CDXMLElement):
    __spec_id__: ClassVar[str] = "registry_number"
    __slots__ = ()
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    registry_number: Field[str] = Field(property_id="dtd.regnum.registry_number")
    registry_authority: Field[str] = Field(property_id="dtd.regnum.registry_authority")


class Annotation(CDXMLElement):
    __spec_id__: ClassVar[str] = "annotation"
    __slots__ = ()
    content: Field[str | None] = Field(property_id="dtd.annotation.content")
    keyword: Field[str | None] = Field(property_id="dtd.annotation.keyword")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
