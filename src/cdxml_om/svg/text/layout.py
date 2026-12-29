"""Encode measured label placements and apply device-specific typography."""

from __future__ import annotations

import re
from dataclasses import dataclass

from lxml import etree

from cdxml_om._generated.enums import Justification
from cdxml_om._generated.models import Node, ObjectTag, Text
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.primitives import Vec, number
from cdxml_om.geometry.text.ink import LabelInk
from cdxml_om.geometry.text.metrics import TextLine
from cdxml_om.geometry.text.placement import (
    Placement,
)
from cdxml_om.geometry.text.runs import Span
from cdxml_om.geometry.text.styles import arial_advance

from .._canvas import Canvas, opacity
from .._xml import SPACE, child, group, rotate
from .raster import RasterLine


def _family(name: str) -> str:
    if name in ("Symbol", "Times New Roman TUR", "Times New Roman", "Times"):
        return "Times New Roman, Liberation Serif, serif"
    if not re.fullmatch(r"[\w .-]{1,100}", name):
        name = "Arial"
    return f"{name}, Liberation Sans, sans-serif"


# Median offsets in 600 dpi ChemDraw 25.5 PNGs. Flat-bottomed Arial capitals
# were compared with a horizontal rule at the saved origin, including mixed
# Symbol and subscript runs. The key is (point size, face).
_CAPTION_OFFSETS = {
    (9.95, 0): 2.0,
    (10.0, 0): 1.5,
    (10.0, 1): -1.0,
    (10.0, 33): -1.0,
    (10.0, 65): -1.75,
    (11.0, 0): 2.0,
    (12.0, 0): 0.5,
    (12.0, 3): -1.5,
}


@dataclass(frozen=True, slots=True)
class Label:
    element: etree.Element
    frame: BoundingBox
    ink: LabelInk
    draft_ink: BoundingBox | None = None


def _caption_offsets(canvas: Canvas, item: etree.Element, content: list[list[Span]]) -> None:
    """SVG dy is relative. Undo the last correction when the next style changes."""
    rows = (row for row in content if row)
    for line, row in zip(item, rows, strict=True):
        shift = pixels = 0.0
        for run, span in zip(line, row, strict=True):
            key = (span.size, span.face)
            correction = _CAPTION_OFFSETS.get(key, 0.0) if span.font == "Arial" else 0.0
            if span.font == "Symbol" and span.text == "γ" and key == (10.0, 65):
                correction = -1.25
            if correction != pixels:
                canvas.caption_offsets.append((run, span.shift - shift, correction - pixels, 0.0))
            shift, pixels = span.shift, correction


def draw_line(parent: etree.Element, row: TextLine) -> None:
    origin, anchor, spans = row.origin, row.anchor, row.spans
    text = child(
        parent,
        "text",
        x=origin.x,
        y=origin.y,
        text_anchor={
            Justification.LEFT: "start",
            Justification.RIGHT: "end",
            Justification.CENTER: "middle",
        }[anchor],
        text_rendering="geometricPrecision",
        font_kerning="none",
    )
    text.set(SPACE, "preserve")
    offset = advance = 0.0
    for span in spans:
        outline = span.symbol_stroke
        # Scaling a nested one-glyph tspan after another font can pull
        # it across the preceding run in SVG readers. Let the original
        # Symbol font advance inline Greek letters in mixed captions.
        inline = span.font == "Symbol" and len(text) and not (span.face & 1)
        family = _family(span.font)
        width = None if inline else span.fixed_width
        bearing = 0.0 if inline else span.symbol_bearing
        part = child(
            text,
            "tspan",
            font_family=f"Symbol, {family}" if inline else family,
            font_size=span.em,
            textLength=width,
            lengthAdjust="spacingAndGlyphs" if width else None,
            letter_spacing=span.em / 18 if span.text == "·" else None,
            fill=span.color,
            stroke=span.color if outline else None,
            stroke_width=outline or None,
            stroke_linejoin="round" if outline else None,
            font_weight="bold" if span.face & 1 and not outline else None,
            font_style="italic" if span.face & 2 else None,
            text_decoration="underline" if span.face & 4 else None,
            opacity=span.alpha if span.alpha != 1 else None,
            dx=(advance + bearing) or None,
            dy=(span.shift - offset) or None,
        )
        part.text = span.text
        offset = span.shift
        advance = outline * len(span.text) - bearing


def _saved_width(item: etree.Element, content: list[list[Span]], width: float) -> None:
    """Keep space advances on lines which account for the saved caption width."""
    for line, row in zip(item, (row for row in content if row), strict=True):
        if len(row) != 1:
            continue
        span = row[0]
        if span.font != "Arial" or span.face or " " not in span.text:
            continue
        if abs(arial_advance(span.text, span.em) - width) <= 0.01:
            line[0].set("textLength", number(width))
            line[0].set("lengthAdjust", "spacingAndGlyphs")


def paint_label(canvas: Canvas, source: Text | Node, plan: Placement) -> Label:
    item = group(source)
    if isinstance(source, Text) and source.alpha is not None:
        item.set("opacity", number(opacity(source.alpha)))
    for line in plan.rows:
        draw_line(item, line)
    if plan.ink.glyphs and plan.ink.glyphs.pair_offsets:
        item[0].set("font-kerning", "normal")
    if plan.rotation:
        origin, angle = plan.rotation
        rotate(item, angle, origin)
    if canvas.raster:
        node = source if isinstance(source, Node) else source.parent
        position = canvas.style.coords.anchor(node) if isinstance(node, Node) else None
        center = plan.track_center or (Vec.of(position) if position else None)
        for element, row in zip(item, plan.rows, strict=True):
            canvas.raster_placements.append(
                RasterLine(element, row, center, plan.rotation, plan.saved_width)
            )
    if plan.saved_width is not None or plan.calibrate:
        content = [row.spans for row in plan.rows]
        if plan.saved_width is not None:
            _saved_width(item, content, plan.saved_width)
            # Native 600 dpi italic stereo tags have their own placement
            # relative to the saved point, independent of regular captions.
            if (
                isinstance(source, Text)
                and isinstance(tag := source.parent, ObjectTag)
                and tag.is_explicit(ObjectTag.name)
                and tag.name == "stereo"
                and len(content) == len(content[0]) == 1
                and (span := content[0][0]).text in ("(E)", "(Z)", "(R)", "(S)")
                and (span.font, span.size, span.face) == ("Arial", 7.5, 2)
            ):
                canvas.caption_offsets.append((item[0][0], 0.0, 1.0, -0.5))
        if plan.calibrate:
            _caption_offsets(canvas, item, content)
    return Label(item, plan.frame, plan.ink, plan.draft_ink)
