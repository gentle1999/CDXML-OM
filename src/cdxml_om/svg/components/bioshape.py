"""Paint a biological outline in its projected coordinate frame."""

from __future__ import annotations

from cdxml_om._generated.enums import FillType, LineType
from cdxml_om._generated.models import BioShape
from cdxml_om.geometry.components.bioshape import BioDrawing, export_contours

from .._canvas import Canvas
from .._strokes import FixedDashes, GraphicOutline
from .._xml import group, path, path_data
from .style import diagram_fill


def paint_bioshape(canvas: Canvas, shape: BioShape, drawing: BioDrawing) -> None:
    item = group(shape)
    color = canvas.style.color(shape, shape.color)
    contours = drawing.contours
    if canvas.export_dpi == 300:
        contours = export_contours(shape, canvas.style, drawing, pixel=72 / canvas.export_dpi)
    for part in contours:
        target = item
        ink = color
        if part.source is not None:
            target = group(part.source)
            item.append(target)
            if part.source.color is not None:
                ink = canvas.style.color(part.source, part.source.color)
        fill = "none"
        paint = part.paint(shape)
        if paint == FillType.SHADED:
            for outline in part.paths:
                canvas.shade_contour(target, outline, ink)
        elif paint == FillType.SOLID:
            fill = ink
        elif part.filled:
            fade = part.tint if part.tint is not None else shape.fade_percent
            fill = diagram_fill(ink, fade, paint)
        width = part.pen(shape, drawing.width)
        stroke = path(
            target,
            " ".join(map(path_data, part.paths)),
            ink,
            width,
            fill=fill,
        )
        stroke.set("stroke-linejoin", "round")
        if paint == FillType.SHADED:
            canvas.hairlines.append(stroke)
        elif width and canvas.raster:
            canvas.diagram_pens.append(GraphicOutline(drawing.frame, stroke, width))
        if shape.line_type in (LineType.DASHED, LineType.DASHED_BOLD):
            canvas.dashes.append(FixedDashes(stroke, shape.hash_spacing or canvas.style.spacing))
    if drawing.rims:
        path(item, " ".join(map(path_data, drawing.rims)), "none", 0, fill=color)
    canvas.paint(item, drawing.frame, shape.z, alpha=shape.alpha)
