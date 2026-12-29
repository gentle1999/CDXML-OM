# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Input records for parent-scoped creation."""

from typing import Required, TypedDict

from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.values import CaptionLineHeight, LineHeight

from ..enums import (
    CaptionJustification,
    Justification,
    LabelJustification,
    PositioningType,
    TagType,
)


class TextValues(TypedDict, total=False):
    chem_prop_name: str | None
    alpha: float | None
    z: int | None
    word_wrap_width: int | float | None
    warning: str | None
    visible: bool | None
    superseded_by: CDXMLElement | None
    rotation_angle: float | None
    position: Point2D | tuple[float, float] | list[float] | None
    line_height: LineHeight | None
    line_starts: tuple[int, ...] | None
    label_size: float | None
    label_line_height: LineHeight | None
    label_justification: LabelJustification | None
    label_font: int | None
    label_face: int | None
    label_color: int | None
    label_alignment: LabelJustification | None
    justification: Justification | None
    interpret_chemically: bool | None
    ignore_warnings: bool | None
    id: int | None
    color: int | None
    caption_size: float | None
    caption_line_height: CaptionLineHeight | None
    caption_justification: CaptionJustification | None
    caption_font: int | None
    caption_face: int | None
    caption_color: int | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None


class TextRunValues(TypedDict, total=False):
    alpha: float | None
    size: float | None
    font_id: int | None
    face: int | None
    color: int | None
    content: str


class ObjectTagValues(TypedDict, total=False):
    display_name: str | None
    visible: bool | None
    value: int | float | str | None
    tracking: bool | None
    tag_type: TagType | None
    positioning_type: PositioningType | None
    positioning_offset: Point2D | tuple[float, float] | list[float] | None
    positioning_angle: int | None
    persistent: bool | None
    name: Required[str]
    id: int | None


class CrossReferenceValues(TypedDict, total=False):
    cross_reference_container: str | None
    cross_reference_sequence: Required[str]
    cross_reference_identifier: Required[str]
    cross_reference_document: str | None


class RegistryNumberValues(TypedDict, total=False):
    id: int | None
    registry_number: Required[str]
    registry_authority: Required[str]


class AnnotationValues(TypedDict, total=False):
    content: str | None
    keyword: str | None
    id: int | None
