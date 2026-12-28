"""Capture layout dependencies before a typed edit and solve them after it."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import replace

from cdxml_om._generated.models import (
    Bond,
    Fragment,
    Graphic,
    Group,
    Node,
    ObjectTag,
    Page,
    Table,
    Text,
    TextRun,
)
from cdxml_om.core.geometry import Point2D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates import Binding, ComponentCoordinate, Role
from cdxml_om.geometry.coordinates.bindings import CoordinateValue
from cdxml_om.geometry.coordinates.state import Parameter
from cdxml_om.geometry.operations import Composition, GeometryEdit, Selection
from cdxml_om.geometry.operations.context import GeometrySource
from cdxml_om.geometry.operations.controls import METADATA_ONLY, Effect, TextControls, controls_for
from cdxml_om.geometry.operations.relations import Reconnection, representations
from cdxml_om.geometry.page.drawing import Drawing
from cdxml_om.geometry.page.measure import extent
from cdxml_om.geometry.page.selection import Independent
from cdxml_om.geometry.visibility import Drawable, Representable, Scope, attached_texts

from ..followers import DIAGRAM_PARTS, follow_element, follow_plate, molecular_motion
from ..plan import INCOMPLETE, Layout
from .defaults import defaults, inherited_text
from .frames import frames
from .motions import on_geometry
from .reflow import Reflow, capture


def _resizing_text(before: GeometrySource, text: Text, *, size_change: bool = False) -> Reflow:
    return capture(before, [text], TextControls(text).reflow_text(before, size_change=size_change))


def on_field(
    item: CDXMLElement,
    property_id: str,
    *,
    changing_label: Text | None = None,
    target: CDXMLElement | None = None,
) -> Reflow | None:
    """Return a one-edit solver. Unrelated writes require no geometry reads."""
    try:
        if (effect := controls_for(item).effect(property_id)) in (
            Effect.NONE,
            Effect.PAINT,
            Effect.GLYPH_COLOR,
        ):
            return None
        before = item.document.__cdxml_drawing__(item)
        return _on_effect(before, item, effect, changing_label, target)
    except INCOMPLETE:
        return None


def on_relabel(node: Node, text: Text, position: Point2D | None) -> Reflow | None:
    """Publish a substituted atom with its final contacting glyph and bounds."""
    if position is None:
        # Keep a hand-placed label's offset, applying the usual contact correction.
        try:
            before = node.document.__cdxml_drawing__(node)
            return _on_effect(before, node, Effect.ATOM_LABEL, changing_label=text)
        except INCOMPLETE:
            return None

    before = node.document.__cdxml_drawing__(node)
    solve = capture(before, [node], TextControls(text).relabel(position))
    return replace(solve, update=before.update_for(node, effect=Effect.ATOM_LABEL), strict=True)


def on_parameters(before: Drawing, commands: tuple[Parameter, ...]) -> Reflow | None:
    """Share one candidate across the pen inputs of a single branch.

    Relative captions require intermediate pivots. A damaged sheet, an empty
    frame or an unavailable local projection keeps the ordered field path.
    """
    owners = list(dict.fromkeys(command.owner for command in commands))
    try:
        solve = capture(before, owners)
        if any(
            frame.captions is not None or frame.before is None or frame.before.ink is None
            for frame in solve.ancestors
        ):
            return None
        effects = {controls_for(c.owner).effect(c.property_id) for c in commands}
        if len(effects) != 1:
            return None
        if (update := before.update_for(owners[0], effect=effects.pop())) is None:
            return None
        return replace(solve, update=replace(update, also_changed=tuple(owners[1:])))
    except INCOMPLETE:
        return None


def _on_effect(
    before: Drawing,
    item: CDXMLElement,
    effect: Effect,
    changing_label: Text | None = None,
    target: CDXMLElement | None = None,
) -> Reflow | None:
    if not effect:
        return None
    adapter = controls_for(item)
    if root := adapter.defaults:
        return defaults(before, root, effect)
    if effect is Effect.FONT:
        return inherited_text(before, iter(item.document.texts))
    if effect is Effect.VISIBILITY:
        owners = list(representations(item))
        request = capture(before, owners)
        if (
            len(owners) == 1
            and isinstance(item, Independent)
            and isinstance(item.parent, Scope)
            and not (isinstance(item, Graphic) and item.representations)
            and not (isinstance(item, Drawable) and next(attached_texts(item), None))
        ):
            return replace(request, update=before.update_for(item, effect=effect))
        return request
    if effect is Effect.ENDPOINTS:
        participants: list[CDXMLElement] = [item]
        if isinstance(target, Node):
            participants.append(target)
        owners, motion = molecular_motion(participants, before)
        connection = Reconnection(item, item.begin, item.end) if isinstance(item, Bond) else None
        return Reflow(frames(owners, before, local=True), motion, reconnected=connection)
    if effect is Effect.TOPOLOGY and isinstance(item, Bond):
        graph = before.page(item).graph
        component = graph.component(item)
        solve = capture(before, [item, *graph.ring_inputs(component)])
        if update := before.update_for(item, effect=effect):
            return replace(solve, update=replace(update, chemistry=component))
        return solve
    solve = _local_effect(before, item, effect, changing_label)
    return replace(solve, update=before.update_for(item, effect=effect))


def _local_effect(
    before: GeometrySource,
    item: CDXMLElement,
    effect: Effect,
    changing_label: Text | None,
) -> Reflow:
    """A property and its corresponding control share the same page dependencies."""
    adapter = controls_for(item)
    if label := adapter.label:
        return _resizing_text(before, label, size_change=effect is Effect.RUN_SIZE)
    if vertex := adapter.atom:
        if effect is Effect.LABELS:
            return inherited_text(before, iter(vertex.texts)) or capture(before, [item])
        adjust = follow_element(vertex, changing_label) if changing_label is not None else None
        return capture(before, [item], adjust)
    if effect is Effect.DRAWING:
        return capture(before, [item], controls_for(item).follow(before))
    if effect is Effect.PLATE or adapter.plate is not None:
        return capture(before, [item], follow_plate(item, before))
    return capture(before, [item])


def on_control(
    item: CDXMLElement,
    slot: Binding,
    value: CoordinateValue | None,
    *,
    companions: tuple[CDXMLElement, ...] = (),
    independent: Callable[[CDXMLElement], bool] | None = None,
) -> Reflow | None:
    """Use the same candidate model for a direct field assignment and a gesture."""
    if slot.default_role is Role.SETTINGS:
        return Reflow([], geometry_affected=False)
    try:
        before = item.document.__cdxml_drawing__(item)
        change = ComponentCoordinate(item, slot, value, before.coords)
        group = Composition(Selection((item,), before), companions) if companions else None
        edit = group.edit if group else GeometryEdit(before.coords)
        adapter = controls_for(item)
        effect = adapter.assign(edit, change)
        if not edit.controls.pending(item, slot) or not adapter.geometry_affected(change):
            # Preserve the explicit OM input (e.g. depth) without disturbing
            # an unchanged 2D projection or measuring its neighbors.
            return Reflow([], geometry_affected=False)
        if effect or adapter.defaults:
            # A single control can change inherited styles across the document.
            solve = _on_effect(before, item, effect)
            return replace(solve, controls=edit.controls) if solve else None
        if group is not None:
            group.follow_placement(item)
        return on_geometry(edit, before, explicit=change, independent=independent)
    except INCOMPLETE:
        # A field assignment is also how callers repair invalid legacy controls.
        return None


def on_membership(
    parent: CDXMLElement,
    kind: type[CDXMLElement] | None = None,
    *,
    related: Iterable[CDXMLElement] = (),
    appended: tuple[CDXMLElement, ...] = (),
) -> Reflow | None:
    """Refresh existing frames. A complete collection of pre-placed subtrees needs no kind."""
    if kind in METADATA_ONLY or (kind in (Fragment, Group) and isinstance(parent, Node)):
        # A nickname's definition has its own coordinates, never page ink.
        return Reflow([], geometry_affected=False)
    try:
        before = parent.document.__cdxml_drawing__(parent)
        if kind is TextRun and isinstance(parent, Text):
            if before.coords.box(parent) is not None:
                # The first run of a newly constructed text belongs to its
                # explicitly supplied frame. Later edits can resize it.
                solve = _resizing_text(before, parent) if parent.runs else Reflow([])
            elif before.coords.box(parent.document.root) is not None:
                solve = _resizing_text(before, parent)
            else:
                solve = capture(before, [parent])
            return replace(solve, update=before.update_for(parent))
        if kind is Text and isinstance(parent, Node):
            # A node owns its labels. They never enter the sheet's draw order.
            return replace(capture(before, [parent]), update=before.update_for(parent))
        if kind is Bond:
            return capture(before, [parent, *related])
        if (
            kind is None
            or issubclass(kind, (Representable, Group, Fragment, ObjectTag, *DIAGRAM_PARTS))
            or (kind is Page and isinstance(parent, Table))
        ):
            request = capture(before, [parent], follow_plate(parent, before))
            if (
                appended
                and isinstance(parent, Scope)
                and all(isinstance(member, Independent) for member in appended)
            ):
                if update := before.update_for(parent):
                    return replace(request, update=replace(update, appended=appended))
            return request
    except INCOMPLETE:
        return None
    return None


def on_grouping(parent: Page | Group, created: Group | None) -> Reflow:
    """A new group has a measured frame. Removing a group retires only its frame."""
    before = parent.document.__cdxml_drawing__(parent)

    def adjust(layout: Layout) -> None:
        if created is not None:
            layout.measured[created] = extent(created, layout)
            layout.resize(created, layout.measured[created])

    return Reflow(frames([parent], before, local=True), adjust, strict=True, created=created)
