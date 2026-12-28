"""Paint a projected arc or a filled band in ring coordinates."""

from __future__ import annotations

from lxml import etree

from cdxml_om._generated.models import PlasmidRegion
from cdxml_om.geometry.components.ring import Ring
from cdxml_om.geometry.graphics.strokes import Drawing
from cdxml_om.geometry.primitives import number

from .._canvas import Canvas, opacity
from .._xml import group
from ..graphics.strokes import emit_strokes
from .style import diagram_fill


def draw_region(
    canvas: Canvas, ring: Ring, parent: etree.Element, region: PlasmidRegion, drawing: Drawing
) -> None:
    item = group(region)
    if region.alpha is not None:
        item.set("opacity", number(opacity(region.alpha)))
    item.set("transform", f"translate({ring.center})")
    color = canvas.style.color(region, region.color) if region.color is not None else ring.color
    fill = diagram_fill(color, region.fade_percent, region.fill_type) if drawing.filled else "none"
    emit_strokes(canvas, item, drawing, color, fill)
    parent.append(item)
