"""Draw a snapshot of the spectrum's numeric samples."""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise

from cdxml_om._generated.enums import Justification
from cdxml_om._generated.models import Spectrum
from cdxml_om.core.errors import CodecError
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.primitives import Vec, bounds, corners, union
from cdxml_om.geometry.text.runs import Span

from ..coordinates.bindings import LABEL_SIZE
from ..paths import Line, Path
from ..style import DrawingStyle
from ..text.metrics import TextLine
from ..text.styles import first


@dataclass(frozen=True, slots=True)
class Plot:
    left: float
    top: float
    right: float
    bottom: float
    tick: float

    @classmethod
    def fit(cls, box: BoundingBox, titled: bool) -> Plot:
        # The plot has a one-point inset. ChemDraw reserves more room
        # below the horizontal axis in panels over one and two inches tall.
        height = box.bottom - box.top
        gap = 8.75 if height < 72 else 19.25 if height < 144 else 21.0
        left = box.left + 0.9 + 0.03 * (height - gap - 1)
        bottom = box.bottom - gap - (3.75 if titled else 0)
        right, top = box.right - 1, box.top + 1
        if (
            not math.isfinite(height)
            or not math.isfinite(right - left)
            or left >= right
            or bottom <= top
        ):
            raise CodecError("spectrum bounds leave no room for a plot")
        return cls(left, top, right, bottom, min(5.75, (right - left) * 0.03))

    def x(self, fraction: float) -> float:
        return self.left + (self.right - self.left) * fraction

    def points(self, values: tuple[float, ...]) -> list[Vec]:
        low, high = min(values), max(values)
        span = high - low
        if not math.isfinite(span):
            raise CodecError("spectrum magnitude range is too large")
        # Five percent headroom at each end. XSpacing is the full bin
        # width and the last point is one bin short of the right edge.
        step = (self.bottom - self.top) / 1.1
        return [
            Vec(
                self.x(i / len(values)),
                self.bottom - step * (0.05 + ((v - low) / span if span else 0.5)),
            )
            for i, v in enumerate(values)
        ]


@dataclass(frozen=True, slots=True)
class SpectrumDrawing:
    plot: Plot
    axes: tuple[Line | TextLine, ...]
    traces: tuple[Path, ...]
    box: BoundingBox
    frame: BoundingBox


def _trace(axes: Plot, values: tuple[float, ...]) -> tuple[Path, ...]:
    points = axes.points(values)
    if values.count(0) >= 2 and any(values) and not any(a and b for a, b in pairwise(values)):
        base = points[values.index(0)].y
        # Isolated peaks separated by explicit zeros use vertical sticks.
        return (
            Path(Vec(axes.left, base), (Vec(axes.right, base),)),
            *(Path(Vec(p.x, base), (p,)) for p in points if p.y != base),
        )
    return (Path(points[0], tuple(points[1:])),)


def _tick_step(span: float, width: float, spacing: float) -> float:
    """Choose whole-number major labels on a 1, 2, 5 scale."""
    desired = max(1.0, abs(spacing), abs(span) / min(512, max(1.0, width / 40)))
    scale = 10.0 ** math.floor(math.log10(desired))
    step = next(scale * factor for factor in (1, 2, 5, 10) if scale * factor >= desired)
    if not math.isfinite(step):
        raise CodecError("spectrum tick spacing is too large")
    return step


def _axes(
    plot: Plot,
    low: float,
    spacing: float,
    count: int,
    style: Span,
    title: str | None,
) -> Iterator[Line | TextLine]:
    span = count * spacing
    high = low + span
    if not math.isfinite(high) or span == 0 or high == low:
        raise CodecError("invalid spectrum X range")
    step = _tick_step(span, plot.right - plot.left, spacing) / 2
    start = math.ceil(min(low, high) / step)
    end = math.ceil(max(low, high) / step)
    for i in range(start, end):
        value = i * step
        x = plot.x((value - low) / span)
        length = plot.tick if i % 2 == 0 else plot.tick * 0.6
        yield Line(Vec(x, plot.bottom), Vec(x, plot.bottom + length))
        if i % 2 == 0:
            label = Span(f"{value:g}", style.font, style.size, style.face, style.color)
            baseline = plot.bottom + plot.tick * 1.15 + 0.7 * style.em
            yield TextLine(Vec(x, baseline), Justification.CENTER, [label])
    if title:
        label = Span(title, style.font, style.size, style.face, style.color)
        yield TextLine(
            Vec(plot.x(0.5), plot.bottom + plot.tick + 1.8 * style.em),
            Justification.CENTER,
            [label],
        )


def spectrum_geometry(spectrum: Spectrum, style: DrawingStyle) -> SpectrumDrawing | None:
    box = style.coords.box(spectrum)
    spacing, low = spectrum.x_spacing, spectrum.x_low
    if box is None or low is None or spacing is None or not spacing:
        style.issue(spectrum, "spectrum requires bounds, XLow and a nonzero XSpacing")
        return None
    box = bounds(corners(box))
    values = spectrum.samples
    if len(values) < 2:
        raise CodecError("expected at least two spectrum samples")
    plot = Plot.fit(box, bool(spectrum.x_axis_label))
    color = style.color(spectrum, spectrum.color)
    font = style.font(spectrum, first(spectrum.label_font, style.root.label_font))
    size = style.coords.get(spectrum, LABEL_SIZE) or style.coords.get(style.root, LABEL_SIZE) or 10
    span = Span("", font, size, (spectrum.label_face or 0) & ~96, color)
    axes = tuple(_axes(plot, low, spacing, len(values), span, spectrum.x_axis_label))
    labels = tuple(part.ink for part in axes if isinstance(part, TextLine))
    return SpectrumDrawing(plot, axes, _trace(plot, values), box, union((box, *labels)))
