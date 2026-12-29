# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Input records for parent-scoped creation."""

from collections.abc import Sequence as InputSequence
from typing import Required, TypedDict

from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.core.models import CDXMLElement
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


class GraphicValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    warning: str | None
    visible: bool | None
    tail_3d: Point3D | tuple[float, float, float] | list[float] | None
    symbol_type: SymbolType | None
    superseded_by: CDXMLElement | None
    rectangle_type: RectangleType | None
    shadow_size: str | None
    polymer_repeat_pattern: PolymerRepeatPattern | None
    polymer_flip_type: PolymerFlipType | None
    oval_type: OvalType | None
    orbital_type: OrbitalType | None
    minor_axis_end_3d: Point3D | tuple[float, float, float] | list[float] | None
    major_axis_end_3d: Point3D | tuple[float, float, float] | list[float] | None
    lip_size: int | None
    line_type: LineType | None
    line_width: float | None
    ignore_warnings: bool | None
    id: int | None
    head_size: float | None
    head_3d: Point3D | tuple[float, float, float] | list[float] | None
    hash_spacing: float | None
    graphic_type: GraphicType | None
    frame_type: int | None
    fade_percent: float | None
    corner_radius: int | None
    color: int | None
    center_3d: Point3D | tuple[float, float, float] | list[float] | None
    caption_size: float | None
    caption_font: int | None
    caption_face: int | None
    bracket_usage: BracketUsage | None
    bracket_type: BracketType | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    bold_width: float | None
    arrow_type: ArrowType | None
    angular_size: int | float | None
    bgcolor: int | None


class ArrowValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    warning: str | None
    visible: bool | None
    tail_3d: Point3D | tuple[float, float, float] | list[float] | None
    superseded_by: CDXMLElement | None
    no_go: NoGo | None
    minor_axis_end_3d: Point3D | tuple[float, float, float] | list[float] | None
    major_axis_end_3d: Point3D | tuple[float, float, float] | list[float] | None
    line_width: float | None
    line_type: LineType | None
    ignore_warnings: bool | None
    id: int | None
    head_size: float | None
    head_3d: Point3D | tuple[float, float, float] | list[float] | None
    hash_spacing: float | None
    fill_type: FillType | None
    fade_percent: float | None
    dipole: bool | None
    color: int | None
    center_3d: Point3D | tuple[float, float, float] | list[float] | None
    caption_size: float | None
    caption_font: int | None
    caption_face: int | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    bold_width: float | None
    arrow_target: CDXMLElement | None
    arrow_source: CDXMLElement | None
    arrow_shaft_spacing: float | None
    arrowhead_type: ArrowheadType | None
    arrowhead_tail: ArrowheadSide | None
    arrowhead_width: float | None
    arrowhead_head: ArrowheadSide | None
    arrowhead_center_size: float | None
    arrow_equilibrium_ratio: float | None
    angular_size: int | float | None


class CurveValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    warning: str | None
    visible: bool | None
    superseded_by: CDXMLElement | None
    line_width: float | None
    line_type: LineType | None
    ignore_warnings: bool | None
    id: int | None
    head_width: int | None
    head_size: float | None
    head_center_size: int | None
    hash_spacing: float | None
    fill_type: FillType | None
    fade_percent: float | None
    curve_type: int | None
    curve_spacing: int | None
    curve_points_3d: tuple[Point3D, ...] | None
    curve_points: tuple[Point2D, ...] | None
    closed: bool | None
    color: int | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    bold_width: float | None
    arrowhead_type: ArrowheadType | None
    arrowhead_tail: ArrowheadSide | None
    arrowhead_head: ArrowheadSide | None
    bgcolor: int | None


class GeometryValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    superseded_by: CDXMLElement | None
    relation_value: float | None
    name: str | None
    line_width: float | None
    id: int | None
    geometric_feature: GeometricFeature | None
    color: int | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    basis_objects: InputSequence[CDXMLElement] | None
    label_size: float | None
    label_font: int | None
    label_face: int | None
    label_color: int | None
    bond_length: float | None
    point_is_directed: bool | None


class ConstraintValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    superseded_by: CDXMLElement | None
    point_is_directed: bool | None
    name: str | None
    line_width: float | None
    ignore_unconnected_atoms: bool | None
    id: int | None
    hash_spacing: float | None
    dihedral_is_chiral: bool | None
    constraint_type: ConstraintType | None
    constraint_min: float | None
    constraint_max: float | None
    color: int | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    basis_objects: InputSequence[CDXMLElement] | None
    label_size: float | None
    label_font: int | None
    label_face: int | None
    label_color: int | None
    bond_length: float | None


class EmbeddedObjectValues(TypedDict, total=False):
    ignore_warnings: bool | None
    alpha: float | None
    z: int | None
    windows_metafile: str | None
    uncompressed_windows_metafile_size: str | None
    uncompressed_ole_object_size: str | None
    uncompressed_enhanced_metafile_size: str | None
    tiff: str | None
    superseded_by: CDXMLElement | None
    rotation_angle: float | None
    png: bytes | None
    pdf: str | None
    ole_object: str | None
    mac_pict: str | None
    jpeg: str | None
    id: int | None
    gif: str | None
    enhanced_metafile: str | None
    edition_alias: str | None
    edition: str | None
    compressed_windows_metafile: str | None
    compressed_ole_object: str | None
    compressed_enhanced_metafile: str | None
    color: int | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    bmp: str | None
    bgcolor: int | None


class RepresentValues(TypedDict, total=False):
    attribute_id: Required[RepresentAttribute]
    object_reference: Required[CDXMLElement]
