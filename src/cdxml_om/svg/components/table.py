"""Table cells are clipped pages placed in parent space, not a uniform grid."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from math import floor

from lxml import etree

from cdxml_om._generated.enums import LineType
from cdxml_om._generated.models import Table
from cdxml_om.geometry.components.table import Cell, TableDrawing
from cdxml_om.geometry.paths import Line
from cdxml_om.geometry.primitives import Vec, number
from cdxml_om.geometry.structure.patterns import UNITS_PER_POINT, fixed

from .._canvas import Canvas, first, opacity
from .._strokes import FixedDashes
from .._xml import child, group, line

_PIXEL = 72 / 300


@dataclass(frozen=True, slots=True)
class _CellOrigin:
    cell: etree.Element
    origin: Vec

    def apply(self, left: float, top: float) -> None:
        x = left + floor((self.origin.x - left) / _PIXEL + 0.5 - 1e-8) * _PIXEL
        y = top + floor((self.origin.y - top) / _PIXEL + 0.5 - 1e-8) * _PIXEL
        self.cell.set("transform", f"translate({Vec(x, y)})")


@dataclass(frozen=True, slots=True)
class _Border:
    element: etree.Element
    edge: Line
    width: float

    def apply(self, left: float, top: float) -> None:
        # Native solid rules include both end pixels of the pen. A hairline
        # always occupies a single row or column.
        pen = int(fixed(self.width) / (UNITS_PER_POINT * _PIXEL) + 0.5)
        if pen < 2:
            pen = 0
        vertical = self.edge.start.x == self.edge.end.x
        origin = left if vertical else top
        value = self.edge.start.x if vertical else self.edge.start.y
        first_pixel = floor((value - origin) / _PIXEL - pen / 2 + 1e-8)
        center = origin + (first_pixel + (pen + 1) / 2) * _PIXEL
        axis = "x" if vertical else "y"
        self.element.set(axis + "1", number(center))
        self.element.set(axis + "2", number(center))
        self.element.set("stroke-width", number((pen + 1) * _PIXEL))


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
        if canvas.raster:
            canvas.raster_placements.append(_CellOrigin(cell, placement.origin))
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
        if rule.style in (LineType.DASHED, LineType.DASHED_BOLD):
            canvas.dashes.append(FixedDashes(stroke, canvas.style.spacing))
        elif canvas.raster:
            canvas.raster_placements.append(_Border(stroke, edge, rule.width))
        if rule.alpha is not None:
            stroke.set("opacity", number(opacity(rule.alpha)))
    canvas.paint(frame, drawing.frame, table.z, alpha=table.alpha)
