"""Local controls for strokes and rectangles, independent of native geometry."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import replace
from enum import StrEnum
from typing import NamedTuple

from .bounds import EdgeMargins
from .changes import Control, edit
from .chemistry import DividerSpec
from .coordinates import ORIGIN, Point, Space, number, positive
from .pens import FLAT, NO_HEADS, ArrowStyle, BondPen, Depths, LinePattern
from .style import Colored


class Ellipse(NamedTuple):
    """Directions in the stroke's frame, normalized to one major radius."""

    major: Point
    minor: Point


class AxisGuide(NamedTuple):
    """Saved axis points in the local shaft frame.

    Straight shafts may retain inactive axes. A hand-drawn ellipse can also
    disagree with a nominal turn at rounded endpoints. Move the guides with
    the shaft until a new curve calls for an exact fit.
    """

    center: Point | None
    major: Point | None
    minor: Point | None
    inactive_sweep: float | None = None
    inactive_head: Point | None = None
    inactive_tail: Point | None = None


class Bend(NamedTuple):
    sweep: float
    ellipse: Ellipse | None = None
    guide: AxisGuide | None = None
    depths: Depths = FLAT


class StrokeKind(StrEnum):
    LINE = "line"
    DIVIDER = "divider"
    ARC = "arc"
    ARROW = "arrow"


class SpacingPen(NamedTuple):
    """Ordinary width on a bold shaft, local when used and physical while dormant."""

    width_cm: float
    active: bool

    def physical(self, zoom: float) -> float:
        return self.width_cm * zoom if self.active else self.width_cm


class StrokePen(NamedTuple):
    """Active local widths. A bold pair can have an independent spacing width."""

    width_cm: float
    pattern: LinePattern = LinePattern.SOLID
    spacing: SpacingPen | None = None
    pitch_cm: float | None = None
    opacity: float = 1
    explicit_solid: bool = False
    # An explicit source override belongs to the document even while dormant.
    # A bold width created by a draft has no such independent meaning.
    source_bold_cm: float | None = None

    @property
    def bold(self) -> bool:
        return self.pattern in (LinePattern.BOLD, LinePattern.DASHED_BOLD)


class Outline(Colored):
    def __init__(
        self,
        parent: Space,
        at: Point,
        *,
        pen: StrokePen | None = None,
        depths: Depths = FLAT,
    ) -> None:
        super().__init__(parent, at)
        self._pen = pen or StrokePen(self.units.stroke_cm)
        self._depths = depths

    @property
    def depths(self) -> Depths:
        return self._depths

    @property
    def pen(self) -> StrokePen:
        return self._pen

    @property
    def stroke_width(self) -> float:
        """Local thickness in the current unit, before parent and shape scaling."""
        return self.units.read_length(self._pen.width_cm)

    @stroke_width.setter
    @edit
    def stroke_width(self, value: float) -> None:
        width = self._input_length(Control.STROKE_WIDTH, positive(value))
        if not self._same_length(self._pen.width_cm, width):
            self._record(Control.STROKE_WIDTH, self._pen.width_cm, width)
            self._pen = self._pen._replace(width_cm=width)


class Shaft(Outline, ABC):
    """A directed stroke and a pair share the same pen and end decorations."""

    def __init__(
        self,
        parent: Space,
        at: Point,
        *,
        pen: StrokePen | None,
        depths: Depths,
        arrow_style: ArrowStyle,
        guide: AxisGuide | None,
        margins: EdgeMargins | None,
    ) -> None:
        super().__init__(parent, at, pen=pen, depths=depths)
        self._arrow_style = arrow_style
        self._guide = guide
        self._margins = margins

    @property
    def guide(self) -> AxisGuide | None:
        return self._guide

    @property
    def margins(self) -> EdgeMargins | None:
        return self._margins

    @property
    @abstractmethod
    def ends_cm(self) -> tuple[Point, Point]:
        """Tail and head in page coordinates, after composing all local frames."""

    @property
    def pattern(self) -> LinePattern:
        return self.pen.pattern

    @pattern.setter
    @edit
    def pattern(self, value: LinePattern | str) -> None:
        if isinstance(self, Stroke) and self.kind is StrokeKind.DIVIDER:
            raise ValueError("a stage divider uses a bond pen")
        pattern = LinePattern(value)
        if pattern is self.pattern:
            return
        # A bold equilibrium shaft keeps the current ordinary width for its
        # gap and heads, even if the user changes the bold pen before layout.
        spacing = None
        if pattern in (LinePattern.BOLD, LinePattern.DASHED_BOLD):
            spacing = SpacingPen(self.pen.width_cm, True)
        self._set_pen(pattern, spacing)

    def _set_pen(self, pattern: LinePattern, spacing: SpacingPen | None) -> None:
        if spacing:
            active = self.arrow_style.equilibrium and not (isinstance(self, Stroke) and self.sweep)
            if active != spacing.active:
                zoom = self.world.zoom
                width = spacing.physical(zoom)
                spacing = SpacingPen(width / zoom if active else width, active)
        before = self.pattern, self.pen.spacing
        if before != (pattern, spacing):
            self._record(Control.PATTERN, before, (pattern, spacing))
            self._pen = self.pen._replace(pattern=pattern, spacing=spacing)

    @property
    def arrow_style(self) -> ArrowStyle:
        return self._arrow_style

    @arrow_style.setter
    @edit
    def arrow_style(self, value: ArrowStyle) -> None:
        if type(value) is not ArrowStyle:
            raise TypeError("expected an ArrowStyle")
        if isinstance(self, Stroke):
            if self.kind is not StrokeKind.ARROW:
                raise ValueError("only an arrow can change its heads")
        elif not value.paired:
            raise ValueError("an equilibrium arrow needs two half heads")
        old = self._arrow_style
        self._record(Control.ARROW_PAINT, old.paint, value.paint)
        self._record(
            Control.HEADS,
            replace(old, fill=None, mark=None, dipole=None),
            replace(value, fill=None, mark=None, dipole=None),
        )
        self._arrow_style = value
        self._set_pen(self.pattern, self.pen.spacing)


