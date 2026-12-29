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
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.resources import BuiltinColor
from cdxml_om.core.values import OvalType, RectangleType, RepresentAttribute

from ..enums import (
    ArrowheadSide,
    ArrowheadType,
    ArrowType,
    BracketType,
    BracketUsage,
    ConstraintType,
    FillType,
    GeometricFeature,
    GraphicType,
    LineType,
    NoGo,
    OrbitalType,
    PolymerFlipType,
    PolymerRepeatPattern,
    SymbolType,
)
from .resources import Color, Font
from .text import Annotation, ObjectTag, Text


class Graphic(CDXMLElement):
    __spec_id__: ClassVar[str] = "graphic"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    warning: Field[str | None] = Field(property_id="dtd.t.warning")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    tail_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = InputField(
        property_id="arrow.tail_3d"
    )
    symbol_type: Field[SymbolType | None] = Field(property_id="dtd.graphic.symbol_type")
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    rectangle_type: Field[RectangleType | None] = Field(property_id="dtd.graphic.rectangle_type")
    shadow_size: Field[str | None] = Field(property_id="dtd.graphic.shadow_size")
    polymer_repeat_pattern: Field[PolymerRepeatPattern | None] = Field(
        property_id="dtd.graphic.polymer_repeat_pattern"
    )
    polymer_flip_type: Field[PolymerFlipType | None] = Field(
        property_id="dtd.graphic.polymer_flip_type"
    )
    oval_type: Field[OvalType | None] = Field(property_id="dtd.graphic.oval_type")
    orbital_type: Field[OrbitalType | None] = Field(property_id="dtd.graphic.orbital_type")
    minor_axis_end_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = (
        InputField(property_id="dtd.arrow.minor_axis_end3_d")
    )
    major_axis_end_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = (
        InputField(property_id="dtd.arrow.major_axis_end3_d")
    )
    lip_size: Field[int | None] = Field(property_id="dtd.graphic.lip_size")
    line_type: Field[LineType | None] = Field(property_id="dtd.graphic.line_type")
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    ignore_warnings: InputField[bool, None] = InputField(property_id="text.ignore_warnings")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    head_size: Field[float | None] = Field(property_id="arrow.head_size")
    head_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = InputField(
        property_id="arrow.head_3d"
    )
    hash_spacing: Field[float | None] = Field(property_id="dtd.CDXML.hash_spacing")
    graphic_type: InputField[GraphicType, None] = InputField(property_id="graphic.graphic_type")
    frame_type: Field[int | None] = Field(property_id="dtd.graphic.frame_type")
    fade_percent: Field[float | None] = Field(property_id="dtd.graphic.fade_percent")
    corner_radius: Field[int | None] = Field(property_id="dtd.graphic.corner_radius")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    center_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = InputField(
        property_id="dtd.plasmidregion.center3_d"
    )
    caption_size: Field[float | None] = Field(property_id="dtd.CDXML.caption_size")
    caption_font: Field[int | None] = Field(property_id="dtd.CDXML.caption_font")
    caption_font_resource: ResourceRefField[Font | None] = ResourceRefField(
        property_id="dtd.CDXML.caption_font"
    )
    caption_face: Field[int | None] = Field(property_id="dtd.CDXML.caption_face")
    bracket_usage: Field[BracketUsage | None] = Field(property_id="dtd.graphic.bracket_usage")
    bracket_type: Field[BracketType | None] = Field(property_id="dtd.graphic.bracket_type")
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    bold_width: Field[float | None] = Field(property_id="dtd.CDXML.bold_width")
    arrow_type: Field[ArrowType | None] = Field(property_id="dtd.graphic.arrow_type")
    angular_size: Field[int | float | None] = Field(property_id="dtd.graphic.angular_size")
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
    representations: ChildCollection[Represent] = ChildCollection(
        object_type="represent",
        collection_name="representations",
    )
    texts: ChildCollection[Text] = ChildCollection(
        object_type="text",
        collection_name="texts",
    )


