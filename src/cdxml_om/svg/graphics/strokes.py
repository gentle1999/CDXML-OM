"""Encode measured line, arrow and curve geometry as SVG strokes."""

from __future__ import annotations

from typing import Literal

from lxml import etree

from cdxml_om._generated.enums import FillType, GraphicType, OrbitalType
from cdxml_om._generated.models import Arrow, Curve, Graphic
from cdxml_om.geometry.graphics.curves import curve_fill
from cdxml_om.geometry.graphics.strokes import Drawing
from cdxml_om.geometry.paths import Line, Path

from .._canvas import Canvas
from .._strokes import FixedDashes, GraphicOutline, paint_head, pixel_step
from .._xml import group, line, path, path_data
from ..components.style import diagram_fill


def emit_strokes(
    canvas: Canvas,
    item: etree.Element,
    drawing: Drawing,
    color: str,
    fill: str,
    *,
    fit_heads: bool = False,
    shaded: Literal["lobe", "curve"] | None = None,
) -> GraphicOutline | None:
    # Only the shaft is replaced by a polygon. Hollow and angle tips
    # still need their own pen, even when the shaft now has zero width.
    head_width = drawing.width
    if canvas.export_dpi == 300 and drawing.endpoints is not None:
        pixel = 72 / canvas.export_dpi
        drawing = drawing.straight_grid(pixel, pixel_step(drawing.width, 1 / pixel))
        if drawing.filled:
            fill = color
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
            if shaded:
                canvas.shade_contour(item, shape, color, lobe=shaded == "lobe")
            stroke = path(item, path_data(shape), color if width else "none", width, fill=fill)
            if shaded and not part.heads:
                canvas.hairlines.append(stroke)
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
            # On the fixed Mac PNG grid a solid tip is filled only. Even
            # a hairline pen expands the wings and fills in the rear notch.
            if canvas.export_dpi == 300 and head.solid:
                path(item, path_data(head.outline), "none", 0, fill=color)
            elif drawing.equilibrium:
                canvas.hairlines.append(path(item, path_data(head.outline), color, 0, fill=color))
            else:
                paint_head(
                    item,
                    head,
                    color,
                    head_width,
                    full_heads=canvas.full_heads if fit_heads else None,
                )
        if drawing.outline is not None:
            outline = (
                GraphicOutline(drawing.outline)
                if drawing.equilibrium or not width
                else GraphicOutline(drawing.outline, stroke, width, rounded=drawing.rounded)
            )
        elif canvas.raster and width and drawing.endpoints is not None and not drawing.equilibrium:
            # Curved shafts and axis-aligned rules use integral pen widths
            # in a 300 dpi export, including rules with no head.
            if (
                isinstance(shape, Path)
                or shape.start.x == shape.end.x
                or shape.start.y == shape.end.y
            ):
                canvas.diagram_pens.append(GraphicOutline(drawing.frame, stroke, width))
    return outline


def paint_drawing(canvas: Canvas, obj: Arrow | Curve | Graphic, drawing: Drawing) -> None:
    color = canvas.style.color(obj, obj.color)
    item = group(obj)
    fill = color if drawing.filled else "none"
    shaded: Literal["lobe", "curve"] | None = None
    if (
        isinstance(obj, Graphic)
        and obj.graphic_type == GraphicType.ORBITAL
        and obj.orbital_type == OrbitalType.LOBE_SHADED
    ):
        shaded = "lobe"
    elif isinstance(obj, Curve) and curve_fill(obj) == FillType.SHADED:
        shaded = "curve"
    if (
        isinstance(obj, Graphic)
        and obj.graphic_type == GraphicType.ORBITAL
        and obj.orbital_type == OrbitalType.LOBE
    ):
        fill = canvas.background
    elif isinstance(obj, Arrow) and any(
        isinstance(part.shape, Path) and part.shape.closed for part in drawing.strokes
    ):
        if obj.fill_type == FillType.SHADED:
            fill = canvas.shade(color)
        elif obj.fade_percent is not None or obj.fill_type == FillType.SOLID:
            fade = obj.fade_percent if obj.fade_percent is not None else 1000
            fill = diagram_fill(color, fade, obj.fill_type)
    elif (
        isinstance(obj, Curve)
        and obj.fade_percent is not None
        and not drawing.filled
        and not shaded
    ):
        # SVG closes an open subpath for filling but strokes only its
        # authored segments. This is also how faded native curves overlap.
        fill = diagram_fill(color, obj.fade_percent, obj.fill_type)
    outline = emit_strokes(
        canvas,
        item,
        drawing,
        color,
        fill,
        fit_heads=not isinstance(obj, Curve),
        shaded=shaded,
    )
    canvas.paint(item, drawing.frame, obj.z, alpha=obj.alpha, outline=outline)
