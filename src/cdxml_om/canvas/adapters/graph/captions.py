"""Resolve explicit chemistry captions from their reference frame and live topology."""

from __future__ import annotations

from collections.abc import Mapping

from cdxml_om._generated.models import Node, Text
from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.geometry.coordinates import GeometryModel
from cdxml_om.geometry.coordinates.bindings import BOX, POSITION
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.structure.label_motion import (
    center_symbol,
    element_offset,
    rotated_offset,
    terminal_offset,
)
from cdxml_om.geometry.style import DrawingStyle
from cdxml_om.geometry.text.metrics import measure_frame, measure_text

from ...changes import Control
from ...chemistry import AtomSpec, AtomText, LabelSource
from ...coordinates import Space, Transform
from ...drawing import Page, Surface
from ...structure import Atom, Molecule
from ..context import Delta, Projection, xy
from .atoms import AtomTarget
from .links import retire_attachment
from .values import Scale, explicit


def align_formula(item: Atom, ctx: Projection, delta: Delta) -> None:
    """Write the native alignment and stack offsets with the new local frame."""
    spec = item.spec
    assert spec is not None
    (label,) = spec.letters
    (text,) = ctx.native(item, Node).texts
    if explicit(text, Text.label_alignment) != label.alignment:
        text.label_alignment = label.alignment
    if explicit(text, Text.label_justification) != label.label_justification:
        text.label_justification = label.label_justification
    if explicit(text, Text.justification) != label.justification:
        text.justification = label.justification
    if explicit(text, Text.line_starts) != label.line_starts:
        text.line_starts = label.line_starts


def _frame(atom: Space, *, initial: bool) -> Transform:
    pose = atom.reference_world if initial else atom.world
    if parent := atom.definition:
        base = parent.reference_world if initial else parent.world
        return pose.relative_to(base)
    return pose


def _contact(atom: Atom, *, initial: bool) -> Vec | None:
    edges = atom.molecule.visible_incident(atom, initial=initial)
    if len(edges) != 1:
        return None
    edge = edges[0]
    other = edge.end if edge.start is atom else edge.start
    start = _frame(atom, initial=initial)
    end = _frame(other, initial=initial)
    return Vec(*xy(end.origin)) - Vec(*xy(start.origin))


def _replacement(
    model: GeometryModel,
    text: Text,
    node: Node,
    spec: AtomSpec,
    caption: AtomText,
    position: Point2D,
) -> None:
    """Recompute the contacting glyph at its final baseline, even after a preview."""
    previous = spec.symbol
    simple = not spec.charge and len(caption.glyphs) == 1 and caption.glyphs[0].text == previous
    if not simple:
        dx = element_offset(node, text, previous, model)
        model.set(text, POSITION, Point2D(position.x + dx, position.y))
    if simple or caption.frame_cm is not None:
        measure = measure_frame if simple else measure_text
        style = DrawingStyle(node.document.root, coords=model)
        if box := measure(text, style=style):
            model.set(text, BOX, box)


def _active(item: Molecule) -> bool:
    return item.units.__cdxml_changes__.deformed(item) or _frame(item, initial=True) != _frame(
        item, initial=False
    )


def _place(ctx: Projection, atom: Atom, model: GeometryModel) -> None:
    spec = atom.spec
    if not spec or not spec.letters:
        return
    node = ctx.native(atom, Node)
    if len(node.texts) != len(spec.letters):
        return
    old, new = _frame(atom, initial=True), _frame(atom, initial=False)
    origin = ctx.point(atom, atom.world.origin)
    before, after = _contact(atom, initial=True), _contact(atom, initial=False)
    scale = Scale(ctx, ctx.zoom(atom))
    cleanup = any(_active(item) for item in atom.cleanup_sources)
    for text, caption in zip(node.texts, spec.letters, strict=True):
        if caption.offset_cm is None:
            continue
        position = Point2D(*scale.point(caption.offset_cm, origin))
        model.set(text, POSITION, position)
        box = None
        if caption.frame_cm:
            start, end = caption.frame_cm
            at = position.x, position.y
            box = BoundingBox(*scale.point(start, at), *scale.point(end, at))
        model.set(text, BOX, box)
        if atom.substituted:
            _replacement(model, text, node, spec, caption, position)
            continue
        if spec.label_source is LabelSource.POSITIONED:
            continue
        if old.angle != new.angle:
            dx = rotated_offset(text, node, before, after, model)
        elif old.zoom == new.zoom and (cleanup or old.origin != new.origin):
            dx = center_symbol(text, node, Vec(*origin), model)
            if old.origin != new.origin:
                dx += terminal_offset(text, node, before, after, model)
        else:
            dx = 0
        if shift := round(dx, 2):
            model.set(text, POSITION, Point2D(position.x + shift, position.y))
            if box:
                shifted = BoundingBox(box.left + shift, box.top, box.right + shift, box.bottom)
                model.set(text, BOX, shifted)


