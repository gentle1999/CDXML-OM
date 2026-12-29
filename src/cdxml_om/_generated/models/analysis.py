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
from cdxml_om.core.values import CaptionLineHeight
from cdxml_om.core.views import NumericValue, SpectrumSamples

from ..enums import CaptionJustification, SpectrumClass, SpectrumXType, SpectrumYType, TagType
from .drawing import Arrow, Curve, EmbeddedObject
from .resources import Color, Font
from .text import Annotation, ObjectTag, Text


class Spectrum(CDXMLElement):
    __spec_id__: ClassVar[str] = "spectrum"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    warning: Field[str | None] = Field(property_id="dtd.t.warning")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    y_type: InputField[SpectrumYType, None] = InputField(property_id="dtd.spectrum.y_type")
    y_scale: InputField[float, None] = InputField(property_id="dtd.spectrum.y_scale")
    y_low: InputField[float, None] = InputField(property_id="dtd.spectrum.y_low")
    y_axis_label: Field[str | None] = Field(property_id="dtd.spectrum.y_axis_label")
    x_type: InputField[SpectrumXType, None] = InputField(property_id="dtd.spectrum.x_type")
    x_spacing: Field[float | None] = Field(property_id="dtd.spectrum.x_spacing")
    x_low: Field[float | None] = Field(property_id="dtd.spectrum.x_low")
    x_axis_label: Field[str | None] = Field(property_id="dtd.spectrum.x_axis_label")
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    label_size: Field[float | None] = Field(property_id="dtd.CDXML.label_size")
    label_font: Field[int | None] = Field(property_id="dtd.CDXML.label_font")
    label_font_resource: ResourceRefField[Font | None] = ResourceRefField(
        property_id="dtd.CDXML.label_font"
    )
    label_face: Field[int | None] = Field(property_id="dtd.CDXML.label_face")
    ignore_warnings: InputField[bool, None] = InputField(property_id="text.ignore_warnings")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    class_name: InputField[SpectrumClass, None] = InputField(property_id="dtd.spectrum.class_name")
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    bold_width: Field[float | None] = Field(property_id="dtd.CDXML.bold_width")
    data: InputField[str, tuple[float, ...] | list[float] | None] = InputField(
        property_id="spectrum.data"
    )
    samples = SpectrumSamples(data)
    bgcolor: Field[int | None] = Field(property_id="dtd.CDXML.bgcolor")
    bgcolor_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="dtd.CDXML.bgcolor"
    )
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )


class TLCPlate(CDXMLElement):
    __spec_id__: ClassVar[str] = "tlc_plate"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    transparent: InputField[bool, None] = InputField(property_id="dtd.tlcplate.transparent")
    top_right: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.tlcplate.top_right"
    )
    top_left: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.tlcplate.top_left"
    )
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    solvent_front_fraction: Field[float | None] = Field(
        property_id="dtd.tlcplate.solvent_front_fraction"
    )
    show_solvent_front: InputField[bool, None] = InputField(
        property_id="dtd.tlcplate.show_solvent_front"
    )
    show_side_ticks: InputField[bool, None] = InputField(property_id="dtd.tlcplate.show_side_ticks")
    show_origin: InputField[bool, None] = InputField(property_id="dtd.tlcplate.show_origin")
    show_borders: InputField[bool, None] = InputField(property_id="dtd.tlcplate.show_borders")
    origin_fraction: Field[float | None] = Field(property_id="dtd.tlcplate.origin_fraction")
    margin_width: Field[float | None] = Field(property_id="dtd.CDXML.margin_width")
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    label_size: Field[float | None] = Field(property_id="dtd.CDXML.label_size")
    label_font: Field[int | None] = Field(property_id="dtd.CDXML.label_font")
    label_font_resource: ResourceRefField[Font | None] = ResourceRefField(
        property_id="dtd.CDXML.label_font"
    )
    label_face: Field[int | None] = Field(property_id="dtd.CDXML.label_face")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    hash_spacing: Field[float | None] = Field(property_id="dtd.CDXML.hash_spacing")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    bottom_right: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.tlcplate.bottom_right"
    )
    bottom_left: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.tlcplate.bottom_left"
    )
    bold_width: Field[float | None] = Field(property_id="dtd.CDXML.bold_width")
    bgcolor: Field[int | None] = Field(property_id="dtd.CDXML.bgcolor")
    bgcolor_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="dtd.CDXML.bgcolor"
    )
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )
    tlc_lanes: ChildCollection[TLCLane] = ChildCollection(
        object_type="tlc_lane",
        collection_name="tlc_lanes",
    )


class TLCLane(CDXMLElement):
    __spec_id__: ClassVar[str] = "tlc_lane"
    __slots__ = ()
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )
    tlc_spots: ChildCollection[TLCSpot] = ChildCollection(
        object_type="tlc_spot",
        collection_name="tlc_spots",
    )


