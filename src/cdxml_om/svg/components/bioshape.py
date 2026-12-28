"""Paint a biological outline in its projected coordinate frame."""

from __future__ import annotations

from cdxml_om._generated.enums import LineType
from cdxml_om._generated.models import BioShape
from cdxml_om.geometry.components.bioshape import BioDrawing

from .._canvas import Canvas
from .._strokes import FixedDashes
from .._xml import group, path, path_data
from .style import diagram_fill


def paint_bioshape(canvas: Canvas, shape: BioShape, drawing: BioDrawing) -> None:
    item = group(shape)
    color = canvas.style.color(shape, shape.color)
    fill = diagram_fill(color, shape.fade_percent, shape.fill_type)
    stroke = path(item, path_data(drawing.outline), color, drawing.width, fill=fill)
    stroke.set("stroke-linejoin", "round")
    if shape.line_type == LineType.DASHED:
        canvas.dashes.append(FixedDashes(stroke, shape.hash_spacing or canvas.style.spacing))
    if drawing.rims:
        path(item, " ".join(map(path_data, drawing.rims)), "none", 0, fill=color)
    canvas.paint(item, drawing.frame, shape.z, alpha=shape.alpha)
