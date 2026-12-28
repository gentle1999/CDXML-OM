"""Emit the projected ring, labels, bands and markers in drawing order."""

from __future__ import annotations

from lxml import etree

from cdxml_om._generated.models import PlasmidMap
from cdxml_om.geometry.components.plasmid import Caption, Marker, PlasmidDrawing
from cdxml_om.geometry.text.metrics import TextLine

from .._canvas import Canvas
from .._xml import child, group, line
from ..graphics.strokes import paint_drawing
from ..text.layout import draw_line, paint_label
from .ring import draw_region


def _caption(canvas: Canvas, caption: Caption, parent: etree.Element) -> None:
    row = caption.content
    if isinstance(row, TextLine):
        target = parent
        if caption.source is not None:
            target = group(caption.source)
            parent.append(target)
        draw_line(target, row)
    elif caption.source is not None:
        parent.append(paint_label(canvas, caption.source, row).element)


def _marker(canvas: Canvas, marker: Marker, parent: etree.Element) -> None:
    item = group(marker.source)
    if marker.label:
        _caption(canvas, marker.label, item)
    if marker.curves:
        local = canvas.nested()
        for curve, drawing in marker.curves:
            with local.style.reading(curve):
                paint_drawing(local, curve, drawing)
        local.append_to(item)
    for leader in marker.leaders:
        target = item
        if leader.source is not None:
            target = group(leader.source)
            item.append(target)
        line(target, leader.segment.start, leader.segment.end, leader.color, leader.width)
    if len(item):
        parent.append(item)


def paint_plasmid(canvas: Canvas, obj: PlasmidMap, drawing: PlasmidDrawing) -> None:
    ring = drawing.ring
    item = group(obj)
    target = item
    if drawing.circle is not None:
        target = group(drawing.circle)
        item.append(target)
    child(
        target,
        "circle",
        cx=ring.center.x,
        cy=ring.center.y,
        r=ring.radius,
        fill="none",
        stroke=ring.color,
        stroke_width=ring.width,
    )
    line(item, drawing.tick.start, drawing.tick.end, ring.color, ring.width)
    for part in drawing.parts:
        with canvas.style.reading(part.source):
            if isinstance(part, Marker):
                _marker(canvas, part, item)
            else:
                draw_region(canvas, ring, item, part.source, part.drawing)
    for label in drawing.labels:
        _caption(canvas, label, item)
    canvas.paint(item, drawing.frame, obj.z, alpha=obj.alpha)