class TLCSpot(CDXMLElement):
    __spec_id__: ClassVar[str] = "tlc_spot"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    width: Field[float | None] = Field(property_id="dtd.page.width")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    tail_value: Field[float | None] = Field(property_id="dtd.tlcspot.tail_value")
    show_rf: InputField[bool, None] = InputField(property_id="dtd.tlcspot.show_rf")
    rf: Field[float | None] = Field(property_id="dtd.tlcspot.rf")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    height: Field[float | None] = Field(property_id="dtd.page.height")
    curve_type: Field[int | None] = Field(property_id="dtd.curve.curve_type")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )
    embedded_objects: ChildCollection[EmbeddedObject] = ChildCollection(
        object_type="embedded_object",
        collection_name="embedded_objects",
    )


class GEPPlate(CDXMLElement):
    __spec_id__: ClassVar[str] = "gep_plate"
    __slots__ = ()
    axis_width: Field[str | None] = Field(property_id="dtd.gepplate.axis_width")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    unit_id: Field[str | None] = Field(property_id="dtd.gepplate.unit_id")
    transparent: InputField[bool, None] = InputField(property_id="dtd.tlcplate.transparent")
    top_right: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.tlcplate.top_right"
    )
    top_left: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.tlcplate.top_left"
    )
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    start_range: Field[str | None] = Field(property_id="dtd.gepplate.start_range")
    show_scale: InputField[bool, None] = InputField(property_id="dtd.gepplate.show_scale")
    show_borders: InputField[bool, None] = InputField(property_id="dtd.tlcplate.show_borders")
    margin_width: Field[float | None] = Field(property_id="dtd.CDXML.margin_width")
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    label_text: Field[str | None] = Field(property_id="dtd.gepplate.label_text")
    label_size: Field[float | None] = Field(property_id="dtd.CDXML.label_size")
    labels_angle: Field[str | None] = Field(property_id="dtd.gepplate.labels_angle")
    label_font: Field[int | None] = Field(property_id="dtd.CDXML.label_font")
    label_font_resource: ResourceRefField[Font | None] = ResourceRefField(
        property_id="dtd.CDXML.label_font"
    )
    label_face: Field[int | None] = Field(property_id="dtd.CDXML.label_face")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    hash_spacing: Field[float | None] = Field(property_id="dtd.CDXML.hash_spacing")
    end_range: Field[str | None] = Field(property_id="dtd.gepplate.end_range")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    bottom_right: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.tlcplate.bottom_right"
    )
    bottom_left: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.tlcplate.bottom_left"
    )
    bold_width: Field[float | None] = Field(property_id="dtd.CDXML.bold_width")
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )
    gep_lanes: ChildCollection[GEPLane] = ChildCollection(
        object_type="gep_lane",
        collection_name="gep_lanes",
    )


class GEPLane(CDXMLElement):
    __spec_id__: ClassVar[str] = "gep_lane"
    __slots__ = ()
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    label_text: Field[str | None] = Field(property_id="dtd.gepplate.label_text")
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )
    gep_bands: ChildCollection[GEPBand] = ChildCollection(
        object_type="gep_band",
        collection_name="gep_bands",
    )
    texts: ChildCollection[Text] = ChildCollection(
        object_type="text",
        collection_name="texts",
    )


class GEPBand(CDXMLElement):
    __spec_id__: ClassVar[str] = "gep_band"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    width: Field[float | None] = Field(property_id="dtd.page.width")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    show_value: InputField[bool, None] = InputField(property_id="dtd.gepband.show_value")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    height: Field[float | None] = Field(property_id="dtd.page.height")
    curve_type: Field[int | None] = Field(property_id="dtd.curve.curve_type")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    band_value: Field[str | None] = Field(property_id="dtd.gepband.band_value")
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )
    embedded_objects: ChildCollection[EmbeddedObject] = ChildCollection(
        object_type="embedded_object",
        collection_name="embedded_objects",
    )
    markers: ChildCollection[Marker] = ChildCollection(
        object_type="marker",
        collection_name="markers",
    )


class Marker(CDXMLElement):
    __spec_id__: ClassVar[str] = "marker"
    __slots__ = ()
    caption_line_height: Field[CaptionLineHeight | None] = Field(
        property_id="dtd.CDXML.caption_line_height"
    )
    caption_justification: InputField[CaptionJustification, None] = InputField(
        property_id="dtd.CDXML.caption_justification"
    )
    value: InputField[int | float | str, None] = InputField(property_id="dtd.objecttag.value")
    numeric_value = NumericValue(value)
    tag_type: Field[TagType | None] = Field(property_id="dtd.objecttag.tag_type")
    persistent: InputField[bool, None] = InputField(property_id="dtd.objecttag.persistent")
    name: Field[str] = Field(property_id="dtd.objecttag.name")
    marker_offset: Field[float | None] = Field(property_id="dtd.marker.marker_offset")
    marker_angle: Field[str | None] = Field(property_id="dtd.marker.marker_angle")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    display_name: Field[str | None] = Field(property_id="dtd.objecttag.display_name")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )
    texts: ChildCollection[Text] = ChildCollection(
        object_type="text",
        collection_name="texts",
    )
    curves: ChildCollection[Curve] = ChildCollection(
        object_type="curve",
        collection_name="curves",
    )
    arrows: ChildCollection[Arrow] = ChildCollection(
        object_type="arrow",
        collection_name="arrows",
    )
