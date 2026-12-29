# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Input records for parent-scoped creation."""

from typing import Required, TypedDict

from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.values import CaptionLineHeight

from ..enums import CaptionJustification, SpectrumClass, SpectrumXType, SpectrumYType, TagType


class SpectrumValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    warning: str | None
    visible: bool | None
    y_type: SpectrumYType | None
    y_scale: float | None
    y_low: float | None
    y_axis_label: str | None
    x_type: SpectrumXType | None
    x_spacing: float | None
    x_low: float | None
    x_axis_label: str | None
    superseded_by: CDXMLElement | None
    line_width: float | None
    label_size: float | None
    label_font: int | None
    label_face: int | None
    ignore_warnings: bool | None
    id: int | None
    color: int | None
    class_name: SpectrumClass | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    bold_width: float | None
    data: str | tuple[float, ...] | list[float] | None
    bgcolor: int | None


class TLCPlateValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    visible: bool | None
    transparent: bool | None
    top_right: Point2D | tuple[float, float] | list[float] | None
    top_left: Point2D | tuple[float, float] | list[float] | None
    superseded_by: CDXMLElement | None
    solvent_front_fraction: float | None
    show_solvent_front: bool | None
    show_side_ticks: bool | None
    show_origin: bool | None
    show_borders: bool | None
    origin_fraction: float | None
    margin_width: float | None
    line_width: float | None
    label_size: float | None
    label_font: int | None
    label_face: int | None
    id: int | None
    hash_spacing: float | None
    color: int | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    bottom_right: Point2D | tuple[float, float] | list[float] | None
    bottom_left: Point2D | tuple[float, float] | list[float] | None
    bold_width: float | None
    bgcolor: int | None


class TLCLaneValues(TypedDict, total=False):
    id: int | None
    visible: bool | None


class TLCSpotValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    width: float | None
    visible: bool | None
    tail_value: float | None
    show_rf: bool | None
    rf: float | None
    id: int | None
    height: float | None
    curve_type: int | None
    color: int | None


class GEPPlateValues(TypedDict, total=False):
    axis_width: str | None
    z: int | None
    visible: bool | None
    unit_id: str | None
    transparent: bool | None
    top_right: Point2D | tuple[float, float] | list[float] | None
    top_left: Point2D | tuple[float, float] | list[float] | None
    superseded_by: CDXMLElement | None
    start_range: str | None
    show_scale: bool | None
    show_borders: bool | None
    margin_width: float | None
    line_width: float | None
    label_text: str | None
    label_size: float | None
    labels_angle: str | None
    label_font: int | None
    label_face: int | None
    id: int | None
    hash_spacing: float | None
    end_range: str | None
    color: int | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    bottom_right: Point2D | tuple[float, float] | list[float] | None
    bottom_left: Point2D | tuple[float, float] | list[float] | None
    bold_width: float | None
    alpha: float | None


class GEPLaneValues(TypedDict, total=False):
    id: int | None
    visible: bool | None
    label_text: str | None


class GEPBandValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    width: float | None
    visible: bool | None
    show_value: bool | None
    id: int | None
    height: float | None
    curve_type: int | None
    color: int | None
    band_value: str | None


class MarkerValues(TypedDict, total=False):
    caption_line_height: CaptionLineHeight | None
    caption_justification: CaptionJustification | None
    value: int | float | str | None
    tag_type: TagType | None
    persistent: bool | None
    name: Required[str]
    marker_offset: float | None
    marker_angle: str | None
    id: int | None
    display_name: str | None
    color: int | None
