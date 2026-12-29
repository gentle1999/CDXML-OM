"""Encode the measured molecular strokes using the selected raster policy."""

from __future__ import annotations

from lxml import etree

from cdxml_om._generated.enums import BondDisplay as Display
from cdxml_om._generated.enums import BondOrder
from cdxml_om._generated.models import Bond
from cdxml_om.geometry.graphics.heads import Head
from cdxml_om.geometry.primitives import number
from cdxml_om.geometry.structure.bonds import BondGeometry
from cdxml_om.geometry.structure.strokes import Pen, Track

from .._canvas import Canvas
from .._strokes import FixedDashes, bond_dashes, paint_head
from .._xml import group, line, path, path_data
from .contacts import raster_contact

# ChemDraw 25.5 uses one track and the specified display for these exact
# orders. Preserve the input token in SVG without collapsing query flags.
_SINGLE_TRACK = {
    BondOrder.IONIC: "ionic",
    BondOrder.HYDROGEN: "hydrogen",
    BondOrder.THREE_CENTER: "threecenter",
}


def _stroke(canvas: Canvas, item: etree.Element, track: Track, color: str, pen: Pen) -> None:
    display = track.display
    a, b = track.line.start, track.line.end
    width = track.width
    if display is Display.DOTTED_HYDROGEN:
        stroke = line(item, a, b, color, width, cap="round")
        canvas.dashes.append(FixedDashes(stroke, pen.spacing / 2, cap_width=width))
    elif display in (Display.DOT, Display.DASH_DOT):
        pitch = number(max(width * 2, pen.spacing))
        dots = f"0 {pitch}"
        pattern = f"{pitch} {pitch} {dots}" if display is Display.DASH_DOT else dots
        stroke = line(item, a, b, color, width, dash=pattern, cap="round")
    elif display is Display.DASH:
        stroke = line(item, a, b, color, width, dash=bond_dashes(track.length, pen.spacing))
    else:
        line(item, a, b, color, width)
        return
    if track.phase:
        stroke.set("stroke-dashoffset", number(track.phase))


def paint_bond(canvas: Canvas, bond: Bond, drawing: BondGeometry) -> None:
    color = canvas.style.color(bond, bond.color)
    item = group(bond)
    if (order := _SINGLE_TRACK.get(bond.order)) is not None:
        item.set("data-cdxml-order", order)
    for part in drawing.parts(raster_contact if canvas.raster else None):
        if isinstance(part, Track):
            _stroke(canvas, item, part, color, drawing.pen)
        elif isinstance(part, Head):
            paint_head(item, part, color, drawing.pen.width)
        else:
            d = " ".join(path_data(p) for p in part.paths)
            if part.width:
                path(item, d, color, part.width)
            else:
                path(item, d, "none", 0, fill=color)
    canvas.paint(
        item, drawing.frame, bond.z, alpha=bond.alpha, draft_ink=drawing.draft_ink, perspective=bond
    )
