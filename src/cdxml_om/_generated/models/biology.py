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
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.resources import BuiltinColor
from cdxml_om.core.views import NumericValue

from ..enums import (
    ArrowheadSide,
    ArrowheadType,
    BioShapeType,
    CaptionJustification,
    FillType,
    LineType,
    PositioningType,
    TagType,
)
from .drawing import Arrow, Curve, Graphic
from .resources import Color, Font
from .text import Annotation, ObjectTag, Text


class Sequence(CDXMLElement):
    __spec_id__: ClassVar[str] = "sequence"
    __slots__ = ()
    sequence_identifier: Field[str] = Field(property_id="dtd.sequence.sequence_identifier")
    texts: ChildCollection[Text] = ChildCollection(
        object_type="text",
        collection_name="texts",
    )


class PlasmidMap(CDXMLElement):
    __spec_id__: ClassVar[str] = "plasmid_map"
    __slots__ = ()
    ignore_warnings: InputField[bool, None] = InputField(property_id="text.ignore_warnings")
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    ring_radius: Field[float | None] = Field(property_id="dtd.plasmidmap.ring_radius")
    position: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="node.position"
    )
    number_base_pairs: Field[int | None] = Field(property_id="dtd.plasmidmap.number_base_pairs")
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
    plasmid_regions: ChildCollection[PlasmidRegion] = ChildCollection(
        object_type="plasmid_region",
        collection_name="plasmid_regions",
    )
    plasmid_markers: ChildCollection[PlasmidMarker] = ChildCollection(
        object_type="plasmid_marker",
        collection_name="plasmid_markers",
    )
    texts: ChildCollection[Text] = ChildCollection(
        object_type="text",
        collection_name="texts",
    )
    graphics: ChildCollection[Graphic] = ChildCollection(
        object_type="graphic",
        collection_name="graphics",
    )


class PlasmidRegion(CDXMLElement):
    __spec_id__: ClassVar[str] = "plasmid_region"
    __slots__ = ()
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    tail_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = InputField(
        property_id="arrow.tail_3d"
    )
    region_start: Field[int | None] = Field(property_id="dtd.plasmidregion.region_start")
    region_offset: Field[float | None] = Field(property_id="dtd.plasmidregion.region_offset")
    region_end: Field[int | None] = Field(property_id="dtd.plasmidregion.region_end")
    minor_axis_end_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = (
        InputField(property_id="dtd.arrow.minor_axis_end3_d")
    )
    major_axis_end_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = (
        InputField(property_id="dtd.arrow.major_axis_end3_d")
    )
    line_type: Field[LineType | None] = Field(property_id="dtd.graphic.line_type")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    head_size: Field[float | None] = Field(property_id="arrow.head_size")
    head_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = InputField(
        property_id="arrow.head_3d"
    )
    fill_type: Field[FillType | None] = Field(property_id="arrow.fill_type")
    fade_percent: Field[float | None] = Field(property_id="dtd.graphic.fade_percent")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    center_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = InputField(
        property_id="dtd.plasmidregion.center3_d"
    )
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    arrow_shaft_spacing: Field[float | None] = Field(property_id="dtd.arrow.arrow_shaft_spacing")
    arrowhead_width: Field[float | None] = Field(property_id="dtd.plasmidregion.arrowhead_width")
    arrowhead_type: Field[ArrowheadType | None] = Field(property_id="arrow.arrowhead_type")
    arrowhead_tail: Field[ArrowheadSide | None] = Field(property_id="arrow.arrowhead_tail")
    arrowhead_head: Field[ArrowheadSide | None] = Field(property_id="arrow.arrowhead_head")
    arrowhead_center_size: Field[float | None] = Field(
        property_id="dtd.arrow.arrowhead_center_size"
    )
    angular_size: Field[int | float | None] = Field(property_id="dtd.graphic.angular_size")
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )
    plasmid_markers: ChildCollection[PlasmidMarker] = ChildCollection(
        object_type="plasmid_marker",
        collection_name="plasmid_markers",
    )


