"""Expand a gesture across containment, shared molecular vertices and local sheets."""

from __future__ import annotations

from cdxml_om._generated.models import (
    Bond,
    ColoredMolecularArea,
    Graphic,
    Node,
    ObjectTag,
    Page,
    PlasmidMap,
    PlasmidMarker,
    PlasmidRegion,
    Table,
    Text,
    TLCLane,
    TLCSpot,
)
from cdxml_om.core.errors import CodecError, MutationError, ReferenceResolutionError
from cdxml_om.core.geometry import Point2D
from cdxml_om.core.models import CDXMLElement, UnknownElement

from ..coordinates import INPUTS, Coordinates, Role
from ..graphics.arrows import shaft_driver
from ..primitives import Vec
from ..visibility import Scope, charge_graphics, containers, sheet
from .changes import GeometryEdit, PositionGoal
from .controls import CurveControls, TableControls, controls_for, place_caption
from .relations import carries_vertices, structural_nodes
from .selection import Selection
from .transform import Transform


class Composition:
    """Visit each controller at most once. References are not containment edges."""

    def __init__(
        self,
        selection: Selection,
        companions: tuple[CDXMLElement, ...] = (),
        *,
        include_external_vertices: bool = True,
    ):
        self.selection = selection
        self.companions = companions
        self.include_external_vertices = include_external_vertices
        self.edit = GeometryEdit(selection.coords, page=selection.page, selected=selection.items)
        self._bonds: list[Bond] = []
        self._local: dict[CDXMLElement, Transform] = {}

    def visit(self, item: CDXMLElement, move: Transform) -> None:
        if item in self.edit.transforms or isinstance(item, UnknownElement):
            return
        if isinstance(item, Graphic) and (driver := shaft_driver(item, self.edit.before)):
            # A fallback follows its replacement, even under another group.
            # Only an explicit selection of the fallback alone can detach it.
            targets = self.selection.items
            if (
                item not in targets
                or driver in targets
                or any(p in targets for p in containers(driver))
            ):
                return
        # Logical ancestry can differ from the physical containment edge.
        move = self._local.get(item, move)
        self.edit.transforms[item] = move
        if isinstance(item, (Bond, Node)):
            # The graph owns atom labels and tracking tags. A fragment below
            # an abbreviation is a private drawing, not another page member.
            if isinstance(item, Node):
                controls_for(item).project(self.edit, move)
                if move.degrees or move.factor != 1:
                    # Two separately selected endpoints carry the bond's relative
                    # labels in the same way as an explicitly selected bond.
                    for edge in self.selection.page(item).graph.incident.get(item, ()):
                        if self.edit.transforms.get(edge.opposite(item)) == move:
                            self.visit(edge.bond, move)
            else:
                self._bonds.append(item)
            for tag in item.object_tags:
                if not self.selection.coords.tracks(tag):
                    self.edit.pin(tag)
                elif self.selection.coords.offset(tag):
                    controls_for(tag).project(self.edit, move)
            return
        if isinstance(item, Table):
            for cell, motion in TableControls(item).cells(self.edit, move):
                self.visit(cell, motion)
            # Captions on the table itself live in the outer sheet.
        elif not isinstance(item, Scope):
            controls_for(item).project(self.edit, move)
        for child in item.children:
            if isinstance(item, Text) and not isinstance(child, ObjectTag):
                # The text adapter already handles its runs.
                continue
            if isinstance(child, Page):
                # Child pages use their own coordinate origin. Only a table
                # can project a placement into its parent sheet.
                continue
            if self.include_external_vertices and carries_vertices(child, item):
                # The container need not own the vertices of a region or a group
                # bond. Expand their controllers just as for a direct selection.
                # visit() then de-duplicates local and shared endpoints by identity.
                self._apply(child, move)
                continue
            if (
                isinstance(item, PlasmidMarker)
                and isinstance(child, Text)
                and not self.selection.coords.tracks(item)
            ):
                self.edit.pin(child)
                continue
            if isinstance(child, ObjectTag):
                if not self.selection.coords.tracks(child):
                    self.edit.pin(child)
                    continue
                if isinstance(item, TLCSpot) and self.selection.coords.automatic(child):
                    continue
            self.visit(child, move)

    @staticmethod
    def check_target(selection: Selection, item: CDXMLElement, *, preflight: bool = False) -> None:
        """Test placement authority before expanding a transform or changing a vertex."""
        selection.require_control(item)
        if isinstance(item, (PlasmidRegion, PlasmidMarker, TLCSpot, TLCLane)):
            raise MutationError("move the parent diagram or edit the defining data")
        if isinstance(item, (Scope, Table, ObjectTag, PlasmidMap)):
            return

        def positioned(view: Coordinates) -> bool:
            if isinstance(item, (Bond, ColoredMolecularArea)):
                return all(
                    sheet(item) is sheet(node) and view.anchor(node) is not None
                    for node in structural_nodes(item)
                )
            return any(
                c.value is not None and c.role not in (Role.BOUNDS, Role.SHEET, Role.SETTINGS)
                for c in view.of(item)
            )

        # A preceding MoveTo can initialize an absent control. Resolve such a
        # dependency only if there is no placement in the logical inputs.
        if preflight and item.document.layout_pending and positioned(INPUTS):
            return
        if not positioned(selection.coords):
            if isinstance(item, (Bond, ColoredMolecularArea)):
                raise MutationError("molecular vertices must be positioned on the same page")
            raise MutationError(f"{type(item).__name__} has no independent placement")

    def _apply(self, item: CDXMLElement, move: Transform) -> None:
        self.check_target(self.selection, item)
        if isinstance(item, (Bond, ColoredMolecularArea)):
            for node in structural_nodes(item):
                self.visit(node, move)
            if isinstance(item, Bond):
                self.visit(item, move)
            return
        if isinstance(item, ObjectTag) and self.selection.coords.offset(item):
            # The parent may also be selected. The final controls determine its offset.
            return
        self.visit(item, move)

    def transform(self, move: Transform, *, inherited: bool = False) -> GeometryEdit:
        if inherited:
            # A closed branch owns the whole similarity. Keep the pivot in
            # its sheet and leave member controls in their authored axes.
            scope = self.selection.single
            assert isinstance(scope, Scope)
            self.edit.transforms[scope] = self.selection.local_motion(scope, move)
            return self.edit
        return self._move((*self.selection.items, *self.companions), move)

    def compose(self, motions: dict[CDXMLElement, Transform]) -> GeometryEdit:
        """Place a forest of nested gestures in one traversal of its native roots."""
        self._local = motions
        for item, move in tuple(motions.items()):
            if isinstance(item, Node):
                for charge in charge_graphics(item):
                    self._local.setdefault(charge, move)
        # A child diverging from a rigid gesture can alter each enclosing frame.
        roots = set(self.selection.items)
        self.edit.refit = frozenset(
            frame for item in motions if item not in roots for frame in containers(item)
        )
        return self._move(self.selection.items, Transform())

    def follow_placement(self, owner: CDXMLElement) -> GeometryEdit:
        """Carry only the change of anchor when one control reshapes a driver."""
        if self.companions:
            adapter = controls_for(owner)
            start = adapter.body_anchor(self.edit.before)
            end = adapter.body_anchor(self.edit.controls)
            if start is not None and end is not None and start != end:
                return self._move(self.companions, Transform(start, end))
        return self.edit

    def _move(self, items: tuple[CDXMLElement, ...], move: Transform) -> GeometryEdit:
        if move.identity and not self._local:
            return self.edit
        captions: list[tuple[Text | ObjectTag, Transform]] = []
        # A follower shares the motion without contributing to the pivot or goal.
        for item in items:
            motion = self.selection.local_motion(item, move)
            self._apply(item, motion)
            if isinstance(item, (Text, ObjectTag)):
                captions.append((item, self.edit.transforms.get(item, motion)))
        # A fragment can own a shaft without owning both vertices. Only
        # after visiting the entire selection do we know which ends moved.
        motions = self.edit.transforms
        for bond in self._bonds:
            try:
                carried = all(motions.get(atom) == motions[bond] for atom in structural_nodes(bond))
            except (CodecError, ReferenceResolutionError):
                # A contained edit owns no missing endpoint. Preserve the
                # damaged link and its diagnostic, without moving its frame.
                if self.include_external_vertices:
                    raise
                carried = False
            if not carried:
                self.edit.pin(bond)
        for caption, motion in captions:
            place_caption(caption, self.edit, motion, self.selection)
        return self.edit

    def place(self, point: Vec) -> GeometryEdit:
        if len(self.selection.items) == 1 and not isinstance(self.selection.single, Scope):
            controls_for(self.selection.single).place(self, point)
            return self.edit
        origin = self.selection.pivot()
        if origin is None:
            raise MutationError("selection has no position to move")
        if origin == point:
            return self.edit
        delta = self.selection.displacement(point - origin)
        move = Transform(origin, origin + delta)
        self.edit.goal = PositionGoal(
            self.selection.items, point, move, self.companions, self.include_external_vertices
        )
        return self.transform(move)

    def set_points(self, points: tuple[Point2D, ...]) -> GeometryEdit:
        CurveControls(self.selection.curve).set_points(self.edit, points)
        return self.follow_placement(self.selection.curve)

    def set_endpoint(self, head: bool, point: Vec) -> GeometryEdit:
        item = self.selection.single
        self.selection.require_control(item)
        adapter = controls_for(item)
        adapter.set_endpoint(self, head, point)
        return self.follow_placement(adapter.endpoint_owner(head))
