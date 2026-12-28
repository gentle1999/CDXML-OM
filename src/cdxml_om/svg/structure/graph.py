"""Encode measured attachments and colored molecular perimeters."""

from __future__ import annotations

from cdxml_om._generated.models import ColoredMolecularArea, Node
from cdxml_om.geometry.page import Area
from cdxml_om.geometry.structure.labels import Attachment

from .._canvas import Canvas
from .._xml import child, group, line


def paint_attachment(canvas: Canvas, node: Node, mark: Attachment) -> None:
    item = group(node)
    color = canvas.style.color(node, node.color)
    for stroke in mark.strokes:
        line(item, stroke.start, stroke.end, color, canvas.style.line_width)
    canvas.paint(item, mark.frame, node.z, alpha=node.alpha)


def paint_area(canvas: Canvas, area: ColoredMolecularArea, outline: Area) -> None:
    item = group(area)
    child(
        item,
        "polygon",
        points=" ".join(map(str, outline.points)),
        fill=canvas.style.color(area, area.bgcolor),
    )
    canvas.paint(item, outline.frame, None, background=True)
