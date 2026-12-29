"""Upright equilibrium captions share one placement rule across edits and import."""

from __future__ import annotations

from dataclasses import replace
from functools import partial

from cdxml_om._generated.models import Arrow, Group, Text
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.coordinates import STORED, GeometryModel
from cdxml_om.geometry.coordinates.bindings import ANGLE, BOX, POSITION, RUN_SIZE
from cdxml_om.geometry.coordinates.state import Control as NativeControl
from cdxml_om.geometry.operations.context import FollowerTarget
from cdxml_om.geometry.operations.equilibrium import (
    CaptionSide,
    Placement,
    Stack,
    arrange_captions,
    members,
)

from ..changes import Control
from ..coordinates import Unit
from ..drawing import Attachment, EquilibriumArrow, Side, Surface
from .context import Delta, Projection, pt
from .inputs import CAPTION_METRICS
from .readers import optional
from .readers.shapes import pair_shape
from .text import read_caption, scaled_runs


class CaptionStack:
    """Measure native runs at a shared local origin and stack their visible frames."""

    def __init__(self, arrow: Arrow, zoom: float, *, resize: bool = False) -> None:
        frame = arrow.geometry.bounds
        if frame is None:
            raise ValueError("cannot place labels on an unmeasurable arrow")
        self.zoom = zoom
        self.resize = resize
        self.physical = Stack(arrow, frame)
        self.placements = GeometryModel()

    def apply(self, ctx: Projection) -> None:
        """No reader should observe only part of a restacked set of captions."""
        if next(iter(self.placements), None) is not None:
            writes = (ANGLE, POSITION, BOX, RUN_SIZE) if self.resize else (ANGLE, POSITION, BOX)
            ctx.doc.__cdxml_project_geometry__(self.placements, writes=writes)

    def target(self, text: Text, label: Attachment) -> Placement | None:
        if self.resize:
            for run, size in scaled_runs(text, label.lettering, self.zoom):
                self.placements.set(run, RUN_SIZE, size)
        return self.physical.placement(
            text,
            CaptionSide(label.side),
            pt(label.gap_cm * self.zoom),
            coords=self.placements if self.resize else STORED,
        )

    def advance(self, side: Side, box: BoundingBox) -> None:
        self.physical.advance(CaptionSide(side), box)


def follow_stack(item: EquilibriumArrow, ctx: Projection, delta: Delta) -> FollowerTarget | None:
    """Resolve existing captions directly in a gesture's final coordinate model."""
    # Before the typed field stage a gesture cannot yet see newly authored
    # pen and arrowhead settings. A stationary candidate includes those too.
    pens = (
        Control.PATTERN in delta.change
        or Control.HEADS in delta.change
        or (Control.STROKE_WIDTH in delta.change and delta.scale == 1)
    )
    resize = (
        delta.replaces_motion and delta.displacement is not None and delta.displacement.factor != 1
    )
    if (
        not item.label_count
        or Control.LABELS in delta.change
        or (pens and not delta.parameterized and (not ctx.collecting or ctx.restored.get(item)))
        or (delta.placement and not delta.carried)
        or (Control.LENGTH in delta.change and not delta.carried)
        or (resize and not ctx.collecting)
    ):
        return None
    ctx.require_inputs(CAPTION_METRICS)
    zoom = item.world.zoom
    rows = tuple(
        (
            text,
            CaptionSide(label.side),
            pt(label.gap_cm * zoom) if label.placement is None else None,
        )
        for text, label in zip(ctx.read_captions(item), item.labels, strict=True)
    )
    automatic = tuple(text for text, _, gap in rows if gap is not None)
    if not automatic:
        return None
    arrange = arrange_captions(ctx.native(item, Arrow), rows)
    if not resize:
        return FollowerTarget(arrange, automatic)
    sizes = tuple(
        tuple(
            NativeControl(run, RUN_SIZE, size)
            for run, size in scaled_runs(text, label.lettering, zoom)
        )
        for (text, _, gap), label in zip(rows, item.labels, strict=True)
        if gap is not None
    )
    return FollowerTarget(arrange, automatic, parts=sizes)


def _layer(part: Group | Text) -> int | None:
    return optional(lambda: part.z)


def caption_layer(item: EquilibriumArrow, index: int, default: int) -> int:
    if style := item.units.presentation:
        return style.layers.get((item, "caption", index), default)
    return default


def group_layer(item: EquilibriumArrow) -> int | None:
    if style := item.units.presentation:
        return style.layers.get((item, "group"))
    return None


def recover_equilibrium(group: Group, ctx: Projection, parent: Surface) -> EquilibriumArrow | None:
    """An unmarked nearby caption stays independent even when its arrow is selected."""
    if (parts := members(group)) is None:
        return None
    arrow, labels = parts
    frame = arrow.geometry.bounds
    if frame is None:
        return None
    item = pair_shape(arrow, ctx, parent, grouped=True)
    if item is None:
        return None
    stack = CaptionStack(arrow, item.world.zoom)
    for text, caption_side in labels:
        side = Side(caption_side)
        label = read_caption(text, ctx, item, bind=False)
        box = text.geometry.bounds
        if not label or not box or label.size <= 0:
            return None
        gap = stack.physical.gap(caption_side, box)
        attachment = Attachment(
            side,
            Unit.PT.convert(gap, Unit.CM) / item.world.zoom,
            label.lettering,
            label.layer,
        )
        target = optional(partial(stack.target, text, attachment))
        if not target or not target.matches(text):
            # Side alone is insufficient for a manually placed caption.
            # Store the recovered baseline in the pair's own local frame.
            attachment = replace(attachment, placement=label.local, gap_cm=0)
        item.add_label(attachment)
        stack.advance(side, box)
    # An incomplete group stays a group. Only a fully recovered arrow can
    # acquire the text identities and native bindings of all its captions.
    ctx.bind(item, arrow)
    ctx.alias(item, group)
    ctx.bind_captions(item, group.texts)
    for text in ctx.captions[item]:
        ctx.alias(item, text)
    return item


def member_layers(ctx: Projection) -> dict[object, int]:
    """Recover physical layers of the members owned by one logical arrow."""
    layers: dict[object, int] = {}
    for item, texts in ctx.captions.items():
        group = ctx.objects[item].parent
        if isinstance(group, Group) and (z := _layer(group)) is not None:
            layers[item, "group"] = z
        for i, text in enumerate(texts):
            layers[item, "caption", i] = _layer(text) or 0
    return layers