def _publish(ctx: Projection, targets: set[Atom]) -> None:
    """Validate the whole reaction target before solving any delegated baseline."""
    batch = GeometryModel()
    for atom in targets:
        if atom not in ctx.objects or not atom.spec or not atom.spec.letters:
            continue
        if ctx.doc.__cdxml_logical_label__(ctx.native(atom, Node)):
            _place(ctx, atom, batch)
        else:
            model = GeometryModel()
            _place(ctx, atom, model)
            if next(iter(model), None) is not None:
                ctx.doc.__cdxml_project_geometry__(model, writes=(POSITION, BOX))
    if next(iter(batch), None) is not None:
        ctx.doc.__cdxml_project_labels__(batch)


def update_labels(ctx: Projection, pending: Mapping[Space, Delta]) -> None:
    """Solve each affected caption once, even for overlapping reaction steps.

    Moving any monitored vertex can switch cleanup for its entire reaction.
    While that switch is stable, only the moving caption and terminal contacts
    whose directions can change need their baselines computed again.
    """
    targets: set[Atom] = set()
    mobile: set[Molecule] = set()
    switches: set[Molecule] = set()

    def contact(atom: Atom) -> None:
        if atom.cleanup_sources and _frame(atom, initial=True) != _frame(atom, initial=False):
            targets.add(atom)

    for item, delta in pending.items():
        if isinstance(item, Atom) and (
            Control.ELEMENT in delta.change or Control.LABEL_LAYOUT in delta.change
        ):
            targets.add(item)
        if isinstance(item, Molecule) and Control.LINKS in delta.change:
            for edge in item.added_bonds(delta.change.start(Control.LINKS, 0)):
                contact(edge.start)
                contact(edge.end)
        if not (delta.displacement or delta.angle or delta.scale != 1):
            continue
        if isinstance(item, Atom):
            switches.add(item.molecule)
            if item.cleanup_sources:
                targets.add(item)
            for edge in item.molecule.visible_incident(item):
                other = edge.end if edge.start is item else edge.start
                if other.cleanup_sources and len(other.molecule.visible_incident(other)) == 1:
                    contact(other)
        elif isinstance(item, Molecule):
            mobile.add(item)
        elif isinstance(item, Surface) and delta.displacement:
            for follower in item.units.__cdxml_changes__.dependents(item):
                if isinstance(follower, Molecule):
                    mobile.add(follower)

    for source in mobile:
        targets.update(atom for atom in source.relations.cleanup if atom.molecule is source)
        if isinstance(page := source.sheet, Surface):
            for boundary in page.boundary_bonds(source):
                contact(boundary.end if boundary.start.molecule is source else boundary.start)
    if states := {
        source: _active(source) for source in switches | mobile if source.relations.cleanup
    }:
        targets.update(ctx.cleanup_transitions(states))
    _publish(ctx, targets)


def synchronize_labels(ctx: Projection, page: Page) -> None:
    """A fresh projection may include an edited imported graph with explicit captions.

    Formula recognition needs the complete chemical context, including charge
    markers and links to other fragments. Use the same mutation as a live edit.
    """
    targets: set[Atom] = set()
    for item in ctx.added_on(page):
        if not isinstance(item, Atom):
            continue
        if item.spec is None or item.spec.automatic:
            continue
        cleanup = item.molecule.relations.cleanup
        if cleanup and _frame(item, initial=True) != _frame(item, initial=False):
            targets.update(cleanup)
        if item.substituted:
            node = ctx.native(item, Node)
            previous = AtomTarget.read_symbol(node)
            AtomTarget.of(item).revise(ctx, node, previous)
            retire_attachment(node, previous, item)
            targets.add(item)
    _publish(ctx, targets)
