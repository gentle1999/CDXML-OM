"""The upright caption constraint shared by imported and newly placed arrows."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from cdxml_om._generated.enums import ArrowheadSide, Justification
from cdxml_om._generated.models import Annotation, Arrow, Group, Text
from cdxml_om.core.errors import CodecError, ReferenceResolutionError
from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.markers import Hint, Role

from ..coordinates import STORED, Coordinates, GeometryModel
from ..coordinates.bindings import ANGLE, BOX, POSITION, RUN_SIZE
from ..graphics.strokes import Drawing
from ..primitives import clean
from ..style import DrawingStyle
from ..text.metrics import measure_text
from ..text.placement import Placement as TextPlacement
from ..text.placement import place_text
from ..visibility import visible
from .authored import has_hint, hint
from .context import Follower, GeometryContext, GeometrySource


class CaptionSide(StrEnum):
    ABOVE = "above"
    BELOW = "below"
    LEFT = "left"
    RIGHT = "right"


_SIDES = {s.value: s for s in CaptionSide}
_HALVES = (ArrowheadSide.HALF_LEFT, ArrowheadSide.HALF_RIGHT)


def paired(arrow: Arrow) -> bool:
    """A straight pair already encodes orientation in its shaft endpoints."""
    return (
        not arrow.angular_size
        and arrow.arrowhead_head in _HALVES
        and arrow.arrowhead_tail in _HALVES
        and hint(arrow, Hint.ROLE) != Role.FLEXIBLE_SHAFT
    )


def members(group: Group) -> tuple[Arrow, list[tuple[Text, CaptionSide]]] | None:
    """A group with ordinary children or its own axes keeps ordinary group semantics."""
    if len(group.arrows) != 1 or has_hint(group, Hint.AXES):
        return None
    if any(not isinstance(i, (Arrow, Text, Annotation)) for i in group.iter_children()):
        return None
    arrow = group.arrows[0]
    if not visible(arrow) or not paired(arrow):
        return None
    labels: list[tuple[Text, CaptionSide]] = []
    for text in group.texts:
        side = _SIDES.get(hint(text, Hint.SIDE) or "")
        if not side or not visible(text):
            return None
        labels.append((text, side))
    return arrow, labels


@dataclass(frozen=True, slots=True)
class Placement:
    point: Point2D
    box: BoundingBox

    def matches(self, text: Text, coords: Coordinates = STORED) -> bool:
        """A side alone does not authorize replacing a hand-adjusted frame."""
        p, b = coords.anchor(text), coords.box(text)
        if (
            not p
            or not b
            or coords.rotation(text)
            or text.justification is not Justification.CENTER
            or hint(text, Hint.ROLE) == Role.MANUAL_LABEL
        ):
            return False
        return (
            max(
                abs(p.x - self.point.x),
                abs(p.y - self.point.y),
                abs(b.left - self.box.left),
                abs(b.top - self.box.top),
                abs(b.right - self.box.right),
                abs(b.bottom - self.box.bottom),
            )
            <= 1e-7
        )

    def project(self, text: Text, target: GeometryModel) -> None:
        if target.rotation(text):
            target.set(text, ANGLE, None)
        target.set(text, POSITION, self.point)
        target.set(text, BOX, self.box)


def _edges(box: BoundingBox) -> dict[CaptionSide, float]:
    return {
        CaptionSide.ABOVE: box.top,
        CaptionSide.BELOW: box.bottom,
        CaptionSide.LEFT: box.left,
        CaptionSide.RIGHT: box.right,
    }


class Stack:
    """Measure runs at one upright baseline and stack visible frames in page points."""

    def __init__(self, arrow: Arrow, frame: BoundingBox) -> None:
        self.x = (frame.left + frame.right) / 2
        self.y = (frame.top + frame.bottom) / 2
        self.edges = _edges(frame)
        self.local = GeometryModel()
        self.style = DrawingStyle(arrow.document.root, coords=self.local)

    def gap(self, side: CaptionSide, box: BoundingBox) -> float:
        low, high = (
            (box.left, box.right)
            if side in (CaptionSide.LEFT, CaptionSide.RIGHT)
            else (box.top, box.bottom)
        )
        before = side in (CaptionSide.LEFT, CaptionSide.ABOVE)
        return max(0.0, self.edges[side] - high if before else low - self.edges[side])

    def advance(self, side: CaptionSide, box: BoundingBox) -> None:
        self.edges[side] = _edges(box)[side]

    def placement(
        self, text: Text, side: CaptionSide, gap: float, coords: Coordinates = STORED
    ) -> Placement | None:
        # Read just this label's proposed run sizes, without copying a whole
        # motion's pending coordinates or reusing its transformed frame.
        if coords is not STORED:
            for run in text.runs:
                self.local.set(run, RUN_SIZE, coords.get(run, RUN_SIZE))
        self.local.set(text, POSITION, Point2D(0, 0))
        self.local.set(text, ANGLE, None)
        self.local.resize(text, measure_text(text, style=self.style))
        layout = place_text(self.style, text)
        if layout is None:
            return None
        b = layout.frame
        dx, dy = self.x - (b.left + b.right) / 2, self.y - (b.top + b.bottom) / 2
        edge = self.edges[side]
        if side is CaptionSide.ABOVE:
            dy = edge - gap - b.bottom
        elif side is CaptionSide.BELOW:
            dy = edge + gap - b.top
        elif side is CaptionSide.LEFT:
            dx = edge - gap - b.right
        else:
            dx = edge + gap - b.left
        # A caption built from the shaft and one carried by a transformed
        # parent share the same baseline, including exact half-step positions.
        dx, dy = clean(dx), clean(dy)
        return Placement(
            Point2D(dx, dy), BoundingBox(b.left + dx, b.top + dy, b.right + dx, b.bottom + dy)
        )


def follow_captions(group: Group, before: GeometrySource, factor: float) -> Follower | None:
    """Retain automatic gaps before applying a native motion to the complete group."""
    if not group.texts:
        return None
    try:
        if (parts := members(group)) is None:
            return None
        arrow, labels = parts
        plan = before.page(arrow)
        shaft = plan.inspect(arrow)
        if not isinstance(shaft, Drawing):
            return None
        stack = Stack(arrow, shaft.frame)
        rows: list[tuple[Text, CaptionSide, float | None]] = []
        for text, side in labels:
            if not isinstance(mark := plan.inspect(text), TextPlacement):
                return None
            gap = stack.gap(side, mark.frame)
            expected = stack.placement(text, side, gap, before.coords)
            automatic = expected and expected.matches(text, before.coords)
            rows.append((text, side, round(gap * factor, 12) if automatic else None))
            stack.advance(side, mark.frame)
    except (CodecError, ReferenceResolutionError):
        return None
    if not any(gap is not None for _, _, gap in rows):
        return None

    return arrange_captions(arrow, tuple(rows))


def arrange_captions(
    arrow: Arrow, rows: tuple[tuple[Text, CaptionSide, float | None], ...]
) -> Follower:
    """Stack automatic labels around the final shaft, respecting manual frames."""

    def arrange(layout: GeometryContext) -> None:
        plan = layout.page(arrow)
        if not isinstance(shaft := plan.inspect(arrow), Drawing):
            raise ValueError("cannot place captions on an unmeasurable arrow")
        stack = Stack(arrow, shaft.frame)
        for text, side, gap in rows:
            if gap is None:
                if not isinstance(manual := plan.inspect(text), TextPlacement):
                    raise ValueError("a manual caption needs visible text")
                frame = manual.frame
            else:
                target = stack.placement(text, side, gap, layout.coords)
                if target is None:
                    raise ValueError("an automatic caption needs visible text")
                target.project(text, layout.coords)
                frame = target.box
            stack.advance(side, frame)

    return arrange
