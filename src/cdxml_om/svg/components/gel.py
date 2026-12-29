"""Paint the gel frame, lanes, fixed-point bands and their marker artwork."""

from __future__ import annotations

from cdxml_om._generated.models import GEPPlate
from cdxml_om.geometry.components.gel import GelDrawing
from cdxml_om.geometry.primitives import number

from .._canvas import Canvas, first, opacity
from .._xml import child, group, line, path, path_data, rotate
from ..graphics.strokes import paint_drawing
from ..text.layout import draw_line, paint_label
from ..text.raster import RasterLine


def paint_gel(canvas: Canvas, plate: GEPPlate, drawing: GelDrawing) -> None:
    item = group(plate)
    color = canvas.style.color(plate, plate.color)
    width = plate.line_width or canvas.style.line_width
    if plate.show_borders:
        path(
            item,
            path_data(drawing.border),
            color,
            width,
            fill=canvas.background,
        )
    for tick_mark in drawing.marks:
        line(item, tick_mark.start, tick_mark.end, color, width)
    if drawing.title:
        axis = child(item, "g")
        rotate(axis, -90, drawing.title.origin)
        draw_line(axis, drawing.title)
        if canvas.raster:
            canvas.raster_placements.append(
                RasterLine(axis[-1], drawing.title, None, (drawing.title.origin, -90))
            )
    for tick in drawing.ticks:
        draw_line(item, tick)
        if canvas.raster:
            canvas.raster_placements.append(RasterLine(item[-1], tick, None))
    for lane in drawing.lanes:
        row = group(lane.source)
        for text, placement in lane.labels:
            row.append(paint_label(canvas, text, placement).element)
        for band in lane.bands:
            member = group(band.source)
            if band.source.alpha is not None:
                member.set("opacity", number(opacity(band.source.alpha)))
            ink = canvas.style.color(band.source, first(band.source.color, plate.color))
            rounded = bool((band.source.curve_type or 0) & 128)
            path(
                member,
                path_data(band.outline),
                ink if rounded else "none",
                width if rounded else 0,
                fill=ink,
            )
            for marker in band.labels:
                mark = group(marker.source)
                local = canvas.nested()
                for obj, leader in marker.leaders:
                    with local.style.reading(obj):
                        paint_drawing(local, obj, leader)
                local.append_to(mark)
                for text, placement in marker.labels:
                    mark.append(paint_label(canvas, text, placement).element)
                member.append(mark)
            row.append(member)
        item.append(row)
    canvas.paint(item, drawing.frame, plate.z, alpha=plate.alpha)