class Stroke(Shaft):
    def __init__(
        self,
        parent: Space,
        start: Point,
        end: Point,
        kind: StrokeKind,
        sweep: float,
        color: str | None,
        *,
        ellipse: Ellipse | None = None,
        directed_ends: bool = False,
        guide: AxisGuide | None = None,
        margins: EdgeMargins | None = None,
        angle: float = 0,
        zoom: float = 1,
        pen: StrokePen | None = None,
        divider_pen: BondPen | None = None,
        divider_spec: DividerSpec | None = None,
        arrow_style: ArrowStyle | None = None,
        depths: Depths = FLAT,
    ) -> None:
        if kind is StrokeKind.DIVIDER:
            divider_pen = divider_pen or BondPen()
            width = divider_pen.line_cm or parent.units.stroke_cm / divider_pen.inherited_zoom
            pen = StrokePen(width)
        if arrow_style is None:
            arrow_style = ArrowStyle() if kind is StrokeKind.ARROW else NO_HEADS
        super().__init__(
            parent,
            start,
            pen=pen,
            depths=depths,
            arrow_style=arrow_style,
            guide=guide,
            margins=margins,
        )
        self._divider_pen = divider_pen
        self._divider_spec = divider_spec
        self.rotate(angle)
        self.scale(zoom)
        self._vector = self.local.inverse(self._units.point(end))
        if self._vector == ORIGIN:
            raise ValueError("a stroke needs two different points")
        self._kind = kind
        # Independent head and tail controls survive removing and refitting
        # ellipse guides, even on a legacy line graphic with zero depth.
        self._directed_ends = directed_ends or kind in (StrokeKind.ARC, StrokeKind.ARROW)
        self.color = self.units.stylesheet.ink if color is None else color
        self._ellipse = ellipse
        self._sweep = self._turn(sweep)

    @property
    def divider_spec(self) -> DividerSpec | None:
        return self._divider_spec

    @property
    def divider_pen(self) -> BondPen:
        source = self._divider_pen
        if source is None:
            raise ValueError("only a stage divider has a bond pen")
        inherited = self.units.stroke_cm / source.inherited_zoom
        if source.line_cm is None and self._same_length(self.pen.width_cm, inherited):
            return source
        return replace(source, line_cm=self.pen.width_cm)

    @property
    def kind(self) -> StrokeKind:
        return self._kind

    @property
    def directed_ends(self) -> bool:
        """True for independently authored endpoints that can support a bend."""
        return self._directed_ends

    @property
    def ellipse(self) -> Ellipse | None:
        return self._ellipse

    @property
    def sweep(self) -> float:
        return self._sweep

    @sweep.setter
    @edit
    def sweep(self, value: float) -> None:
        sweep = self._turn(value)
        if sweep == self.sweep:
            return
        before = Bend(self.sweep, self.ellipse, self.guide, self.depths)
        # Straightening explicitly removes the fitted axes. Retaining just
        # their former depth would make the next bend depend on a prior save.
        depths = self.depths if sweep else Depths(self.depths.head, self.depths.tail)
        after = Bend(sweep, self.ellipse if sweep else None, depths=depths)
        self._record(Control.SWEEP, before, after)
        self._sweep, self._ellipse, self._guide, self._depths = after
        self._set_pen(self.pattern, self.pen.spacing)

    def _turn(self, value: float) -> float:
        sweep = number(value)
        if sweep and not self.directed_ends:
            raise ValueError("a curved stroke needs an arc or arrow")
        if abs(sweep) >= 360 or (self.kind == StrokeKind.ARC and not sweep):
            raise ValueError("a curved stroke needs a nonzero sweep smaller than one turn")
        return sweep

    @property
    def ends_cm(self) -> tuple[Point, Point]:
        pose = self.world
        return pose.origin, pose.apply(self._vector)

    @property
    def end(self) -> Point:
        return self._units.read(self._local.apply(self._vector))

    @end.setter
    @edit
    def end(self, value: Point) -> None:
        vector = self.local.inverse(self._units.point(value))
        original, original_guide = self._original(Control.END, (self._vector, self.guide))
        if self._units.read(self._local.apply(original)) == value:
            vector = original
        if vector == ORIGIN:
            raise ValueError("a stroke needs two different points")
        if self._same_vector(self._vector, vector):
            return
        guide = None if self.sweep else self.guide
        if vector == original and original_guide and self.sweep:
            # A fitted arc loses its manual axes only while its endpoint is
            # displaced. A separate bend still owns its new axis convention.
            change = self.units.__cdxml_changes__.change(self)
            if change and Control.SWEEP not in change:
                guide = original_guide
        self._record(Control.END, (self._vector, self.guide), (vector, guide))
        self._vector = vector
        self._guide = guide


