"""Map TLC origin, solvent front, ticks, lanes and spots into a quadrilateral."""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import atan2

from cdxml_om._generated.enums import Justification
from cdxml_om._generated.models import ObjectTag, Text, TLCLane, TLCPlate, TLCSpot
from cdxml_om.core.geometry import BoundingBox

from ..coordinates.bindings import HEIGHT, LABEL_SIZE, TAIL_LENGTH, WIDTH
from ..paths import Cubic, Line, Path
from ..primitives import Vec, bounds, expand, union
from ..style import DrawingStyle
from ..text.metrics import TextLine
from ..text.runs import Span, lines
from ..text.styles import first

_FIXED = 1 << 16


@dataclass(frozen=True, slots=True)
class _Across:
    left: Vec
    right: Vec

    def lane(self, fraction: float) -> Vec:
        # The first and last half-lane start five points inside the plate.
        delta = self.right - self.left
        margin = min(5.0, delta.length / 4)
        return self.left + delta.unit() * (margin + (delta.length - 2 * margin) * fraction)

    def at(self, other: _Across, ratio: float) -> _Across:
        return _Across(
            self.left + (other.left - self.left) * ratio,
            self.right + (other.right - self.right) * ratio,
        )


@dataclass(frozen=True, slots=True)
class SpotLabel:
    tag: ObjectTag | None
    source: Text | None
    line: TextLine
    anchor: Vec

    automatic: bool = False

    def follows(self, position: Vec) -> bool:
        # The saved label and the spot coordinates round independently.
        return self.automatic and (position - self.anchor).length <= 0.02


@dataclass(frozen=True, slots=True)
class Spot:
    source: TLCSpot
    center: Vec
    rx: float
    ry: float
    angle: float
    outline: Path | None
    label: SpotLabel | None
    frame: BoundingBox


@dataclass(frozen=True, slots=True)
class Lane:
    source: TLCLane
    tick: Line
    spots: tuple[Spot, ...]


@dataclass(frozen=True, slots=True)
class PlateDrawing:
    points: tuple[Vec, ...]
    width: float
    rules: tuple[Line, ...]
    ticks: tuple[Line, ...]
    lanes: tuple[Lane, ...]
    frame: BoundingBox


def _label(
    style: DrawingStyle, plate: TLCPlate, spot: TLCSpot, start: Vec, rf: float
) -> SpotLabel | None:
    # Reuse saved styles. Respect labels deliberately moved away from the spot.
    for tag in spot.object_tags:
        if tag.name != "rf":
            continue
        if not tag.visible:
            return None
        for text in tag.texts:
            if not text.visible:
                continue
            content = lines(style, text, None)
            if len(content) == 1 and content[0]:
                row = content[0]
                last = row[-1]
                prefix, equals, _ = last.text.partition("=")
                row[-1] = replace(last, text=(prefix + "= " if equals else "") + f"{rf:.2f}")
                label = SpotLabel(
                    tag,
                    text,
                    TextLine(start, Justification.LEFT, row),
                    start,
                    automatic=style.coords.automatic(tag),
                )
                # An automatic baseline is derived from the spot. Reading its
                # projected position here would make that dependency circular.
                if not label.automatic and (position := style.coords.anchor(text)) is not None:
                    return replace(label, line=replace(label.line, origin=Vec.of(position)))
                return label
        if tag.texts:
            return None
    size = (
        style.coords.get(plate, LABEL_SIZE) or style.coords.get(style.root, LABEL_SIZE) or 10
    ) * 0.75
    font = style.font(plate, first(plate.label_font, style.root.label_font))
    letter = Span("R", font, size, 0, style.color(plate, plate.color))
    line = TextLine(
        start,
        Justification.LEFT,
        [letter, replace(letter, text="f", face=32), replace(letter, text=f" = {rf:.2f}")],
    )
    return SpotLabel(None, None, line, start)


def _tailed(rx: float, ry: float, tail: float) -> Path:
    """Two cubic half-ellipses with an extended lower pole."""
    k = 0.55228475
    x, y = rx * k, ry * k
    end = ry + tail
    return Path(
        Vec(-rx, 0),
        (
            Cubic(Vec(-rx, y), Vec(-x, end), Vec(0, end)),
            Cubic(Vec(x, end), Vec(rx, y), Vec(rx, 0)),
            Cubic(Vec(rx, -y), Vec(x, -ry), Vec(0, -ry)),
            Cubic(Vec(-x, -ry), Vec(-rx, -y), Vec(-rx, 0)),
        ),
        closed=True,
    )


