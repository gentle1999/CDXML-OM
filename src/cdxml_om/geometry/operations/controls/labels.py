"""Text baselines, annotation offsets and their corresponding OM controls."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from math import isfinite
from typing import TYPE_CHECKING

from cdxml_om._generated.models import (
    Bond,
    Fragment,
    Group,
    Node,
    ObjectTag,
    Page,
    PlasmidMarker,
    Text,
    TextRun,
    TLCSpot,
)
from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.markers import Hint
from cdxml_om.core.models import CDXMLElement

from ..._registry import controls_for
from ...coordinates import ComponentCoordinate, GeometryModel, Role
from ...coordinates.bindings import (
    ANGLE,
    BOX,
    FIXED_CAPTION,
    OFFSET,
    POSITION,
    RUN_SIZE,
    Binding,
    CoordinateValue,
    Presence,
    Writer,
)
from ...coordinates.state import ControlKey, Handle
from ...primitives import Vec, clean
from ...style import scaled_length
from ...text.metrics import box_baseline_offset, measure_frame, measure_text
from ...text.placement import Placement
from ...text.styles import styles
from ...visibility import Scope
from ..changes import GeometryEdit
from ..context import Follower, GeometryContext, GeometrySource
from ..transform import Transform, point2
from .common import Attachment, Controls, Reference, rotation
from .dependencies import Branch, IndependentInput, Inheritance
from .effects import CAPTIONS, GLYPH_COLOR, LABELS, Effect, affects, combine

if TYPE_CHECKING:
    from ..selection import Selection


def _standalone(text: Text, *, nested: bool = False) -> Point2D | None:
    """A saved frame or tracked child can preserve an intermediate displacement."""
    if (
        (
            isinstance(text.parent, Page)
            or nested
            and (
                isinstance(text.parent, Group)
                or isinstance(text.parent, Node)
                and not text.parent.needs_clean
                and not text.parent.object_tags
            )
        )
        and not BOX.explicit(text)
        and not text.object_tags
        and (
            not text.annotations
            or nested
            and all(t.keyword == Hint.FOLLOW for t in text.annotations)
        )
        and not ANGLE.explicit(text)
    ):
        return POSITION.input(text)
    return None


def _size(value: CoordinateValue | None) -> bool:
    return isinstance(value, float) and value > 0 and isfinite(value * value)


class RunControls(Controls[TextRun]):
    def part_target(self, slot: Binding, value: CoordinateValue) -> ComponentCoordinate | None:
        if slot is RUN_SIZE and self.label is not None and _size(value):
            return ComponentCoordinate(self.item, slot, value)
        return None

    @property
    def label(self) -> Text | None:
        return self.item.parent if isinstance(self.item.parent, Text) else None

    def independent_input(self, slot: Binding) -> IndependentInput | None:
        if slot is RUN_SIZE and (text := self.label) and _standalone(text):
            return IndependentInput(_size)
        return None

    def series_input(self, slot: Binding) -> IndependentInput | None:
        if slot is RUN_SIZE and (text := self.label) and _standalone(text, nested=True):
            return IndependentInput(_size)
        return None

    def motion_owner(self, motions: Mapping[CDXMLElement, object]) -> CDXMLElement:
        owner = self.layout_owner
        if isinstance(owner.parent, Node) and owner.parent in motions:
            return owner.parent
        return owner

    inheritance = Inheritance()
    effects = combine(
        GLYPH_COLOR,
        affects(Effect.GLYPH_COLOR, TextRun.alpha),
        affects(Effect.METRICS, TextRun.content, TextRun.font_id, TextRun.face),
        affects(Effect.RUN_SIZE, TextRun.size),
    )


class TextControls(Controls[Text]):
    frame_role = Role.BOUNDS
    inherited_defaults = Effect.LABELS | Effect.CAPTIONS | Effect.FONT

    @classmethod
    def defaults_for(cls, kind: type[CDXMLElement], parent: CDXMLElement | None) -> Effect:
        return Effect.FONT | (Effect.LABELS if isinstance(parent, Node) else Effect.CAPTIONS)

    def independent_input(self, slot: Binding) -> IndependentInput | None:
        return IndependentInput.anchor(_standalone(self.item)) if slot is POSITION else None

    def series_input(self, slot: Binding) -> IndependentInput | None:
        if slot is POSITION:
            return IndependentInput.grid_anchor(_standalone(self.item, nested=True))
        return None

    def writer(self, slot: Binding) -> Writer:
        # A standalone baseline is authored. A label or caption can follow its host.
        if slot is POSITION and not isinstance(self.item.parent, Scope):
            return Writer.LAYOUT
        return super().writer(slot)

    def control_keys(self, handle: Handle, *, write: bool = False) -> tuple[ControlKey, ...] | None:
        if handle is Handle.ANCHOR and self.is_input(POSITION) and POSITION.input(self.item):
            return ((self.item, POSITION),)
        return None

    @property
    def label(self) -> Text:
        return self.item

    @property
    def vertex(self) -> Node | Bond | None:
        return self.item.parent if isinstance(self.item.parent, (Node, Bond)) else None

    @property
    def uses_parent_axes(self) -> bool:
        return not isinstance(self.item.parent, (ObjectTag, PlasmidMarker))

    def axes(self, slot: Binding) -> Scope | None:
        # A tag controls its caption explicitly. Its baseline must not also
        # receive an implicit transformation from the host's parent.
        if isinstance(self.item.parent, ObjectTag) and slot in (POSITION, BOX):
            return None
        return super().axes(slot)

    inheritance = Inheritance((POSITION, BOX))
    reference = True
    position_role = Role.BASELINE
    effects = combine(
        GLYPH_COLOR,
        affects(Effect.PAINT, Text.alpha, Text.z),
        CAPTIONS,
        LABELS,
        affects(
            Effect.METRICS,
            Text.rotation_angle,
            Text.justification,
            Text.label_alignment,
            Text.line_height,
            Text.line_starts,
            Text.word_wrap_width,
        ),
    )

    def box_role(self, present: Presence) -> Role:
        if isinstance(self.item.parent, Node) or present(self.item, POSITION):
            return self.frame_role
        return Role.PLACEMENT

    def basis(self, slot: Binding, view: GeometrySource) -> Reference | None:
        item, parent = self.item, self.item.parent
        if slot is BOX:
            anchor = view.coords.anchor(item)
            if anchor is None and isinstance(parent, Node):
                anchor = view.coords.anchor(parent)
            if anchor is not None:
                drivers = (item, parent) if isinstance(parent, Node) else (item,)
                return Reference(BoundingBox(anchor.x, anchor.y, anchor.x, anchor.y), drivers)
        if slot is POSITION and parent is not None:
            if attached := controls_for(parent).caption_basis(item, view):
                return attached.through(item)
        return None

    def anchor(self, view: Selection) -> Vec | None:
        if anchor := self.attached_anchor(view) or super().anchor(view):
            return anchor
        placed = view.page(self.item).inspect(self.item)
        return placed.rows[0].origin if isinstance(placed, Placement) else None

    def assign(self, edit: GeometryEdit, change: ComponentCoordinate) -> Effect:
        effect = super().assign(edit, change)
        if (
            change.slot is ANGLE
            and edit.before.box(self.item)
            and edit.before.role(self.item) is Role.BOUNDS
        ):
            # Turning an existing baseline retains authored margins, just as a gesture does.
            return Effect.NONE
        if change.slot is not POSITION or not isinstance(
            self.item.parent, (ObjectTag, PlasmidMarker)
        ):
            return effect
        old, new = edit.before.anchor(self.item), edit.controls.anchor(self.item)
        if old and new and edit.before.offset(self.item.parent):
            move = Transform(Vec.of(old), Vec.of(new))
            edit.transforms[self.item] = move
            _shift_caption(self.item, edit, move, Vec.of(old))
        return effect

    def relabel(self, position: Point2D) -> Follower:
        """Fit an automatic chemical label around its final contacting glyph."""
        text = self.item

        def place(layout: GeometryContext) -> None:
            layout.coords.set(text, POSITION, position)
            if bounds := measure_frame(text, style=layout.style(text)):
                layout.coords.resize(text, bounds)

        return place

    def reflow_text(self, before: GeometrySource, *, size_change: bool = False) -> Follower | None:
        """Respect the placement convention when content or effective size changes."""
        text = self.item
        saved = before.coords.box(text)
        if saved is None and (size_change or not isinstance(text.parent, (Page, Group))):
            return None
        prior = measure_text(text, style=before.style(text)) if size_change else None

        def measure(context: GeometryContext) -> None:
            self.remeasure(context.coords, measure_text(text, style=context.style(text)), prior)

        return measure

    def follow(self, before: GeometrySource, edit: GeometryEdit | None = None) -> Follower | None:
        text = self.item
        saved = before.coords.box(text)
        if edit is None or saved is None or before.coords.role(text) is not Role.BOUNDS:
            return None
        motion = edit.transforms.get(text)
        # A gesture may carry the final run sizes independently of its
        # transform. A simple translation then also changes the glyph frame.
        shape_change = (
            edit.before.rotation(text) != edit.controls.rotation(text)
            or (motion is not None and motion.factor != 1)
            or bool(edit.fixed and any((run, RUN_SIZE) in edit.fixed for run in text.runs))
        )
        origin = before.coords.anchor(text)
        previous = measure_text(text, style=before.style(text)) if shape_change else None

        def update(layout: GeometryContext) -> None:
            if shape_change:
                current = measure_text(text, style=layout.style(text))
                if current is not None:
                    self.remeasure(layout.coords, current, previous if origin else None)
            elif origin and (point := layout.coords.anchor(text)):
                self.move(layout.coords, Vec.of(point) - Vec.of(origin), position=False)

        return update

    def drag(self, model: GeometryModel, motion: Transform) -> None:
        """Use the exact parent displacement for a label that needs no remeasurement."""
        if origin := model.anchor(self.item):
            model.set(self.item, POSITION, motion.point(origin))
        if box := model.box(self.item):
            model.resize(self.item, motion.pair(box))

    def move(self, model: GeometryModel, delta: Vec, *, position: bool = True) -> None:
        """A baseline and its optional saved frame move together."""
        if delta.length < 1e-9:
            return

        # Adding the inverse displacement after a saved rotation may have to
        # absorb one unit of the previously rounded baseline or tag normal.
        def edge(x: float) -> float:
            return clean(round(x, 10), 1.1e-10)

        if position and (origin := model.anchor(self.item)) is not None:
            model.set(
                self.item,
                POSITION,
                Point2D(edge(origin.x + delta.x), edge(origin.y + delta.y)),
            )
        if (box := model.box(self.item)) is not None:
            model.set(
                self.item,
                BOX,
                BoundingBox(
                    edge(box.left + delta.x),
                    edge(box.top + delta.y),
                    edge(box.right + delta.x),
                    edge(box.bottom + delta.y),
                ),
            )

    def write_frame(self, model: GeometryModel, measured: BoundingBox | None) -> None:
        """A label without a baseline uses its upper left corner as the input."""
        if model.role(self.item) is not Role.PLACEMENT:
            super().write_frame(model, measured)
        elif measured and (saved := model.box(self.item)):
            model.set(
                self.item,
                BOX,
                BoundingBox(
                    saved.left,
                    saved.top,
                    max(saved.left, measured.right),
                    max(saved.top, measured.bottom),
                ),
            )

    def scale_about(self, model: GeometryModel, origin: Vec, target: Vec, factor: float) -> None:
        """Keep a chemical label upright and scale its offsets about its atom."""

        def mapped(p: Vec) -> Vec:
            q = target + (p - origin) * factor
            return Vec(round(q.x, 10), round(q.y, 10))

        if p := model.anchor(self.item):
            anchor = mapped(Vec.of(p))
            model.set(self.item, POSITION, Point2D(anchor.x, anchor.y))
        if box := model.box(self.item):
            a = mapped(Vec(box.left, box.top))
            b = mapped(Vec(box.right, box.bottom))
            model.resize(self.item, BoundingBox(a.x, a.y, b.x, b.y))

    def project(self, edit: GeometryEdit, move: Transform) -> None:
        text = self.item
        origin = edit.before.anchor(text)
        box = edit.before.box(text)
        node = text.parent if isinstance(text.parent, Node) else None
        # A baseline translation has no typography input. A box-only label
        # needs its original font size to recover the baseline before moving.
        measure = move.factor != 1 or (origin is None and box is not None and node is None)
        runs = tuple(styles(text, node, edit.before)) if measure else ()
        if origin is not None:
            edit.controls.set(text, POSITION, move.point(origin))
        elif box is not None and node is None:
            # A box-only label retains its original placement convention.
            delta = box_baseline_offset(runs)
            baseline = Vec(box.left, box.top) + delta
            corner = move.apply(baseline) - delta * move.factor
            resize = Transform(Vec(box.left, box.top), corner, factor=move.factor)
            edit.controls.set(text, BOX, resize.pair(box))
        rotation(edit, text, move.degrees)
        if move.factor != 1:
            for run, style in runs:
                edit.controls.set(run, RUN_SIZE, scaled_length(style.size, move.factor))


class TagControls(Controls[ObjectTag]):
    branch = Branch.ANNOTATION
    inheritance = Inheritance(leaf=True, caption=Text, stationary=FIXED_CAPTION)

    @property
    def uses_parent_axes(self) -> bool:
        return False

    def attachments(self) -> Iterator[Attachment]:
        yield self.item

    effects = affects(Effect.PLATE, ObjectTag.name)

    def caption_basis(self, text: Text, view: GeometrySource) -> Reference | None:
        host = self.item.parent
        if host is not None and view.coords.tracks(self.item):
            if basis := controls_for(host).caption_basis(text, view):
                return basis.through(self.item)
        return None

    def effect(self, key: str) -> Effect:
        result = super().effect(key)
        if result is Effect.PLATE and not isinstance(self.item.parent, TLCSpot):
            return Effect.VISIBILITY if isinstance(self.item.parent, Node) else Effect.NONE
        return result

    def anchor(self, view: Selection) -> Vec | None:
        if offset := view.coords.offset(self.item):
            return view.parent_origin(self.item) + Vec.of(offset)
        if self.item.texts:
            return view.anchor(self.item.texts[0])
        return None


def place_caption(
    item: Text | ObjectTag, edit: GeometryEdit, move: Transform, selection: Selection
) -> None:
    """Express the requested displacement relative to the final attachment point."""
    if (anchor := selection.anchor(item)) is not None:
        _shift_caption(item, edit, move, anchor)


def _shift_caption(
    item: Text | ObjectTag, edit: GeometryEdit, move: Transform, anchor: Vec
) -> None:
    owner = item if isinstance(item, ObjectTag) else item.parent
    if not isinstance(owner, (ObjectTag, PlasmidMarker)) or not (
        offset := edit.before.offset(owner)
    ):
        return
    displacement = move.apply(anchor) - anchor
    parent = owner.parent
    if isinstance(owner, ObjectTag) and isinstance(parent, (Group, Fragment)):
        # The body's final center depends on all the edited members and their
        # measured frames. Convert to a relative vector at that boundary.
        edit.caption_moves[owner] = displacement
    if isinstance(parent, Bond):
        old, new = edit.before.bond_center(parent), edit.controls.bond_center(parent)
        if old and new:
            displacement -= new - old
    edit.controls.set(owner, OFFSET, point2((Vec.of(offset) + displacement).cleaned()))
    if isinstance(item, Text):
        # The caption itself received this gesture. Suppress the offset follower.
        edit.transforms[owner] = move
