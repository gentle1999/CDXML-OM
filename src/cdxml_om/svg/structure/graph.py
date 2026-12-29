"""Encode measured attachments and colored molecular perimeters."""

from __future__ import annotations

from cdxml_om._generated.models import Bond, ColoredMolecularArea, Node
from cdxml_om.geometry.page import Area
from cdxml_om.geometry.structure.labels import Attachment
from cdxml_om.geometry.structure.strokes import Highlight

from .._canvas import Canvas
from .._xml import child, group, line


def paint_highlight(canvas: Canvas, source: Bond | Node, mark: Highlight) -> None:
    item = group(source)
    item.set("data-cdxml-role", "highlight")
    color = canvas.style.color(source, source.highlight_color)
    if mark.cap:
        box = mark.frame
        child(
            item,
            "rect",
            x=box.left,
            y=box.top,
            width=box.right - box.left,
            height=box.bottom - box.top,
            rx=mark.cap.x,
            ry=mark.cap.y,
            fill=color,
        )
    elif mark.start == mark.end:
        child(item, "circle", cx=mark.start.x, cy=mark.start.y, r=mark.radius, fill=color)
    else:
        line(item, mark.start, mark.end, color, 2 * mark.radius, cap="round")
    canvas.paint(item, mark.frame, source.z, background=True, alpha=source.alpha)


def paint_attachment(canvas: Canvas, node: Node, mark: Attachment) -> None:
    item = group(node)
    color = canvas.style.color(node, node.color)
    if mark.bead:
        center, radius = mark.bead
        child(
            item,
            "circle",
            cx=center.x,
            cy=center.y,
            r=radius,
            fill=canvas.shade(color),
            stroke=color,
            stroke_width=canvas.style.line_width,
        )
    for stroke in mark.strokes:
        line(item, stroke.start, stroke.end, color, canvas.style.line_width)
    canvas.paint(item, mark.frame, node.z, alpha=node.alpha, perspective=node)


def paint_area(canvas: Canvas, area: ColoredMolecularArea, outline: Area) -> None:
    item = group(area)
    child(
        item,
        "polygon",
        points=" ".join(map(str, outline.points)),
        fill=canvas.style.color(area, area.bgcolor),
    )
    canvas.paint(item, outline.frame, None, background=True)