def _spot(
    style: DrawingStyle,
    plate: TLCPlate,
    spot: TLCSpot,
    start: Vec,
    end: Vec,
    width: float,
) -> Spot | None:
    if not spot.visible:
        return None
    rf = spot.rf
    if rf is None:
        style.issue(spot, "TLC spot has no Rf")
        return None
    if spot.embedded_objects:
        style.issue(spot, "embedded TLC spot images are unsupported")
    # Spot dimensions and tails use 16.16 points. The visible radius also
    # includes the plate's half pen even for a filled spot.
    w = style.coords.get(spot, WIDTH)
    h = style.coords.get(spot, HEIGHT)
    rx = (w / _FIXED if w is not None else 5 * width) / 2 + width / 2
    ry = (h / _FIXED + width) / 2 if h is not None else rx
    if min(rx, ry) <= width / 2:
        style.issue(spot, "TLC spot has invalid dimensions")
        return None
    tail = (style.coords.get(spot, TAIL_LENGTH) or 0) / _FIXED
    axis = end - start
    center = start + axis * rf + axis.unit() * (min(tail, 0) / 2)
    angle = atan2(axis.x, -axis.y)
    box = bounds(
        center + Vec(x, y).rotate(angle) for x in (-rx, rx) for y in (-ry, ry + max(0, tail))
    )
    label = None
    if spot.show_rf:
        label = _label(style, plate, spot, center + Vec(rx, -ry).rotate(angle), rf)
        if label:
            box = union((box, label.line.ink))
    return Spot(spot, center, rx, ry, angle, _tailed(rx, ry, tail) if tail else None, label, box)


def plate_geometry(plate: TLCPlate, style: DrawingStyle) -> PlateDrawing | None:
    quad = style.coords.plate(plate)
    if quad is None:
        style.issue(plate, "TLC plate has no corners or bounds")
        return None
    points = quad.points
    top, bottom = _Across(points[0], points[1]), _Across(points[3], points[2])
    if min((b - a).length for a, b in zip(points, points[1:] + points[:1], strict=True)) <= 0:
        style.issue(plate, "TLC plate has a zero-length edge")
        return None
    start = plate.origin_fraction if plate.origin_fraction is not None else 0.1
    stop = plate.solvent_front_fraction if plate.solvent_front_fraction is not None else 0.1
    if min(start, stop) < 0 or start + stop >= 1:
        style.issue(plate, "invalid TLC origin or front fraction")
        return None
    origin, front = bottom.at(top, start), top.at(bottom, stop)
    width = plate.line_width or style.line_width
    extent = [expand(quad.box, width / 2)]
    rules = tuple(
        Line(cut.left, cut.right)
        for cut, show in ((origin, plate.show_origin), (front, plate.show_solvent_front))
        if show
    )
    ticks: list[Line] = []
    if plate.show_side_ticks:
        for i in range(11):
            cut = origin.at(front, i / 10)
            delta = (cut.right - cut.left).unit() * width * (1.2 if i % 2 else 2)
            ticks.append(Line(cut.left, cut.left + delta))
            ticks.append(Line(cut.right, cut.right - delta))
    tracks: list[Lane] = []
    lanes = plate.tlc_lanes
    for index, lane in enumerate(lanes):
        with style.reading(lane):
            if not lane.visible:
                continue
            fraction = (index + 0.5) / len(lanes)
            a, b = origin.lane(fraction), front.lane(fraction)
            if (b - a).length < 1e-8:
                style.issue(lane, "TLC lane has no length")
                continue
            tick = (b - a).unit() * (width * 3)
            spots: list[Spot] = []
            for spot in lane.tlc_spots:
                with style.reading(spot):
                    if placed := _spot(style, plate, spot, a, b, width):
                        spots.append(placed)
                        extent.append(placed.frame)
            tracks.append(Lane(lane, Line(a - tick, a + tick), tuple(spots)))
    return PlateDrawing(points, width, rules, tuple(ticks), tuple(tracks), union(extent))