class Arrow(CDXMLElement):
    __spec_id__: ClassVar[str] = "arrow"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    warning: Field[str | None] = Field(property_id="dtd.t.warning")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    tail_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = InputField(
        property_id="arrow.tail_3d"
    )
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    no_go: Field[NoGo | None] = Field(property_id="dtd.arrow.no_go")
    minor_axis_end_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = (
        InputField(property_id="dtd.arrow.minor_axis_end3_d")
    )
    major_axis_end_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = (
        InputField(property_id="dtd.arrow.major_axis_end3_d")
    )
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    line_type: Field[LineType | None] = Field(property_id="dtd.graphic.line_type")
    ignore_warnings: InputField[bool, None] = InputField(property_id="text.ignore_warnings")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    head_size: Field[float | None] = Field(property_id="arrow.head_size")
    head_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = InputField(
        property_id="arrow.head_3d"
    )
    hash_spacing: Field[float | None] = Field(property_id="dtd.CDXML.hash_spacing")
    fill_type: Field[FillType | None] = Field(property_id="arrow.fill_type")
    fade_percent: Field[float | None] = Field(property_id="dtd.graphic.fade_percent")
    dipole: InputField[bool, None] = InputField(property_id="dtd.arrow.dipole")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    center_3d: InputField[Point3D | None, tuple[float, float, float] | list[float]] = InputField(
        property_id="dtd.plasmidregion.center3_d"
    )
    caption_size: Field[float | None] = Field(property_id="dtd.CDXML.caption_size")
    caption_font: Field[int | None] = Field(property_id="dtd.CDXML.caption_font")
    caption_font_resource: ResourceRefField[Font | None] = ResourceRefField(
        property_id="dtd.CDXML.caption_font"
    )
    caption_face: Field[int | None] = Field(property_id="dtd.CDXML.caption_face")
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    bold_width: Field[float | None] = Field(property_id="dtd.CDXML.bold_width")
    arrow_target: RefField[CDXMLElement | None] = RefField(property_id="dtd.arrow.arrow_target")
    arrow_source: RefField[CDXMLElement | None] = RefField(property_id="dtd.arrow.arrow_source")
    arrow_shaft_spacing: Field[float | None] = Field(property_id="dtd.arrow.arrow_shaft_spacing")
    arrowhead_type: Field[ArrowheadType | None] = Field(property_id="arrow.arrowhead_type")
    arrowhead_tail: Field[ArrowheadSide | None] = Field(property_id="arrow.arrowhead_tail")
    arrowhead_width: Field[float | None] = Field(property_id="dtd.plasmidregion.arrowhead_width")
    arrowhead_head: Field[ArrowheadSide | None] = Field(property_id="arrow.arrowhead_head")
    arrowhead_center_size: Field[float | None] = Field(
        property_id="dtd.arrow.arrowhead_center_size"
    )
    arrow_equilibrium_ratio: Field[float | None] = Field(
        property_id="dtd.arrow.arrow_equilibrium_ratio"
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


class Curve(CDXMLElement):
    __spec_id__: ClassVar[str] = "curve"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    warning: Field[str | None] = Field(property_id="dtd.t.warning")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    line_type: Field[LineType | None] = Field(property_id="dtd.graphic.line_type")
    ignore_warnings: InputField[bool, None] = InputField(property_id="text.ignore_warnings")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    head_width: Field[int | None] = Field(property_id="dtd.curve.head_width")
    head_size: Field[float | None] = Field(property_id="arrow.head_size")
    head_center_size: Field[int | None] = Field(property_id="dtd.curve.head_center_size")
    hash_spacing: Field[float | None] = Field(property_id="dtd.CDXML.hash_spacing")
    fill_type: Field[FillType | None] = Field(property_id="arrow.fill_type")
    fade_percent: Field[float | None] = Field(property_id="dtd.graphic.fade_percent")
    curve_type: Field[int | None] = Field(property_id="dtd.curve.curve_type")
    curve_spacing: Field[int | None] = Field(property_id="dtd.curve.curve_spacing")
    curve_points_3d: Field[tuple[Point3D, ...] | None] = Field(
        property_id="dtd.curve.curve_points3_d"
    )
    curve_points: Field[tuple[Point2D, ...] | None] = Field(property_id="dtd.curve.curve_points")
    closed: InputField[bool, None] = InputField(property_id="dtd.curve.closed")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    bold_width: Field[float | None] = Field(property_id="dtd.CDXML.bold_width")
    arrowhead_type: Field[ArrowheadType | None] = Field(property_id="dtd.curve.arrowhead_type")
    arrowhead_tail: Field[ArrowheadSide | None] = Field(property_id="dtd.curve.arrowhead_tail")
    arrowhead_head: Field[ArrowheadSide | None] = Field(property_id="dtd.curve.arrowhead_head")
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


class Geometry(CDXMLElement):
    __spec_id__: ClassVar[str] = "geometry"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    relation_value: Field[float | None] = Field(property_id="dtd.geometry.relation_value")
    name: Field[str | None] = Field(property_id="dtd.CDXML.name")
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    geometric_feature: InputField[GeometricFeature, None] = InputField(
        property_id="dtd.geometry.geometric_feature"
    )
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    basis_objects: RefListField[CDXMLElement] = RefListField(
        property_id="dtd.geometry.basis_objects"
    )
    label_size: Field[float | None] = Field(property_id="dtd.CDXML.label_size")
    label_font: Field[int | None] = Field(property_id="dtd.CDXML.label_font")
    label_font_resource: ResourceRefField[Font | None] = ResourceRefField(
        property_id="dtd.CDXML.label_font"
    )
    label_face: Field[int | None] = Field(property_id="dtd.CDXML.label_face")
    label_color: Field[int | None] = Field(property_id="dtd.CDXML.label_color")
    label_color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="dtd.CDXML.label_color"
    )
    bond_length: Field[float | None] = Field(property_id="dtd.CDXML.bond_length")
    point_is_directed: Field[bool | None] = Field(property_id="sdk.geometry.point_is_directed")
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )


