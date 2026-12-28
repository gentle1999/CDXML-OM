"""Emit the plate, projected lane marks and positioned labels."""

from __future__ import annotations

from math import degrees

from lxml import etree

from cdxml_om._generated.models import TLCPlate
from cdxml_om.geometry.components.tlc import PlateDrawing, Spot
from cdxml_om.geometry.primitives import number

from .._canvas import Canvas, first, opacity
from .._strokes import FixedDashes
from .._xml import child, group, line, path, path_data, rotate
from ..text.layout import draw_line


def _spot(canvas: Canvas, plate: TLCPlate, lane: etree.Element, placed: Spot, width: float) -> None:
    spot = placed.source
    center, rx, ry, angle = placed.center, placed.rx, placed.ry, placed.angle
    item = group(spot)
    lane.append(item)
    if spot.alpha is not None:
        item.set("opacity", number(opacity(spot.alpha)))
    color = canvas.style.color(spot, first(spot.color, plate.color))
    filled = bool((spot.curve_type or 0) & 128)
    stroke, fill = ("none", color) if filled else (color, "none")
    if placed.outline:
        shape = path(item, path_data(placed.outline), stroke, 0 if filled else width, fill=fill)
        shape.set("transform", f"translate({center}) rotate({number(degrees(angle))})")
    else:
        shape = child(
            item,
            "ellipse",
            cx=center.x,
            cy=center.y,
            rx=rx,
            ry=ry,
            fill=fill,
            stroke=stroke,
            stroke_width=None if filled else width,
        )
        if angle and rx != ry:
            rotate(shape, degrees(angle), center)
    if placed.label:
        target = item
        if placed.label.tag is not None:
            target = group(placed.label.tag)
            item.append(target)
        draw_line(target, placed.label.line)


def paint_plate(canvas: Canvas, plate: TLCPlate, drawing: PlateDrawing) -> None:
    frame = group(plate)
    color = canvas.style.color(plate, plate.color)
    width = drawing.width
    if plate.show_borders or not plate.transparent:
        child(
            frame,
            "polygon",
            points=" ".join(map(str, drawing.points)),
            stroke_width=width,
            stroke=color if plate.show_borders else "none",
            fill="none" if plate.transparent else canvas.background,
        )
    for rule in drawing.rules:
        stroke = line(frame, rule.start, rule.end, color, width)
        canvas.dashes.append(FixedDashes(stroke, plate.hash_spacing or canvas.style.spacing))
    for tick in drawing.ticks:
        line(frame, tick.start, tick.end, color, width)
    for lane in drawing.lanes:
        entry = group(lane.source)
        frame.append(entry)
        line(entry, lane.tick.start, lane.tick.end, color, width)
        for placed in lane.spots:
            with canvas.style.reading(placed.source):
                _spot(canvas, plate, entry, placed, width)
    canvas.paint(frame, drawing.frame, plate.z, alpha=plate.alpha)
