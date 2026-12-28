"""Map circular coordinates, captions and leaders onto a shared page frame."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from cdxml_om._generated.enums import GraphicType, Justification
from cdxml_om._generated.models import (
    Arrow,
    Curve,
    Graphic,
    PlasmidMap,
    PlasmidMarker,
    PlasmidRegion,
    Text,
)
from cdxml_om.core.errors import CodecError
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D

from ..coordinates.bindings import CENTER, LABEL_SIZE, MAJOR, RADIUS, TAIL
from ..graphics import stroke_geometry
from ..graphics.strokes import Drawing
from ..paths import Line
from ..primitives import Vec, bounds, corners, expand, union
from ..style import DrawingStyle
from ..text.metrics import TextLine
from ..text.placement import Placement, place_text
from ..text.runs import Span, lines
from ..text.styles import first
from .ring import Ring, radial, region_geometry


@dataclass(frozen=True, slots=True)
class Caption:
    source: Text | None
    content: Placement | TextLine
    automatic: bool = False

    @property
    def ink(self) -> BoundingBox:
        return self.content.ink if isinstance(self.content, TextLine) else self.content.ink.box

    @property
    def frame(self) -> BoundingBox:
        return self.content.ink if isinstance(self.content, TextLine) else self.content.frame


@dataclass(frozen=True, slots=True)
class Leader:
    source: Arrow | None
    segment: Line
    width: float
    color: str


@dataclass(frozen=True, slots=True)
class Marker:
    source: PlasmidMarker
    anchor: Vec
    label: Caption | None
    curves: tuple[tuple[Curve, Drawing], ...]
    leaders: tuple[Leader, ...]
    frame: BoundingBox


@dataclass(frozen=True, slots=True)
class Region:
    source: PlasmidRegion
    drawing: Drawing


@dataclass(frozen=True, slots=True)
class PlasmidDrawing:
    ring: Ring
    circle: Graphic | None
    tick: Line
    parts: tuple[Marker | Region, ...]
    labels: tuple[Caption, ...]
    frame: BoundingBox
    ring_frame: BoundingBox
    center_source: PlasmidMap | Graphic


def _ring(
    style: DrawingStyle, obj: PlasmidMap
) -> tuple[Ring, Graphic | None, PlasmidMap | Graphic]:
    circle = next((g for g in obj.graphics if g.graphic_type == GraphicType.OVAL), None)
    position: Point2D | Point3D | None = style.coords.anchor(obj)
    controller: PlasmidMap | Graphic = obj
    if position is None and circle is not None:
        if position := style.coords.get(circle, CENTER):
            controller = circle
    saved_radius = style.coords.get(obj, RADIUS)
    radius = (saved_radius or 0) / 65536
    if position is not None:
        center = Vec.of(position)
        if (
            saved_radius is None
            and circle is not None
            and (major := style.coords.get(circle, MAJOR))
        ):
            radius = (Vec.of(major) - center).length
    elif box := style.coords.box(obj):
        a, b = corners(bounds(corners(box)))
        center = (a + b) * 0.5
        if saved_radius is None:
            radius = min(b.x - a.x, b.y - a.y) / 2
    else:
        raise CodecError("plasmid map needs a center")
    total = obj.number_base_pairs or 0
    width = obj.line_width or style.line_width
    if min(radius, total, width) <= 0:
        raise CodecError("plasmid map requires positive RingRadius, NumberBasePairs and line width")
    color = style.color(obj, obj.color)
    return Ring(center, radius, total, width, color), circle, controller


def _caption(style: DrawingStyle, obj: PlasmidMap, value: str, color: str) -> Span:
    root = style.root
    font = style.font(obj, first(obj.label_font, root.caption_font))
    size = style.coords.get(obj, LABEL_SIZE) or root.caption_size or 11
    face = first(obj.label_face, root.caption_face) or 0
    return Span(value, font, size, face & ~96, color)


def _center_text(style: DrawingStyle, obj: PlasmidMap, ring: Ring) -> tuple[Caption, ...]:
    content: list[Caption] = []
    number = str(ring.total) + " bp"
    if not obj.texts:
        caption = _caption(style, obj, number, ring.color)
        return (Caption(None, TextLine(ring.center, Justification.CENTER, [caption])),)
    for text in obj.texts:
        if not text.visible:
            continue
        automatic = re.fullmatch(r"[0-9]+\s+bp", text.plain_text) is not None
        if automatic and (
            text.plain_text != number
            or (position := style.coords.anchor(text)) is None
            or Vec.of(position) != ring.center
            or text.justification != Justification.CENTER
        ):
            row = lines(style, text, None)[0]
            if row:
                content.append(
                    Caption(
                        text,
                        TextLine(ring.center, Justification.CENTER, [replace(row[0], text=number)]),
                        automatic=True,
                    )
                )
                continue
        if result := place_text(style, text):
            content.append(Caption(text, result, automatic))
    return tuple(content)


def _marker_caption(
    style: DrawingStyle,
    obj: PlasmidMap,
    ring: Ring,
    marker: PlasmidMarker,
    direction: Vec,
    color: str,
) -> Caption | None:
    if marker.texts:
        anchor = next((t for t in marker.texts if t.visible), None)
        if anchor is not None and (label := place_text(style, anchor)):
            return Caption(anchor, label)
        return None
    offset = style.coords.offset(marker)
    if offset is not None:
        where = ring.center + Vec.of(offset)
    else:
        spacing = marker.marker_offset
        where = ring.center + direction * (ring.offset(spacing) if spacing else ring.radius + 50)
    title = marker.display_name or str(marker.value)
    caption = _caption(style, obj, title, color)
    return Caption(None, TextLine(where, Justification.CENTER, [caption]))


def _leader_end(point: Vec, ink: BoundingBox) -> Vec:
    """Stop the leader at the padded label, even after moving the ring or marker."""
    # The saved text box can include the leader itself. Use the glyph bounds.
    # ChemDraw's 11 pt caption has its center 3.575 pt above the baseline
    # and the leader stops 6.4 pt away on a vertical approach.
    em = (ink.bottom - ink.top) / 0.72
    center = Vec((ink.left + ink.right) / 2, ink.bottom - 0.325 * em)
    half_width = (ink.right - ink.left) / 2 + 2
    half_height = 0.4 * em + 2
    delta = point - center
    scale = max(1.0, abs(delta.x) / half_width, abs(delta.y) / half_height)
    return center + delta * (1 / scale)


def _marker(style: DrawingStyle, obj: PlasmidMap, ring: Ring, marker: PlasmidMarker) -> Marker:
    if not marker.is_explicit(PlasmidMarker.value):
        raise CodecError("plasmid marker has no position value")
    direction = radial(ring.angle(marker.numeric_value))
    point = ring.center + direction * ring.radius
    color = style.color(marker, marker.color) if marker.color is not None else ring.color
    caption = _marker_caption(style, obj, ring, marker, direction, color)
    extent = [bounds((point,))]
    end = None
    if caption:
        end = _leader_end(point, caption.ink)
        extent.append(caption.frame)
    curves: list[tuple[Curve, Drawing]] = []
    leaders: list[Leader] = []
    if marker.curves:
        for curve in marker.curves:
            if curve.visible:
                with style.reading(curve):
                    drawing = stroke_geometry(curve, style)
                    curves.append((curve, drawing))
                    extent.append(drawing.frame)
    elif marker.arrows:
        for arrow in marker.arrows:
            if not arrow.visible:
                continue
            tail = end
            if tail is None and (saved := style.coords.get(arrow, TAIL)) is not None:
                tail = Vec.of(saved)
            if tail is not None:
                pen = style.color(arrow, arrow.color) if arrow.color is not None else color
                leaders.append(
                    Leader(arrow, Line(point, tail), arrow.line_width or ring.width, pen)
                )
    elif end is not None:
        leaders.append(Leader(None, Line(point, end), ring.width, color))
    extent.extend(bounds((point, leader.segment.end)) for leader in leaders)
    return Marker(marker, point, caption, tuple(curves), tuple(leaders), union(extent))


def plasmid_geometry(obj: PlasmidMap, style: DrawingStyle) -> PlasmidDrawing:
    ring, circle, center_source = _ring(style, obj)
    north = ring.center - Vec(0, ring.radius)
    offset = Vec(0, ring.radius * 0.05)
    tick = Line(north - offset, north + offset)
    delta = Vec(ring.radius, ring.radius)
    ring_frame = expand(bounds((ring.center - delta, ring.center + delta)), ring.width / 2)
    extent = [
        ring_frame,
        bounds((tick.start, tick.end)),
    ]
    parts: list[Marker | Region] = []

    def mark(source: PlasmidMarker) -> None:
        with style.reading(source):
            marker = _marker(style, obj, ring, source)
            parts.append(marker)
            extent.append(marker.frame)

    for marker in obj.plasmid_markers:
        mark(marker)
    for region in sorted(obj.plasmid_regions, key=lambda r: r.z or 0):
        with style.reading(region):
            band = region_geometry(region, ring, style)
            parts.append(Region(region, band))
            extent.append(band.frame)
            for marker in region.plasmid_markers:
                mark(marker)
    labels = _center_text(style, obj, ring)
    extent.extend(label.frame for label in labels)
    return PlasmidDrawing(
        ring, circle, tick, tuple(parts), labels, union(extent), ring_frame, center_source
    )