class PlasmidMarker(CDXMLElement):
    __spec_id__: ClassVar[str] = "plasmid_marker"
    __slots__ = ()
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
    positioning_type: InputField[PositioningType, None] = InputField(
        property_id="dtd.objecttag.positioning_type"
    )
    positioning_offset: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.objecttag.positioning_offset"
    )
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    display_name: Field[str | None] = Field(property_id="dtd.objecttag.display_name")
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


class BioShape(CDXMLElement):
    __spec_id__: ClassVar[str] = "bio_shape"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    xyz: InputField[Point3D | None, tuple[float, float, float] | list[float]] = InputField(
        property_id="dtd.n.xyz"
    )
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    pipe_width: Field[str | None] = Field(property_id="dtd.bioshape.pipe_width")
    neck_width: Field[float | None] = Field(property_id="dtd.bioshape.neck_width")
    neck_height: Field[str | None] = Field(property_id="dtd.bioshape.neck_height")
    minor_axis_end_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = (
        InputField(property_id="dtd.arrow.minor_axis_end3_d")
    )
    membrane_start_angle: Field[str | None] = Field(property_id="dtd.bioshape.membrane_start_angle")
    membrane_minor_axis_size: Field[str | None] = Field(
        property_id="dtd.bioshape.membrane_minor_axis_size"
    )
    membrane_major_axis_size: Field[str | None] = Field(
        property_id="dtd.bioshape.membrane_major_axis_size"
    )
    membrane_end_angle: Field[str | None] = Field(property_id="dtd.bioshape.membrane_end_angle")
    membrane_element_size: Field[str | None] = Field(
        property_id="dtd.bioshape.membrane_element_size"
    )
    major_axis_end_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = (
        InputField(property_id="dtd.arrow.major_axis_end3_d")
    )
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    line_type: Field[LineType | None] = Field(property_id="dtd.graphic.line_type")
    immunoglobulin_width: Field[str | None] = Field(property_id="dtd.bioshape.immunoglobin_width")
    immunoglobulin_height: Field[str | None] = Field(property_id="dtd.bioshape.immunoglobin_height")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    helix_protein_extra: Field[str | None] = Field(property_id="dtd.bioshape.helix_protein_extra")
    hash_spacing: Field[float | None] = Field(property_id="dtd.CDXML.hash_spacing")
    golgi_width: Field[str | None] = Field(property_id="dtd.bioshape.golgi_width")
    golgi_length: Field[str | None] = Field(property_id="dtd.bioshape.golgi_length")
    golgi_height: Field[str | None] = Field(property_id="dtd.bioshape.golgi_height")
    gprotein_upper_height: Field[str | None] = Field(
        property_id="dtd.bioshape.gprotein_upper_height"
    )
    gprotein_lower_height: Field[str | None] = Field(
        property_id="dtd.bioshape.gprotein_lower_height"
    )
    fill_type: Field[FillType | None] = Field(property_id="arrow.fill_type")
    fade_percent: Field[float | None] = Field(property_id="dtd.graphic.fade_percent")
    enzyme_width: Field[str | None] = Field(property_id="dtd.bioshape.enzyme_width")
    enzyme_receptor_size: Field[float | None] = Field(
        property_id="dtd.bioshape.enzyme_receptor_size"
    )
    enzyme_height: Field[str | None] = Field(property_id="dtd.bioshape.enzyme_height")
    dna_wave_width: Field[str | None] = Field(property_id="dtd.bioshape.dna_wave_width")
    dna_wave_offset: Field[str | None] = Field(property_id="dtd.bioshape.dna_wave_offset")
    dna_wave_length: Field[str | None] = Field(property_id="dtd.bioshape.dna_wave_length")
    dna_wave_height: Field[str | None] = Field(property_id="dtd.bioshape.dna_wave_height")
    cylinder_width: Field[str | None] = Field(property_id="dtd.bioshape.cylinder_width")
    cylinder_height: Field[str | None] = Field(property_id="dtd.bioshape.cylinder_height")
    cylinder_distance: Field[str | None] = Field(property_id="dtd.bioshape.cylinder_distance")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    bold_width: Field[float | None] = Field(property_id="dtd.CDXML.bold_width")
    bio_shape_type: Field[BioShapeType | None] = Field(property_id="dtd.bioshape.bio_shape_type")
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )
    curves: ChildCollection[Curve] = ChildCollection(
        object_type="curve",
        collection_name="curves",
    )