class Constraint(CDXMLElement):
    __spec_id__: ClassVar[str] = "constraint"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    point_is_directed: InputField[bool, None] = InputField(
        property_id="dtd.constraint.point_is_directed"
    )
    name: Field[str | None] = Field(property_id="dtd.CDXML.name")
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    ignore_unconnected_atoms: InputField[bool, None] = InputField(
        property_id="dtd.constraint.ignore_unconnected_atoms"
    )
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    hash_spacing: Field[float | None] = Field(property_id="dtd.CDXML.hash_spacing")
    dihedral_is_chiral: InputField[bool, None] = InputField(
        property_id="dtd.constraint.dihedral_is_chiral"
    )
    constraint_type: InputField[ConstraintType, None] = InputField(
        property_id="dtd.constraint.constraint_type"
    )
    constraint_min: Field[float | None] = Field(property_id="dtd.constraint.constraint_min")
    constraint_max: Field[float | None] = Field(property_id="dtd.constraint.constraint_max")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    basis_objects: RefListField[CDXMLElement] = RefListField(
        property_id="dtd.geometry.basis_objects"
    )
    label_size: Field[float | None] = Field(property_id="dtd.CDXML.label_size")
    label_font: Field[int | None] = Field(property_id="dtd.CDXML.label_font")
    label_font_resource: ResourceRefField[Font | None] = ResourceRefField(
        property_id="dtd.CDXML.label_font"
    )
    label_face: Field[int | None] = Field(property_id="dtd.CDXML.label_face")
    label_color: Field[int | None] = Field(property_id="dtd.CDXML.label_color")
    label_color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="dtd.CDXML.label_color"
    )
    bond_length: Field[float | None] = Field(property_id="dtd.CDXML.bond_length")
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )


class EmbeddedObject(CDXMLElement):
    __spec_id__: ClassVar[str] = "embedded_object"
    __slots__ = ()
    ignore_warnings: InputField[bool, None] = InputField(property_id="text.ignore_warnings")
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    windows_metafile: Field[str | None] = Field(property_id="dtd.embeddedobject.windows_metafile")
    uncompressed_windows_metafile_size: Field[str | None] = Field(
        property_id="dtd.embeddedobject.uncompressed_windows_metafile_size"
    )
    uncompressed_ole_object_size: Field[str | None] = Field(
        property_id="dtd.embeddedobject.uncompressed_ole_object_size"
    )
    uncompressed_enhanced_metafile_size: Field[str | None] = Field(
        property_id="dtd.embeddedobject.uncompressed_enhanced_metafile_size"
    )
    tiff: Field[str | None] = Field(property_id="dtd.embeddedobject.tiff")
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    rotation_angle: Field[float | None] = Field(property_id="dtd.t.rotation_angle")
    png: Field[bytes | None] = Field(property_id="dtd.embeddedobject.png")
    pdf: Field[str | None] = Field(property_id="dtd.embeddedobject.pdf")
    ole_object: Field[str | None] = Field(property_id="dtd.embeddedobject.ole_object")
    mac_pict: Field[str | None] = Field(property_id="dtd.embeddedobject.mac_pict")
    jpeg: Field[str | None] = Field(property_id="dtd.embeddedobject.jpeg")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    gif: Field[str | None] = Field(property_id="dtd.embeddedobject.gif")
    enhanced_metafile: Field[str | None] = Field(property_id="dtd.embeddedobject.enhanced_metafile")
    edition_alias: Field[str | None] = Field(property_id="dtd.embeddedobject.edition_alias")
    edition: Field[str | None] = Field(property_id="dtd.embeddedobject.edition")
    compressed_windows_metafile: Field[str | None] = Field(
        property_id="dtd.embeddedobject.compressed_windows_metafile"
    )
    compressed_ole_object: Field[str | None] = Field(
        property_id="dtd.embeddedobject.compressed_ole_object"
    )
    compressed_enhanced_metafile: Field[str | None] = Field(
        property_id="dtd.embeddedobject.compressed_enhanced_metafile"
    )
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    bmp: Field[str | None] = Field(property_id="dtd.embeddedobject.bmp")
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


class Represent(CDXMLElement):
    __spec_id__: ClassVar[str] = "represent"
    __slots__ = ()
    attribute_id: Field[RepresentAttribute] = Field(property_id="dtd.represent.attribute_id")
    object_reference: RefField[CDXMLElement] = RefField(
        property_id="dtd.represent.object_reference"
    )
