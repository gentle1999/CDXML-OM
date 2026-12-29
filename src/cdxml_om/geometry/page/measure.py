"""Aggregate resolved geometry by ownership, independently of connectivity and z order."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from itertools import chain
from math import isclose
from typing import TYPE_CHECKING, TypeAlias

from cdxml_om._generated.models import (
    Bond,
    CDXMLRoot,
    ColoredMolecularArea,
    EmbeddedObject,
    Fragment,
    Group,
    Node,
    ObjectTag,
    Page,
    Text,
)
from cdxml_om.core.geometry import BoundingBox

from ..components import Component
from ..coordinates.bindings import BOX, Role
from ..primitives import Vec, anchor_frame, bounds, rounded, shifted, union
from ..structure.bonds import BondGeometry
from ..structure.joins import miter
from ..structure.labels import NodeLabels
from ..text.metrics import measure_frame
from ..text.placement import Placement
from ..visibility import Scope
from .bounds import drawing_frame
from .extents import ExtentKind
from .resolve import PagePlan
from .selection import Member

if TYPE_CHECKING:
    from ..operations.context import GeometrySource

Container: TypeAlias = CDXMLRoot | Group | Fragment | Component


PageExtents = Mapping[Page, BoundingBox | None]


def paper_frame(page: Page, frame: BoundingBox | None, paper: BoundingBox | None) -> bool:
    """A crop explicitly equal to the full paper has no dependency on ink."""
    return (
        frame is not None
        and frame == paper
        and page.width is not None
        and page.height is not None
        and isclose(page.width, frame.right - frame.left, abs_tol=1e-9)
        and isclose(page.height, frame.bottom - frame.top, abs_tol=1e-9)
    )


def extent(
    owner: Container, layout: GeometrySource, saved: PageExtents | None = None
) -> BoundingBox | None:
    if isinstance(owner, CDXMLRoot):
        boxes: list[BoundingBox] = []
        for page in owner.pages:
            box = saved[page] if saved and page in saved else measure_scope(layout.page(page), page)
            if box is not None:
                boxes.append(box)
        return union(boxes) if boxes else None
    if isinstance(owner, Component):
        box = layout.page(owner).frame(owner)
        return rounded(box) if box else None
    return measure_scope(layout.page(owner), owner)


def _text_frames(plan: PagePlan, item: Text, framed: bool) -> Iterator[BoundingBox]:
    coords = plan.style.coords
    box = coords.box(item)
    if box is None:
        if measured := measure_frame(item, style=plan.style):
            yield anchor_frame(measured, coords.anchor(item) if framed else None)
        return
    yield box
    if coords.role(item) is Role.PLACEMENT:
        # The top-left is an input, not a crop. Ink can extend beyond it.
        if isinstance(label := plan.resolve(item), Placement):
            yield anchor_frame(
                label.frame if label.rotation else label.ink.box,
                Vec(box.left, box.top) if framed else None,
            )


def _contributions(
    plan: PagePlan, owner: Scope, *, body: bool = False, fixed: list[BoundingBox] | None = None
) -> Iterator[BoundingBox]:
    for item in plan.contents.children(owner):
        yield from _member(plan, owner, item, body=body, fixed=fixed)


def _member(
    plan: PagePlan,
    owner: Scope,
    item: Member,
    *,
    body: bool,
    framed: bool = False,
    fixed: list[BoundingBox] | None = None,
) -> Iterator[BoundingBox]:
    coords = plan.style.coords
    if isinstance(item, (Group, Fragment)):
        if plan.contents.hidden(item):
            return
        # A stored child frame is authoritative, including manual margins.
        if box := coords.box(item):
            if fixed is None:
                yield box
            else:
                yield from _partition_frame(plan, item, box, fixed)
        elif fixed is not None:
            yield from _contributions(plan, item, fixed=fixed)
        elif child := measure_scope(plan, item, framed=framed):
            yield child
    elif isinstance(item, Node):
        if (point := plan.graph.points.get(item)) is not None:
            yield bounds((point,))
        anchor = point if framed else None
        labels = plan.resolve(item)
        if isinstance(labels, NodeLabels):
            if labels.highlight:
                yield anchor_frame(labels.highlight.frame, anchor)
            if labels.generated:
                yield anchor_frame(labels.generated.frame, anchor)
            for text, placed in labels.explicit:
                yield coords.box(text) or anchor_frame(placed.frame, anchor)
        if joint := miter(plan.style, plan.graph, item):
            yield anchor_frame(bounds((joint,)), anchor)
    elif isinstance(item, Bond):
        drawing = plan.resolve(item)
        if isinstance(drawing, BondGeometry) and (ink := drawing.ink):
            edge = plan.graph.edges.get(item) if framed else None
            yield anchor_frame(ink, edge.a if edge else None)
    elif isinstance(item, Text):
        if body and isinstance(tag := item.parent, ObjectTag) and tag.parent is owner:
            # A host's own offset captions cannot define their own pivot.
            if coords.offset(tag) is not None:
                return
        if (
            fixed is not None
            and isinstance(item.parent, ObjectTag)
            and not coords.tracks(item.parent)
        ):
            fixed.extend(_text_frames(plan, item, framed))
        else:
            yield from _text_frames(plan, item, framed)
    elif isinstance(item, (ColoredMolecularArea, EmbeddedObject)):
        if frame := plan.frame(item):
            yield frame
    else:
        box = coords.box(item)
        if box is not None and coords.role(item) is Role.BOUNDS:
            yield box
            return
        if frame := plan.frame(item):
            yield drawing_frame(item, coords, frame) if framed else rounded(frame)
        elif box:
            yield box


def _limits(boxes: Iterable[BoundingBox]) -> BoundingBox:
    """Combine like edges without reordering an offset contribution.

    A saved frame can trim the left edge and the right edge by different
    amounts. After applying both offsets a *subset* of the frame may have
    left > right. It still contributes a minimum on the left and a maximum
    on the right. Only the union of all subsets must be a rectangle.
    """
    rows = tuple(boxes)
    return BoundingBox(
        min(box.left for box in rows),
        min(box.top for box in rows),
        max(box.right for box in rows),
        max(box.bottom for box in rows),
    )


def _partition_frame(
    plan: PagePlan, item: Fragment | Group, saved: BoundingBox, fixed: list[BoundingBox]
) -> Iterator[BoundingBox]:
    """Propagate a child's four saved edge offsets to both sets of extrema."""
    stationary: list[BoundingBox] = []
    moving = list(_contributions(plan, item, fixed=stationary))
    if not stationary:
        yield saved
        return
    actual = _limits(chain(stationary, moving))

    def framed(box: BoundingBox) -> BoundingBox:
        return BoundingBox(
            saved.left + box.left - actual.left,
            saved.top + box.top - actual.top,
            saved.right + box.right - actual.right,
            saved.bottom + box.bottom - actual.bottom,
        )

    fixed.append(framed(_limits(stationary)))
    if moving:
        yield framed(_limits(moving))


