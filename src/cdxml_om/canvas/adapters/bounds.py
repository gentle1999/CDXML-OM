"""Recover and apply the authored part of a component's visible bounds."""

from __future__ import annotations

from cdxml_om._generated.models import Arrow, Fragment, Graphic, Group, Text
from cdxml_om.core.errors import CodecError, ReferenceResolutionError
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.coordinates import GeometryModel
from cdxml_om.geometry.coordinates.bindings import BOX
from cdxml_om.geometry.operations.context import FollowerTarget, GeometryContext
from cdxml_om.geometry.operations.transform import Transform
from cdxml_om.geometry.page import PageResolver
from cdxml_om.geometry.page.bounds import FrameOrigin, drawing_frame
from cdxml_om.geometry.page.measure import measure_scope, paper_frame
from cdxml_om.geometry.primitives import Vec, displaced_edges, swap_corners
from cdxml_om.geometry.text.metrics import measure_text

from ..bounds import EdgeMargins, ReservedFrame
from ..coordinates import Space, Unit
from ..drawing import Page
from .context import Projection, pt
from .readers import optional

_TIGHT = EdgeMargins()


def margins(saved: BoundingBox, ink: BoundingBox, zoom: float = 1.0) -> EdgeMargins:
    """Recover signed local edge offsets without retaining document coordinates."""

    if saved == ink:
        return _TIGHT

    def cm(value: float) -> float:
        return Unit.PT.convert(value, Unit.CM) / zoom

    # Margins describe physical edges. An imported pair of handles can have
    # either direction, even on a text frame, and projection must restore it.
    reverse_x = (saved.left > saved.right) != (ink.left > ink.right)
    reverse_y = (saved.top > saved.bottom) != (ink.top > ink.bottom)
    saved = swap_corners(saved, reverse_x, reverse_y)
    return EdgeMargins(
        cm(ink.left - saved.left),
        cm(ink.top - saved.top),
        cm(saved.right - ink.right),
        cm(saved.bottom - ink.bottom),
        reverse_x,
        reverse_y,
    )


def expand(ink: BoundingBox, padding: EdgeMargins, zoom: float = 1.0) -> BoundingBox:
    """Use the same rounding and inversion fallback as a live native edit."""
    if padding == _TIGHT:
        return ink
    residual = BoundingBox(
        -pt(padding.left * zoom),
        -pt(padding.top * zoom),
        pt(padding.right * zoom),
        pt(padding.bottom * zoom),
    )
    box = displaced_edges(residual, BoundingBox(0, 0, 0, 0), ink)
    return swap_corners(box, padding.reverse_x, padding.reverse_y)


def anchored(owner: Graphic | Arrow | Text, padding: EdgeMargins | None) -> FollowerTarget | None:
    """On returning to imported axes refit the original margins from the final ink."""
    if padding is None:
        return None

    def refit(layout: GeometryContext) -> None:
        if isinstance(owner, Text):
            box = measure_text(owner, style=layout.style(owner))
        else:
            raw = layout.page(owner).frame(owner)
            box = drawing_frame(owner, layout.coords, raw) if raw else None
        if box:
            layout.coords.resize(owner, expand(box, padding))

    return FollowerTarget(refit, (owner,))


def _offset(x: float, y: float, zoom: float) -> tuple[float, float]:
    return Unit.PT.convert(x, Unit.CM) / zoom, Unit.PT.convert(y, Unit.CM) / zoom


def capture_crop(ctx: Projection) -> tuple[bool, EdgeMargins | ReservedFrame | None]:
    """Classify the root crop by the same per-edge rules as a live layout."""
    root = ctx.doc.root
    if (saved := optional(lambda: root.bounding_box)) is None:
        return False, None
    if len(root.pages) == 1:
        first = root.pages[0]
        if optional(lambda: paper_frame(first, saved, first.bounding_box)):
            return True, None
    drawing = ctx.doc.__cdxml_drawing__(root)
    ink = optional(lambda: drawing.measure_extent(root))
    if ink and FrameOrigin(saved, ink, drawing.style(root).line_width).follows_ink:
        return False, margins(saved, ink)
    return False, ReservedFrame(
        _offset(saved.left, saved.top, 1),
        _offset(saved.right, saved.bottom, 1),
        margins(saved, ink) if ink else None,
    )


