"""Position gel bands and their stored markers in a four-corner plate."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil, floor, isfinite, log, log10

from cdxml_om._generated.enums import Justification
from cdxml_om._generated.models import Arrow, Curve, GEPBand, GEPLane, GEPPlate, Marker, Text
from cdxml_om.core.errors import CodecError
from cdxml_om.core.geometry import BoundingBox

from ..coordinates.bindings import HEIGHT, LABEL_SIZE, WIDTH
from ..graphics import stroke_geometry
from ..graphics.strokes import Drawing
from ..paths import Cubic, Line, Path
from ..primitives import Vec, bounds, expand, union
from ..style import DrawingStyle
from ..text.metrics import TextLine
from ..text.placement import Placement, place_text
from ..text.runs import Span
from ..text.styles import first


@dataclass(frozen=True, slots=True)
class GelMarker:
    source: Marker
    labels: tuple[tuple[Text, Placement], ...]
    leaders: tuple[tuple[Arrow | Curve, Drawing], ...]


@dataclass(frozen=True, slots=True)
class Band:
    source: GEPBand
    outline: Path
    labels: tuple[GelMarker, ...]


@dataclass(frozen=True, slots=True)
class Lane:
    source: GEPLane
    bands: tuple[Band, ...]
    labels: tuple[tuple[Text, Placement], ...]


@dataclass(frozen=True, slots=True)
class GelDrawing:
    border: Path
    lanes: tuple[Lane, ...]
    ticks: tuple[TextLine, ...]
    marks: tuple[Line, ...]
    title: TextLine | None
    frame: BoundingBox


def _number(value: str | None, fallback: float) -> float:
    if value is None:
        return fallback
    try:
        result = float(value)
        if isfinite(result):
            return result
    except ValueError:
        pass
    raise CodecError("expected a finite gel scale value")


def _band(center: Vec, x: Vec, y: Vec, rounded: bool) -> Path:
    if not rounded:
        return Path(center - x - y, (center + x - y, center + x + y, center - x + y), closed=True)
    # The end caps of a narrow band are wider than their height.
    reach = x.unit() * min(x.length, 4, y.length * 2.5)
    left, right = center - x + reach, center + x - reach
    k = 0.55228475
    return Path(
        left - y,
        (
            right - y,
            Cubic(right - y + reach * k, center + x - y * k, center + x),
            Cubic(center + x + y * k, right + y + reach * k, right + y),
            left + y,
            Cubic(left + y - reach * k, center - x + y * k, center - x),
            Cubic(center - x - y * k, left - y - reach * k, left - y),
        ),
        closed=True,
    )


def gel_geometry(plate: GEPPlate, style: DrawingStyle) -> GelDrawing | None:
    quad = style.coords.plate(plate)
    if quad is None:
        style.issue(plate, "gel needs four corners or bounds")
        return None
    a, b, c, d = quad.points
    width = plate.line_width or style.line_width
    extent = [expand(quad.box, width / 2)]
    if box := style.coords.box(plate):
        extent.append(box)
    start = _number(plate.start_range, 0)
    end = _number(plate.end_range, 100)
    if start == end or min((d - a).length, (c - b).length, (b - a).length, (c - d).length) <= 0:
        raise CodecError("gel needs a nonempty range and plate")

    # The two standard lanes on the sample share the same log scale. A zero
    # endpoint instead defines a linear scale. The high end is at the top.
    def fraction(value: float) -> float:
        if start > 0 and end > 0:
            if value <= 0:
                raise CodecError("gel value outside logarithmic scale")
            return (log(end) - log(value)) / (log(end) - log(start))
        return (end - value) / (end - start)

    # UnitID 2 uses the protein mass scale. The native plate reserves
    # 7.5 pt for the wells, 10 pt below the bands and 20 pt on each side.
    mass = plate.unit_id == "2" and min(start, end) > 0
    count = len(plate.gep_lanes)
    span = (b - a).length
    margin = min(20.0, span / 4) if mass else 0
    depth = min(7.5, (d - a).length / 4)
    border: list[Vec] = []
    if mass:
        half = (b - a).unit() * min(15.0, (span - 2 * margin) / (2 * max(1, count)))
        for i in range(count):
            slot = a + (b - a).unit() * (margin + (i + 0.5) * (span - 2 * margin) / count)
            base = slot + (d - a).unit() * depth
            border.extend((slot - half, base - half, base + half, slot + half))

    def at(top: Vec, bottom: Vec, value: float) -> Vec:
        axis = bottom - top
        padding = depth if mass else min(9.0, axis.length / 4)
        bottom_margin = min(10.0, axis.length / 4) if mass else padding
        return top + axis.unit() * (
            padding + fraction(value) * (axis.length - padding - bottom_margin)
        )

    def captions(parent: GEPLane | Marker) -> tuple[tuple[Text, Placement], ...]:
        labels: list[tuple[Text, Placement]] = []
        for text in parent.texts:
            with style.reading(text):
                if text.visible and (placement := place_text(style, text)):
                    labels.append((text, placement))
                    extent.append(placement.frame)
        return tuple(labels)

    def marker(source: Marker) -> GelMarker:
        leaders: list[tuple[Arrow | Curve, Drawing]] = []
        for obj in (*source.arrows, *source.curves):
            with style.reading(obj):
                if obj.visible:
                    drawing = stroke_geometry(obj, style)
                    leaders.append((obj, drawing))
                    extent.append(drawing.frame)
        return GelMarker(source, captions(source), tuple(leaders))

    ticks: list[TextLine] = []
    size = style.coords.get(plate, LABEL_SIZE) or style.coords.get(style.root, LABEL_SIZE) or 9
    color = style.color(plate, plate.color)
    font = style.font(plate, first(plate.label_font, style.root.label_font))

    def label(text: str, p: Vec, anchor: Justification) -> None:
        line = TextLine(p, anchor, [Span(text, font, size, 0, color)])
        ticks.append(line)
        extent.append(line.ink)

    marks: list[Line] = []
    title = None
    if plate.show_scale and mass:
        low, high = sorted((log10(start), log10(end)))
        for quarter in range(ceil(4 * low), floor(4 * high) + 1):
            value = 10 ** (quarter / 4)
            point = at(a, d, value)
            major = quarter % 2 == 0
            outside = point - Vec(6 if major else 3.5, 0)
            marks.append(Line(point, outside))
            extent.append(bounds((outside, point)))
            if major:
                label(f"{value:.0f}", point + Vec(-6.9, size * 0.45), Justification.RIGHT)
        # Center the title on the usable scale, midway between the wells
        # and the bottom margin. Reserve space for the three-digit tick.
        middle = (at(a, d, start) + at(a, d, end)) * 0.5
        origin = middle - Vec(9.3 + size * 1.675, 0)
        title = TextLine(origin, Justification.CENTER, [Span("Mass(kDa)", font, size, 0, color)])
        half_text = (title.ink.right - title.ink.left) / 2
        extent.append(bounds((origin - Vec(size, half_text), origin + Vec(0, half_text))))
    elif plate.show_scale:
        for value in (start, end):
            label(f"{value:g}", at(a, d, value) + Vec(-4, size * 0.35), Justification.RIGHT)
    lanes: list[Lane] = []
    for index, lane in enumerate(plate.gep_lanes):
        if not lane.visible:
            continue
        fraction_across = (margin + (index + 0.5) * (span - 2 * margin) / count) / span
        bands: list[Band] = []
        for band in lane.gep_bands:
            with style.reading(band):
                if not band.visible:
                    continue
                value = _number(band.band_value, start)
                left, right = at(a, d, value), at(b, c, value)
                center = left + (right - left) * fraction_across
                # Band dimensions are 16.16 fixed point lengths.
                w = (style.coords.get(band, WIDTH) or 0) / 65536 or (right - left).length / (
                    2 * count
                )
                h = (style.coords.get(band, HEIGHT) or 0) / 65536 or 2
                if min(w, h) <= 0:
                    raise CodecError("gel band dimensions must be positive")
                x = (right - left).unit() * (w / 2)
                y = x.unit().right() * (h / 2)
                outline = _band(center, x, y, bool((band.curve_type or 0) & 128))
                extent.append(expand(outline.box, width / 2))
                labels = tuple(marker(m) for m in band.markers)
                if band.show_value and not labels:
                    label(f"{value:g}", center + x + Vec(4, size * 0.35), Justification.LEFT)
                bands.append(Band(band, outline, labels))
        lanes.append(Lane(lane, tuple(bands), captions(lane)))
    return GelDrawing(
        Path(a, (*border, b, c, d), closed=True),
        tuple(lanes),
        tuple(ticks),
        tuple(marks),
        title,
        union(extent),
    )
