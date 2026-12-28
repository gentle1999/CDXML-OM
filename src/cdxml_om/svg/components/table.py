"""Table cells are clipped pages placed in parent space, not a uniform grid."""

from __future__ import annotations

from collections.abc import Callable

from cdxml_om._generated.enums import LineType
from cdxml_om._generated.models import Table
from cdxml_om.geometry.components.table import Cell, TableDrawing
from cdxml_om.geometry.primitives import number

from .._canvas import Canvas, first, opacity
from .._strokes import FixedDashes
from .._xml import child, group, line


def paint_table(
    canvas: Canvas, table: Table, drawing: TableDrawing, draw_page: Callable[[Canvas], None]
) -> None:
    frame = group(table)

    def draw_cell(placement: Cell) -> None:
        page = placement.page
        w, h = placement.width, placement.height
        cell = group(page)
        cell.set("transform", f"translate({placement.origin})")
        if page.alpha is not None:
            cell.set("opacity", number(opacity(page.alpha)))
        frame.append(cell)
        local = canvas.nested(page)
        bg = first(page.bgcolor, table.bgcolor)
        fill = canvas.style.color(page, bg) if bg is not None else local.background
        local.background = fill
        child(cell, "rect", width=w, height=h, fill=fill, opacity=opacity(page.bgalpha))
        view = child(cell, "svg", width=w, height=h, overflow="hidden")
        draw_page(local)
        local.append_to(view)

    for cell in drawing.cells:
        with canvas.style.reading(cell.page):
            draw_cell(cell)
    for edge, rule in drawing.edges:
        stroke = line(frame, edge.start, edge.end, rule.color, rule.width, cap="square")
        if rule.style == LineType.DASHED:
            canvas.dashes.append(FixedDashes(stroke, canvas.style.spacing))
        if rule.alpha is not None:
            stroke.set("opacity", number(opacity(rule.alpha)))
    canvas.paint(frame, drawing.frame, table.z, alpha=table.alpha)