class RectangleGuide(NamedTuple):
    """Corner direction, page-grid edge offsets and optional imported decoration."""

    reverse_x: bool = False
    reverse_y: bool = False
    unknown_style: int | None = None
    inactive_radius: float | None = None
    margins: EdgeMargins | None = None
    minor_direction: Point = (0.0, 1.0)
    complete_frame: bool = True
    implicit_axes: bool = False


class Rectangle(Outline):
    def __init__(
        self,
        parent: Space,
        at: Point,
        size: Point,
        radius: float,
        dashed: bool,
        color: str | None,
        *,
        filled: bool = False,
        pen: StrokePen | None = None,
        depths: Depths = FLAT,
        guide: RectangleGuide | None = None,
    ) -> None:
        super().__init__(parent, at, pen=pen, depths=depths)
        width, height = size
        self._size = self._units.point((positive(width), positive(height)))
        self._radius = self._units.length(radius)
        self._guide = guide
        if self._radius < 0 or (guide is None and self._radius > min(self.size_cm) / 2):
            raise ValueError("corner radius must fit inside the rectangle")
        self._dashed = dashed
        self._filled = filled
        self.color = self.units.stylesheet.ink if color is None else color

    @property
    def guide(self) -> RectangleGuide | None:
        return self._guide

    @property
    def filled(self) -> bool:
        return self._filled

    @filled.setter
    @edit
    def filled(self, value: bool) -> None:
        self._record(Control.FILLED, self._filled, value)
        self._filled = value

    @property
    def dashed(self) -> bool:
        return self._dashed

    @dashed.setter
    @edit
    def dashed(self, value: bool) -> None:
        self._record(Control.DASHED, self._dashed, value)
        self._dashed = value

    @property
    def size_cm(self) -> Point:
        return self._size

    @property
    def radius_cm(self) -> float:
        return min(self._radius, min(self._size) / 2)

    @property
    def preferred_radius_cm(self) -> float:
        """The unclipped radius reappears when a small imported box grows."""
        return self._radius

    @property
    def size(self) -> Point:
        return self._units.read(self.size_cm)

    @size.setter
    @edit
    def size(self, size: Point) -> None:
        w, h = size
        new = self._units.point((positive(w), positive(h)))
        original = self._original(Control.SIZE, self._size)
        if self._units.read(original) == size:
            new = original
        if self.radius_cm > min(new) / 2:
            raise ValueError("corner radius must fit inside the rectangle")
        if self._same_vector(self._size, new):
            return
        self._record(Control.SIZE, self._size, new)
        self._size = new

    @property
    def radius(self) -> float:
        return self._units.read_length(self.radius_cm)

    @radius.setter
    @edit
    def radius(self, value: float) -> None:
        radius = self._input_length(Control.RADIUS, value)
        if not 0 <= radius <= min(self._size) / 2:
            raise ValueError("corner radius must fit inside the rectangle")
        if self._same_length(self._radius, radius):
            return
        self._record(Control.RADIUS, self._radius, radius)
        self._radius = radius
