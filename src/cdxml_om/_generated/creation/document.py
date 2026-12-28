# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Input records for parent-scoped creation."""

from collections.abc import Sequence as InputSequence
from typing import Required, TypedDict

from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.models import CDXMLElement

from ..enums import DrawingSpace, LineType, PageDefinition, Side


class PageValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    width: float | None
    splitter_positions: InputSequence[CDXMLElement] | None
    print_trim_marks: bool | None
    page_overlap: float | None
    page_definition: PageDefinition | None
    height_pages: int | None
    header_position: float | None
    header: str | None
    width_pages: int | None
    id: int | None
    height: float | None
    footer_position: float | None
    footer: str | None
    drawing_space: DrawingSpace | None
    color: int | None
    bounds_in_parent: BoundingBox | tuple[float, float, float, float] | list[float] | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    bgcolor: int | None
    bgalpha: float | None


class GroupValues(TypedDict, total=False):
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    z: int | None
    integral: bool | None
    id: int | None


class AltGroupValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    warning: str | None
    visible: bool | None
    valence: int | None
    text_frame: BoundingBox | tuple[float, float, float, float] | list[float] | None
    superseded_by: CDXMLElement | None
    position: Point2D | tuple[float, float] | list[float] | None
    ignore_warnings: bool | None
    id: int | None
    group_frame: BoundingBox | tuple[float, float, float, float] | list[float] | None
    color: int | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    bgcolor: int | None


class TemplateGridValues(TypedDict, total=False):
    extent: Point2D | tuple[float, float] | list[float] | None
    pane_height: float | None
    num_rows: int | None
    num_columns: int | None


class SplitterValues(TypedDict, total=False):
    position: Point2D | tuple[float, float] | list[float] | None
    page_definition: PageDefinition | None


class TableValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    visible: bool | None
    superseded_by: CDXMLElement | None
    margin_width: float | None
    line_width: float | None
    label_size: float | None
    label_font: int | None
    label_face: int | None
    id: int | None
    color: int | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None
    bold_width: float | None
    bgcolor: int | None


class BorderValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    side: Required[Side]
    line_width: float | None
    line_type: LineType | None
    id: int | None
    color: int | None