def restore_crop(ctx: Projection, page: Page) -> None:
    """Project the document crop only once all child frames can contribute."""
    style = page.units.presentation
    if style is None or style.crop is None:
        return
    root = ctx.doc.root
    ink = ctx.doc.__cdxml_drawing__(root).measure_extent(root)
    frame = style.crop
    if isinstance(frame, ReservedFrame):
        target = _fit(frame, ink, Transform())
    else:
        target = expand(ink, frame) if ink else None
    with ctx.doc.__cdxml_constructing__():
        root.bounding_box = target


def capture(ctx: Projection, page: Page, frames: dict[Space, EdgeMargins | ReservedFrame]) -> None:
    """Read a group or fragment's framing convention after its members are known."""
    for item in ctx.added_on(page):
        if not isinstance(native := ctx.objects[item], (Fragment, Group)):
            continue
        try:
            if (saved := native.bounding_box) is None:
                continue
            plan = ctx.doc.__cdxml_drawing__(native).page(native)
            ink = measure_scope(plan, native)
        except (CodecError, ReferenceResolutionError):
            continue
        if ink and FrameOrigin(saved, ink, plan.style.line_width).follows_ink:
            frames[item] = margins(saved, ink)
            continue
        item.retain_frame()
        zoom = ctx.zoom(item)
        x, y = ctx.point(item, item.world.origin)
        frames[item] = ReservedFrame(
            _offset(saved.left - x, saved.top - y, zoom),
            _offset(saved.right - x, saved.bottom - y, zoom),
            margins(saved, ink, zoom) if ink else None,
        )


def _motion(ctx: Projection, item: Space) -> Transform:
    origin = ctx.point(item, item.world.origin)
    initial = item.reference_world.angle
    if item.definition:
        initial -= item.definition.reference_world.angle
    return Transform(
        destination=Vec(*origin), degrees=(ctx.angle(item) - initial) % 360, factor=ctx.zoom(item)
    )


def _fit(frame: ReservedFrame, ink: BoundingBox | None, motion: Transform) -> BoundingBox | None:
    a, b = frame.start_cm, frame.end_cm
    local = BoundingBox(pt(a[0]), pt(a[1]), pt(b[0]), pt(b[1]))
    saved = motion.envelope(local)
    prior = None
    if padding := frame.margins:
        local = swap_corners(local, padding.reverse_x, padding.reverse_y)
        prior = motion.envelope(
            BoundingBox(
                local.left + pt(padding.left),
                local.top + pt(padding.top),
                local.right - pt(padding.right),
                local.bottom - pt(padding.bottom),
            )
        )
    return FrameOrigin(saved, prior).fit(ink)


def restore(ctx: Projection, page: Page) -> None:
    """Measure all child frames before the scopes which enclose them."""
    appearance = page.units.presentation
    if not appearance or not appearance.frames:
        return
    owners = (item for item in ctx.added_on(page) if item in appearance.frames)
    coords = GeometryModel()
    resolver = PageResolver(ctx.doc.root, coords)
    changes: list[tuple[Fragment | Group, BoundingBox]] = []
    for item in sorted(owners, key=lambda key: key.depth, reverse=True):
        native = ctx.objects[item]
        assert isinstance(native, (Fragment, Group))
        frame = appearance.frames[item]
        ink = measure_scope(resolver.page(native), native, framed=True)
        if isinstance(frame, ReservedFrame):
            target = _fit(frame, ink, _motion(ctx, item))
        else:
            target = expand(ink, frame) if ink else None
        if target is not None:
            coords.set(native, BOX, target)
            changes.append((native, target))
    with ctx.doc.__cdxml_constructing__():
        for native, target in changes:
            native.bounding_box = target
