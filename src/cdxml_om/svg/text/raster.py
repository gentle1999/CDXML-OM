"""Position selectable type on the 300 dpi grid used by ChemDraw 26 for Mac."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from math import floor, radians

from lxml import etree

from cdxml_om._generated.enums import Justification
from cdxml_om.geometry.primitives import Vec, number
from cdxml_om.geometry.text.kerning import advances, pair_adjustment
from cdxml_om.geometry.text.metrics import TextLine, anchor_fraction
from cdxml_om.geometry.text.runs import Span
from cdxml_om.geometry.text.styles import arial_advance

from .._xml import child

_PIXEL = 72 / 300

# Advances in the Symbol face, in 1/2048 em. Use only known glyphs for
# per-character positioning. Other runs keep the browser's own metrics.
_SYMBOL = {
    **dict.fromkeys("ΑΧΗΚΝΟ", 1479),
    "Β": 1366,
    **dict.fromkeys("ΕΤΖ", 1251),
    **dict.fromkeys("Ι()", 682),
    **dict.fromkeys("Γηϕσ", 1235),
    **dict.fromkeys("ϑα", 1292),
    **dict.fromkeys("Λωψ", 1405),
    **dict.fromkeys("ΠΩ", 1573),
    **dict.fromkeys("ςετ", 899),
    **dict.fromkeys("βχκλοπρ+−", 1124),
    **dict.fromkeys("δζ", 1012),
    **dict.fromkeys("φνθ", 1067),
    **dict.fromkeys("μυ", 1180),
    "Δ": 1253,
    "Φ": 1563,
    "Μ": 1821,
    "Θ": 1518,
    "Ρ": 1139,
    "Σ": 1212,
    "Υ": 1413,
    "Ξ": 1321,
    "Ψ": 1628,
    "γ": 842,
    "ι": 674,
    "ϖ": 1460,
    "ξ": 1010,
    " ": 512,
    "°": 819,
}


def _advances(span: Span) -> tuple[float, ...] | None:
    if span.font == "Symbol" and all(c in _SYMBOL for c in span.text):
        return tuple(_SYMBOL[c] * span.em / 2048 for c in span.text)
    if span.text.replace("·", "").isascii() and (
        span.font in ("Arial", "Arial Black")
        or (span.font == "Times New Roman" and not span.face & 3)
    ):
        return advances(span.text, span.font, span.face, span.em)
    return None


def _origin(row: TextLine, center: Vec | None, *, rotated: bool) -> Vec:
    """Recover just the conventional automatic atom anchor, keeping manual offsets."""
    origin = row.origin
    if center is None or not all(s.font == "Arial" for s in row.spans):
        return origin
    size = max(s.size for s in row.spans)
    if not size or not 0.35 <= (origin.y - center.y) / size <= 0.4:
        return origin
    # Old files can carry a 0.39 em offset. On opening, the Mac centers
    # the cap height on the atom and includes the overshoot of round caps.
    rounded = not rotated and any(
        c in "COGSQ" for span in row.spans if not span.shift for c in span.text
    )
    y = center.y + (0.3642 if rounded else 0.35791) * size
    x = origin.x
    if row.anchor != Justification.CENTER:
        right = row.anchor == Justification.RIGHT
        edge = row.spans[-1 if right else 0]
        glyph = edge.text[-1 if right else 0]
        advance = arial_advance(glyph, edge.em, bold=bool(edge.face & 1))
        if not right:
            advance += pair_adjustment(edge.text[:2], edge.font, edge.face, edge.em)
        anchor = center.x + (advance if right else -advance) / 2
        if right and edge.face & 32:
            x = row.right_index_x(center)
        # A saved abbreviation can still have the old first letter's
        # width after editing (e.g. FAD). Single-atom labels can instead
        # be shifted onto a double-bond midline and must retain that shift.
        multi = len(row.spans) > 1 or len(edge.text) > 1
        tolerance = 0.09 if multi and not right and not rotated else 0.03
        if not edge.shift and abs(anchor - x) < tolerance * size:
            x = anchor
    return Vec(x, y)


def _script(span: Span) -> float:
    if span.face & 64:
        return -0.35815 * span.size
    if span.face & 32:
        return 0.21191 * span.size
    return 0.0


def _baseline(y: float, top: float, correction: float) -> float:
    return top + floor((y - top) / _PIXEL + 0.5 - 1e-8) * _PIXEL - correction


def _weight(span: Span) -> float:
    # Native stems are heavier by about 0.012 em, up to 2/3 pixel.
    return min(0.012 * span.em, _PIXEL * 2 / 3)


@dataclass(frozen=True, slots=True)
class RasterLine:
    element: etree.Element
    row: TextLine
    center: Vec | None
    rotation: tuple[Vec, float] | None = None
    saved_width: float | None = None

    def apply(self, left: float, top: float) -> None:
        """Apply native glyph advances once the output frame has been resolved."""
        spans = self.row.spans
        widths = [width for span in spans if (width := _advances(span)) is not None]
        precise = len(widths) == len(spans) and not (
            self.rotation and len(spans) == 1 and spans[0].font == "Symbol"
        )
        if self.rotation and not precise:
            return
        center = self.center
        if self.rotation and center:
            pivot, degrees = self.rotation
            center = pivot + (center - pivot).rotate(-radians(degrees))
        origin = _origin(self.row, center, rotated=bool(self.rotation))
        if (
            precise
            and not self.rotation
            and len(spans) > 1
            and (
                any(s.font == "Symbol" for s in spans)
                or any(
                    pair_adjustment(a.text[-1:] + b.text[:1], a.font, a.face, a.em)
                    for a, b in pairwise(spans)
                )
            )
        ):
            self._separate(origin, widths, left, top)
            return
        if precise:
            self._glyphs(origin, left, top, widths)
        if not self.rotation and len(spans) == 1 and spans[0].face & 4:
            self._underline(origin, spans[0])
        previous = 0.0
        y = self.row.origin.y
        for part, span in zip(self.element, spans, strict=True):
            weight = _weight(span)
            if span.font == "Symbol":
                # At native size use the font's own advances. Keep the
                # Unicode text and serif fallback on systems without Symbol.
                family = part.get("font-family", "")
                if not family.startswith("Symbol,"):
                    part.set("font-family", f"Symbol, {family}")
                part.attrib.pop("textLength", None)
                part.attrib.pop("lengthAdjust", None)
                if not self.rotation and len(spans) == 1 and span.face & 2:
                    # Symbol has no italic face. Shear about the actual
                    # baseline instead of relying on a synthetic font.
                    baseline = _baseline(origin.y + _script(span), top, weight / 2)
                    part.attrib.pop("font-style", None)
                    self.element.set(
                        "transform", f"matrix(1 0 -0.35 1 {number(0.35 * baseline)} 0)"
                    )
            elif part.get("stroke") is None:
                part.set("stroke", part.get("fill", span.color))
                part.set("stroke-width", number(weight))
                part.set("stroke-linejoin", "round")
            if self.rotation:
                continue
            # Snap each baseline independently so alternating scripts cannot drift.
            baseline = _baseline(origin.y + _script(span), top, weight / 2)
            part.set("dy", number(baseline - y))
            y = baseline
            if not precise and part.get("dx") is None:
                step = _PIXEL / 2 if span.em < 32 * _PIXEL else _PIXEL
                part.set("dx", number(-step / 2 - previous))
                previous = -step / 2

    def _underline(self, origin: Vec, span: Span) -> None:
        """Use the font's underline top and thickness, in 1/2048 em.

        Browser decoration offsets differ, and an underline painted by
        the text engine can inherit the extra stroke used on the glyphs.
        """
        if span.font == "Arial" and span.text.isascii():
            offset, weight = 217, 215 if span.face & 1 else 150
            width = sum(advances(span.text, span.font, span.face, span.em))
        elif span.font == "Arial Black" and self.saved_width:
            offset, weight = 256, 123
            width = self.saved_width
        else:
            return
        part = self.element[0]
        part.attrib.pop("text-decoration", None)
        unit = span.em / 2048
        x = origin.x - width * anchor_fraction(self.row.anchor)
        y = origin.y + _script(span) + (offset + weight / 2) * unit - _PIXEL / 2
        parent = self.element.getparent()
        assert parent is not None
        child(
            parent,
            "line",
            x1=x,
            y1=y,
            x2=x + width,
            y2=y,
            stroke=part.get("fill", span.color),
            stroke_width=weight * unit,
            opacity=part.get("opacity"),
        )

    def _separate(
        self, origin: Vec, widths: list[tuple[float, ...]], left: float, top: float
    ) -> None:
        """Isolate transforms and prevent kerning across style boundaries.

        Some SVG readers also shape Greek in the adjacent Latin face
        despite the explicit Symbol family on the tspan.
        """
        x = origin.x - anchor_fraction(self.row.anchor) * sum(map(sum, widths))
        for part, span, run in zip(list(self.element), self.row.spans, widths, strict=True):
            line = etree.Element(self.element.tag, attrib=self.element.attrib)
            self.element.addprevious(line)
            line.set("x", number(x))
            line.set("y", number(origin.y))
            line.set("text-anchor", "start")
            line.append(part)
            row = TextLine(Vec(x, origin.y), Justification.LEFT, [span])
            RasterLine(line, row, None).apply(left, top)
            x += sum(run)
        parent = self.element.getparent()
        assert parent is not None
        parent.remove(self.element)

    def _glyphs(
        self, origin: Vec, left: float, top: float, widths: list[tuple[float, ...]]
    ) -> None:
        spans = self.row.spans
        anchor = anchor_fraction(self.row.anchor)
        x = origin.x - anchor * sum(map(sum, widths))
        previous = self.row.origin - origin
        pivot, degrees = self.rotation or (origin, 0.0)
        angle = radians(degrees)
        runs: list[list[Vec]] = []
        for span, run in zip(spans, widths, strict=True):
            step = _PIXEL / 2 if span.em < 32 * _PIXEL else _PIXEL
            offsets: list[Vec] = []
            for width in run:
                if self.rotation:
                    # The export grid stays upright. Back-project each snapped
                    # glyph through the inverse text rotation before emitting
                    # the relative SVG displacements.
                    delta = Vec(x, origin.y + _script(span)) - pivot
                    point = pivot + delta.rotate(angle)
                    snapped = Vec(
                        left + floor((point.x - left) / step + 1e-8) * step,
                        _baseline(point.y, top, _weight(span) / 4),
                    )
                    shift = (snapped - pivot).rotate(-angle) + pivot - Vec(x, origin.y)
                else:
                    shift = Vec(left + floor((x - left) / step + 1e-8) * step - x, 0)
                offsets.append(shift - previous)
                previous = shift
                x += width
            runs.append(offsets)
        # SVG counts displacements after the first glyph in the anchored
        # width. Keep the first glyph at its snapped origin.
        if runs and runs[0] and anchor:
            extra = sum(d.x for run in runs for d in run) - runs[0][0].x
            runs[0][0] += Vec(anchor * extra, 0)
        self.element.set("font-kerning", "normal")
        for part, offsets in zip(self.element, runs, strict=True):
            if offsets:
                part.set("dx", " ".join(number(offset.x) for offset in offsets))
                if self.rotation:
                    part.set("dy", " ".join(number(offset.y) for offset in offsets))
