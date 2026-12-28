"""Solve dependent placements once against the completed set of control edits."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from cdxml_om._generated.models import (
    CDXMLRoot,
    Group,
    Page,
    Text,
)
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates import ComponentCoordinate
from cdxml_om.geometry.coordinates.bindings import BOX
from cdxml_om.geometry.effects import Effect
from cdxml_om.geometry.operations import GeometryEdit, Transform
from cdxml_om.geometry.operations.context import GeometrySource
from cdxml_om.geometry.operations.controls import controls_for
from cdxml_om.geometry.operations.equilibrium import follow_captions
from cdxml_om.geometry.page.drawing import Drawing
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.visibility import Scope, containers

from ..followers import affected, follow_attachments, follow_plate, molecular_motion
from ..plan import Adjustment, Layout, ProjectedControls, Projector
from .frames import frames
from .reflow import Reflow


def _hidden(text: Text, delta: Vec) -> Adjustment:
    return lambda layout: layout.translate(text, delta)


def _dependent_owners(edit: GeometryEdit) -> list[CDXMLElement]:
    return list(
        dict.fromkeys(controls_for(obj).motion_owner(edit.transforms) for obj in edit.owners())
    )


def inherited_motion(
    motions: dict[Scope, Transform],
    before: Drawing,
    controls: Projector,
    *,
    verify: bool = False,
    placements: tuple[ComponentCoordinate, ...] = (),
) -> Reflow | None:
    """Resolve the union of ancestor frames for a forest of closed branches."""
    members = dict.fromkeys(entry.owner for entry in placements)
    refit = {parent for owner in members for parent in containers(owner)}
    targets = frames(
        [*motions, *members], before, local=True, inherited=frozenset(motions).difference(refit)
    )
    if placements:
        targets = [frame for frame in targets if frame.owner not in members]
    if not targets and not verify and not placements:
        return None
    for i, frame in enumerate(targets):
        if isinstance(frame.owner, CDXMLRoot):
            pages = frame.owner.pages
            if len(pages) == 1 and pages[0] in motions:
                targets[i] = replace(frame, motion=motions[pages[0]])
        elif placements and frame.owner in refit:
            # An edited leaf can resize its moving ancestors. Unrelated
            # descendants keep their local controls and inherit on demand.
            for scope in containers(frame.owner):
                if scope in motions:
                    targets[i] = replace(frame, motion=motions[scope], refit=True)
                    break
    # Verifying a stored group anchor needs only the projected frame. Do not
    # resolve previously deferred drawings just to prepare an unused graph.
    first = next(iter(motions))
    saved = not targets and not isinstance(first, Page) and before.coords.box(first) is not None
    update = None if saved else before.update_for(first)
    if update is not None:
        update = replace(update, displaced=tuple(motions), also_changed=tuple(members))
    source = ProjectedControls(controls, placements) if placements else controls
    return Reflow(targets, strict=True, controls=source, update=update)


def on_geometry(
    edit: GeometryEdit,
    before: GeometrySource,
    *,
    explicit: ComponentCoordinate | None = None,
    independent: Callable[[CDXMLElement], bool] | None = None,
    native_metadata: bool = False,
) -> Reflow:
    """Capture the old graph and the old ink, then compare with the final geometry."""
    owners = _dependent_owners(edit)
    # Projection, typed assignments and gestures all pass this boundary. A
    # selection may already carry both the host and the alternative drawing.
    moved_parts = False
    for owner in dict.fromkeys((*owners, *edit.transforms)):
        for part, motion in controls_for(owner).companions(edit):
            if part in edit.transforms:
                continue
            edit.transforms[part] = motion
            controls_for(part).project(edit, motion)
            moved_parts = True
    if moved_parts:
        owners = _dependent_owners(edit)
    if (
        independent is not None
        and owners
        and isinstance(before, Drawing)
        and not edit.caption_moves
        and not edit.followers
        and all(
            value.slot in controls_for(value.owner).point_inputs and value.value is not None
            for value in edit.controls.changes()
        )
        and all(not before.has_plan(item) and independent(item) for item in owners)
    ):
        # The controls are already finite. With no stored labels, frames or
        # cross-links the graph only affects the future drawing, never this edit.
        return Reflow([], strict=explicit is None, controls=edit.controls, deferred_points=True)
    # An attachment may use the second glyph's exact centre. Establish its
    # width before the first graph consumer resolves any incident edges.
    adjustments: list[Adjustment] = [
        target.finalize for target in edit.followers if target.relabel is not None
    ]
    atoms = [
        atom
        for item in owners
        if (atom := controls_for(item).atom) is not None
        and (edit.controls.anchor(atom) != before.coords.anchor(atom) or atom in edit.transforms)
    ]
    # A node at the rotation center does not move, but its incident bonds do.
    present = set(atoms)
    atoms.extend(
        atom
        for item in edit.transforms
        if (atom := controls_for(item).atom) is not None and atom not in present
    )
    refit: set[Scope] = set(edit.refit)
    fixed = dict.fromkeys(owner for owner, _ in edit.fixed)
    if atoms:
        related, adjust_atoms = molecular_motion(list(atoms), before, edit)
        adjustments.append(adjust_atoms)
        for node in atoms:
            graph = before.page(node).graph
            if node in graph.points:
                # A bond stored outside the moving group may change the join
                # on an internal shaft. Its frame must fit the final ink, even
                # when all of the group's own controls underwent one drag.
                move = edit.transforms.get(node)
                if (
                    move is not None
                    and not move.degrees
                    and move.factor == 1
                    and node.parent in edit.transforms
                    and any(
                        other in fixed or edit.transforms.get(other) != move
                        for other in graph.neighbors(node)
                    )
                ):
                    refit.update(containers(node))
                continue
            # Invisible atoms have no edges but can still carry saved labels.
            start, end = before.coords.anchor(node), edit.controls.anchor(node)
            if start and end:
                delta = Vec.of(end) - Vec.of(start)
                for label in node.texts:
                    if (label, BOX) not in edit.fixed:
                        adjustments.append(_hidden(label, delta))
    else:
        related = []
    for owner in owners:
        if (explicit is not None and explicit.slot is BOX) or (owner, BOX) in edit.fixed:
            # A caller-supplied frame is authoritative. Its ancestors still follow.
            continue
        adapter = controls_for(owner)
        if follow := adapter.follow(before, edit):
            adjustments.append(follow)
        if adapter.plate is owner or (explicit is not None and adapter.plate is not None):
            if plate := follow_plate(owner, before):
                adjustments.append(plate)
    if attachments := follow_attachments(owners, before, edit):
        adjustments.append(attachments)
    if native_metadata:
        # The ordinary label pass settles manual labels and scaled runs first.
        # A canvas submission already supplies these same constraints itself.
        for component, motion in edit.transforms.items():
            if (
                isinstance(component, Group)
                and (motion.degrees or motion.factor != 1)
                and (captions := follow_captions(component, before, motion.factor))
            ):
                adjustments.append(captions)

    adjustments.extend(target.finalize for target in edit.followers if target.relabel is None)

    def adjust(layout: Layout) -> None:
        for apply in adjustments:
            apply(layout)

    moved = set(atoms)
    extra = [obj for obj in owners if obj not in moved]
    targets = frames([*related, *affected(extra, before)], before, local=True, edit=edit)
    if fixed:
        targets = [frame for frame in targets if (frame.owner, BOX) not in edit.fixed]
        for owner in fixed:
            refit.update(containers(owner))
    if explicit is not None and explicit.slot is BOX:
        targets = [frame for frame in targets if frame.owner is not explicit.owner]
    for i, frame in enumerate(targets):
        move = edit.transforms.get(frame.owner)
        if isinstance(frame.owner, CDXMLRoot):
            pages = frame.owner.pages
            if len(pages) == 1:
                move = edit.transforms.get(pages[0])
        if move is not None:
            targets[i] = replace(
                frame,
                motion=move,
                stationary=frame.owner in edit.stationary,
                refit=frame.owner in refit,
            )
    update = before.update_for(owners[0]) if owners and isinstance(before, Drawing) else None
    if update and (edit.strokes or edit.followers):
        # Typed coordinates are discovered by PageUpdate.changes(). Other
        # changed inputs still invalidate marks even at a stationary pivot.
        changed = dict.fromkeys(stroke.owner for stroke in edit.strokes)
        for target in edit.followers:
            if target.relabel is not None:
                changed[target.relabel.owner] = None
        changed.pop(update.target, None)
        if changed:
            update = replace(update, also_changed=tuple(changed))
        if any(
            controls_for(field.owner).effect(field.property_id) is Effect.ATTACHMENT
            for field in edit.strokes
        ):
            # A second glyph changes the shaft endpoint even when its atom
            # sits exactly on the gesture pivot and is absent from moved points.
            update = replace(update, effect=Effect.ATTACHMENT)
    return Reflow(targets, adjust, strict=explicit is None, controls=edit.controls, update=update)
