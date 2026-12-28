"""Draw a projected spectrum, including axes, ticks and labels."""

from __future__ import annotations

from cdxml_om._generated.models import Spectrum
from cdxml_om.geometry.components.spectrum import SpectrumDrawing
from cdxml_om.geometry.paths import Line

from .._canvas import Canvas
from .._xml import child, group, line, path, path_data
from ..text.layout import draw_line


def paint_spectrum(canvas: Canvas, spectrum: Spectrum, drawing: SpectrumDrawing) -> None:
    plot = drawing.plot
    item = group(spectrum)
    width = canvas.style.line_width
    pen = "#000000"
    child(
        item,
        "rect",
        x=plot.left,
        y=plot.top,
        width=plot.right - plot.left,
        height=plot.bottom - plot.top,
        fill="none",
        stroke=pen,
        stroke_width=width,
        stroke_linejoin="bevel",
    )
    for part in drawing.axes:
        if isinstance(part, Line):
            line(item, part.start, part.end, pen, width)
        else:
            draw_line(item, part)
    # The trace and axes share the document pen, even with a spectrum LineWidth.
    stroke = path(item, " ".join(map(path_data, drawing.traces)), pen, width)
    stroke.set("stroke-linejoin", "round")
    canvas.paint(item, drawing.frame, spectrum.z, alpha=spectrum.alpha, draft_ink=drawing.box)
