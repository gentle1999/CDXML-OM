"""Encode measured line, arrow and curve geometry as SVG strokes."""

from __future__ import annotations

from lxml import etree

from cdxml_om._generated.models import Arrow, Curve, Graphic
from cdxml_om.geometry.graphics.strokes import Drawing
from cdxml_om.geometry.paths import Line

from .._canvas import Canvas
from .._strokes import FixedDashes, GraphicOutline, paint_head
from .._xml import group, line, path, path_data


def emit_strokes(
    canvas: Canvas,
    item: etree.Element,
    drawing: Drawing,
    color: str,
    fill: str,
    *,
    fit_heads: bool = False,
) -> GraphicOutline | None:
    width = drawing.width
    outline = None
    for part in drawing.strokes:
        shape = part.shape
        if isinstance(shape, Line):
            stroke = line(
                item,
                shape.start,
                shape.end,
                color,
                width,
                cap="round" if part.rounded else None,
            )
        else:
            stroke = path(item, path_data(shape), color, width, fill=fill)
            if part.rounded:
                stroke.set("stroke-linecap", "round")
        if drawing.dash is not None:
            canvas.dashes.append(
                FixedDashes(
                    stroke,
                    drawing.dash,
                    cap_width=width if drawing.equilibrium else 0,
                    under_head=part.under_head,
                )
            )
        for head in part.heads:
            if drawing.equilibrium:
                canvas.hairlines.append(path(item, path_data(head.outline), color, 0, fill=color))
            else:
                paint_head(
                    item,
                    head,
                    color,
                    width,
                    full_heads=canvas.full_heads if fit_heads else None,
                )
        if drawing.outline is not None:
            outline = (
                GraphicOutline(drawing.outline)
                if drawing.equilibrium
                else GraphicOutline(drawing.outline, stroke, width, rounded=drawing.rounded)
            )
    return outline


def paint_drawing(canvas: Canvas, obj: Arrow | Curve | Graphic, drawing: Drawing) -> None:
    color = canvas.style.color(obj, obj.color)
    item = group(obj)
    outline = emit_strokes(
        canvas,
        item,
        drawing,
        color,
        color if drawing.filled else "none",
        fit_heads=not isinstance(obj, Curve),
    )
    canvas.paint(item, drawing.frame, obj.z, alpha=obj.alpha, outline=outline)
