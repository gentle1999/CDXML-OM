# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Input records for parent-scoped creation."""

from typing import Required, TypedDict

from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.core.models import CDXMLElement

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


class SequenceValues(TypedDict, total=False):
    sequence_identifier: Required[str]


class PlasmidMapValues(TypedDict, total=False):
    ignore_warnings: bool | None
    alpha: float | None
    z: int | None
    visible: bool | None
    superseded_by: CDXMLElement | None
    ring_radius: float | None
    position: Point2D | tuple[float, float] | list[float] | None
    number_base_pairs: int | None
    margin_width: float | None
    line_width: float | None
    label_size: float | None
    label_font: int | None
    label_face: int | None
    id: int | None
    color: int | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    bold_width: float | None


class PlasmidRegionValues(TypedDict, total=False):
    line_width: float | None
    alpha: float | None
    z: int | None
    tail_3d: Point3D | tuple[float, float, float] | list[float] | None
    region_start: int | None
    region_offset: float | None
    region_end: int | None
    minor_axis_end_3d: Point3D | tuple[float, float, float] | list[float] | None
    major_axis_end_3d: Point3D | tuple[float, float, float] | list[float] | None
    line_type: LineType | None
    id: int | None
    head_size: float | None
    head_3d: Point3D | tuple[float, float, float] | list[float] | None
    fill_type: FillType | None
    fade_percent: float | None
    color: int | None
    center_3d: Point3D | tuple[float, float, float] | list[float] | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    arrow_shaft_spacing: float | None
    arrowhead_width: float | None
    arrowhead_type: ArrowheadType | None
    arrowhead_tail: ArrowheadSide | None
    arrowhead_head: ArrowheadSide | None
    arrowhead_center_size: float | None
    angular_size: int | float | None


class PlasmidMarkerValues(TypedDict, total=False):
    caption_justification: CaptionJustification | None
    value: int | float | str | None
    tag_type: TagType | None
    persistent: bool | None
    name: Required[str]
    marker_offset: float | None
    marker_angle: str | None
    positioning_type: PositioningType | None
    positioning_offset: Point2D | tuple[float, float] | list[float] | None
    id: int | None
    display_name: str | None
    color: int | None


class BioShapeValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    xyz: Point3D | tuple[float, float, float] | list[float] | None
    visible: bool | None
    superseded_by: CDXMLElement | None
    pipe_width: str | None
    neck_width: float | None
    neck_height: str | None
    minor_axis_end_3d: Point3D | tuple[float, float, float] | list[float] | None
    membrane_start_angle: str | None
    membrane_minor_axis_size: str | None
    membrane_major_axis_size: str | None
    membrane_end_angle: str | None
    membrane_element_size: str | None
    major_axis_end_3d: Point3D | tuple[float, float, float] | list[float] | None
    line_width: float | None
    line_type: LineType | None
    immunoglobulin_width: str | None
    immunoglobulin_height: str | None
    id: int | None
    helix_protein_extra: str | None
    hash_spacing: float | None
    golgi_width: str | None
    golgi_length: str | None
    golgi_height: str | None
    gprotein_upper_height: str | None
    gprotein_lower_height: str | None
    fill_type: FillType | None
    fade_percent: float | None
    enzyme_width: str | None
    enzyme_receptor_size: float | None
    enzyme_height: str | None
    dna_wave_width: str | None
    dna_wave_offset: str | None
    dna_wave_length: str | None
    dna_wave_height: str | None
    cylinder_width: str | None
    cylinder_height: str | None
    cylinder_distance: str | None
    color: int | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    bold_width: float | None
    bio_shape_type: BioShapeType | None