def _shift(lo: float, hi: float, left: float, right: float, delta: float) -> float:
    """Invert the midpoint of the union of one translated and one fixed interval."""
    if not delta:
        return 0.0
    twice = min(lo, left) + max(hi, right) + 2 * delta
    free = (twice - lo - hi) / 2
    # Either both extremes move, or one stays on the stationary interval.
    if twice < left + right:
        return min(free, twice - right - lo)
    if twice > left + right:
        return max(free, twice - left - hi)
    return free


@dataclass(slots=True)
class PlacementExtents:
    """The two sets of extrema used to invert a selection's measured midpoint."""

    moving: list[BoundingBox] = field(default_factory=list[BoundingBox])
    fixed: list[BoundingBox] = field(default_factory=list[BoundingBox])

    def include(self, plan: PagePlan, owner: Scope, offset: Vec, *, body: bool) -> None:
        stationary: list[BoundingBox] = []
        moving = list(_contributions(plan, owner, body=body, fixed=stationary))
        if not moving and not stationary and (box := plan.style.coords.box(owner)):
            moving.append(box)
        if moving:
            self.moving.append(shifted(_limits(moving), offset))
        if stationary:
            self.fixed.append(shifted(_limits(stationary), offset))

    def displacement(self, delta: Vec) -> Vec:
        if not self.fixed or not self.moving:
            return delta
        m, f = _limits(self.moving), _limits(self.fixed)
        return Vec(
            _shift(m.left, m.right, f.left, f.right, delta.x),
            _shift(m.top, m.bottom, f.top, f.bottom, delta.y),
        ).cleaned()


def measure_body(plan: PagePlan, owner: Group | Fragment) -> BoundingBox | None:
    """The body of a relative label's host, independent of that label's current position."""
    return plan.extents.measure(
        owner, ExtentKind.BODY, lambda item: _member(plan, owner, item, body=True)
    )


def measure_scope(plan: PagePlan, owner: Scope, *, framed: bool = False) -> BoundingBox | None:
    """Measure ink in the frame whose edges consume it.

    Selection handles snap to the page grid. Saved margins travel with the
    local ink and a nested unboxed fragment contributes in the same grid.
    An independent projection can request those margins before creating BOX.
    """
    framed = framed or (
        isinstance(owner, (Group, Fragment)) and plan.style.coords.present(owner, BOX)
    )
    kind = ExtentKind.FRAME if framed else ExtentKind.SELECTION
    return plan.extents.measure(
        owner, kind, lambda item: _member(plan, owner, item, body=False, framed=framed)
    )
