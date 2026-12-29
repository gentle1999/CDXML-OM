"""Atoms own their drawing and spatial positions, even when edited via a bond."""

from __future__ import annotations

from collections.abc import Collection, Iterator
from typing import TYPE_CHECKING, TypeVar

from cdxml_om._generated.enums import Radical
from cdxml_om._generated.models import (
    Annotation,
    Bond,
    CDXMLRoot,
    ColoredMolecularArea,
    Graphic,
    Node,
    Text,
)
from cdxml_om.core.errors import MutationError
from cdxml_om.core.geometry import Point2D
from cdxml_om.core.markers import Hint

from ...coordinates.bindings import (
    ANGLE,
    BOX,
    LABEL_SIZE,
    POSITION,
    RUN_SIZE,
    XYZ,
    Binding,
    CoordinateValue,
    Writer,
)
from ...coordinates.state import ControlKey, Handle
from ...coordinates.view import ComponentCoordinate
from ...primitives import Vec
from ...style import scaled_length
from ...text.styles import styles
from ...visibility import charge_graphics, sheet
from ..changes import GeometryEdit
from ..context import GeometrySource
from ..relations import structural_nodes
from ..transform import Transform, point2
from .common import Attachment, Controls, Reference
from .dependencies import Branch, IndependentInput, Inheritance
from .effects import ATOMS, BONDS, GLYPH_COLOR, LABELS, PAINT, Effect, affects, combine

if TYPE_CHECKING:
    from ..compose import Composition
    from ..selection import Selection


Molecule = TypeVar("Molecule", bound=Node | Bond | ColoredMolecularArea, covariant=True)


def carbon_labels_enabled(
    root: CDXMLRoot, *, terminal: bool | None = None, internal: bool | None = None
) -> bool:
    """Either display mode can require a scalable label on an otherwise implicit carbon."""
    if terminal is None:
        terminal = root.show_terminal_carbon_labels
    if internal is None:
        internal = root.show_non_terminal_carbon_labels
    return bool(terminal or internal)


class MolecularControls(Controls[Molecule]):
    branch = Branch.MOLECULE

    def skeleton(self) -> Iterator[Node]:
        return structural_nodes(self.item)

    def control_keys(self, handle: Handle, *, write: bool = False) -> tuple[ControlKey, ...] | None:
        if handle is Handle.ANCHOR:
            keys: list[ControlKey] = []
            for atom in self.skeleton():
                # A drawing point overrides the spatial fallback. A gesture on
                # a vertex, however, projects both authored controls.
                keys.append((atom, POSITION))
                if write or POSITION.input(atom) is None:
                    keys.append((atom, XYZ))
            return tuple(keys)
        return None


def _rigid_label(text: Text) -> bool:
    if (
        text.object_tags
        or text.annotations
        or ANGLE.explicit(text)
        or not IndependentInput.on_grid(POSITION.input(text))
    ):
        return False
    box = BOX.input(text)
    return box is None or (
        IndependentInput.on_grid(Point2D(box.left, box.top))
        and IndependentInput.on_grid(Point2D(box.right, box.bottom))
    )


class AtomControls(MolecularControls[Node]):
    inherited_defaults = Effect.LABELS

    def inherits(self, effect: Effect) -> bool:
        return not self.item.texts and super().inherits(effect)

    point_inputs = (POSITION, XYZ)

    def writer(self, slot: Binding) -> Writer:
        # Scaling an atom may materialize a label size inherited from the document.
        return Writer.GESTURE if slot is LABEL_SIZE else super().writer(slot)

    def part_target(self, slot: Binding, value: CoordinateValue) -> Vec | None:
        # Moving the anchor must also carry spatial coordinates and attached labels.
        return Vec.of(value) if slot is POSITION and isinstance(value, Point2D) else None

    def moves_atom(self, slot: Binding, pending: Collection[str] = ()) -> bool:
        # A queued removal of p can expose xyz before its next assignment.
        return slot is POSITION or (
            slot is XYZ and (POSITION.property_id in pending or not POSITION.explicit(self.item))
        )

    def geometry_affected(self, change: ComponentCoordinate) -> bool:
        if change.slot in self.point_inputs and not self.moves_atom(change.slot):
            return False
        return super().geometry_affected(change)

    @property
    def atom(self) -> Node:
        return self.item

    def independent_input(self, slot: Binding) -> IndependentInput | None:
        atom = self.item
        if (
            slot is POSITION
            and not atom.__cdxml_has_children__()
            and not XYZ.explicit(atom)
            and all(
                isinstance(ref.source, Bond)
                and ref.source.parent is atom.parent
                and ref.property_id in (Bond.begin.property_id, Bond.end.property_id)
                for ref in atom.document.references_to(atom)
            )
        ):
            return IndependentInput.anchor(POSITION.input(atom))
        return None

    def series_input(self, slot: Binding) -> IndependentInput | None:
        """Simple labels and spatial controls translate by the same displacement.

        A centered label, a tracked tag or a contact-dependent offset observes
        intermediate vectors. Such edits still visit each ordered placement.
        """
        atom = self.item
        if (
            slot is not POSITION
            or atom.needs_clean
            or atom.object_tags
            or atom.annotations
            or next(iter(charge_graphics(atom)), None) is not None
        ):
            return None
        point = POSITION.input(atom)
        if point is None or not IndependentInput.on_grid(point):
            return None
        if (xyz := XYZ.input(atom)) is not None and not IndependentInput.on_grid(
            Point2D(xyz.x, xyz.y)
        ):
            return None
        if not all(_rigid_label(text) for text in atom.texts):
            return None
        for ref in atom.document.references_to(atom):
            bond = ref.source
            if isinstance(bond, Annotation) and bond.keyword == Hint.FOLLOW:
                # Motion followers are explicit members of the request. A
                # cross-page link contributes no motion on either page.
                continue
            if (
                not isinstance(bond, Bond)
                or bond.parent is not atom.parent
                or ref.property_id not in (Bond.begin.property_id, Bond.end.property_id)
                or bond.__cdxml_has_children__()
            ):
                return None
            other = bond.end if atom is bond.begin else bond.begin
            if other.object_tags or other.needs_clean:
                return None
        return IndependentInput.grid_anchor(point)

    @property
    def stationary_cleanup(self) -> bool:
        # A stationary symbol centers by a correction rounded to 0.01 pt.
        # Its remaining error is below center_symbol's 0.011 pt threshold.
        atom = self.item
        return (
            atom.needs_clean
            and not atom.object_tags
            and not atom.annotations
            and IndependentInput.on_grid(POSITION.input(atom))
            and all(_rigid_label(text) for text in atom.texts)
        )

    def attachments(self) -> Iterator[Attachment]:
        yield from super().attachments()
        # A bond can still own a visible caption when its shaft has no geometry.
        for link in self.item.document.references_to(self.item):
            if isinstance(link.source, Bond) and link.property_id in (
                Bond.begin.property_id,
                Bond.end.property_id,
            ):
                yield from link.source.object_tags

    def places_automatic_caption(self, view: GeometrySource) -> bool:
        return self.item in view.page(self.item).graph.points

    inheritance = Inheritance(
        (POSITION, XYZ),
        required=POSITION,
        leaf=True,
        similarity=True,
        independent_points=True,
        needs_bond=True,
        caption=Text,
        # Changing this flag affects the next gesture. Treating it as an
        # atom relabel would immediately solve the preceding gesture.
        needs_cleanup=Node.needs_clean.property_id,
        scale_sensitive=(
            Node.element.property_id,
            Node.charge.property_id,
            Node.radical.property_id,
            Node.generic_nickname.property_id,
            Node.element_list.property_id,
            Node.isotope.property_id,
            Node.show_terminal_carbon_labels.property_id,
            Node.show_non_terminal_carbon_labels.property_id,
            LABEL_SIZE.property_id,
        ),
    )
    reference = True
    effects = combine(
        ATOMS,
        affects(Effect.VISIBILITY, Node.residue_id, Node.show_residue_id),
        GLYPH_COLOR,
        LABELS,
        affects(
            Effect.MOLECULE, Node.margin_width, Node.external_connection_type, Node.label_display
        ),
        affects(
            Effect.ATOM_LABEL,
            Node.element,
            Node.num_hydrogens,
            Node.charge,
            Node.radical,
            Node.isotope,
            Node.node_type,
            Node.element_list,
            Node.generic_nickname,
        ),
    )

    def place(self, composition: Composition, point: Vec) -> None:
        # An explicit 2D gesture materializes the drawing point for CDXML readers.
        view = composition.selection
        view.require_control(self.item)
        if (origin := self.anchor(view)) is not None and origin != point:
            move = Transform(origin, point)
            if composition.companions and view.items == (self.item,):
                composition.transform(move)
            else:
                # A bond endpoint delegates to its atom. Moving the selection
                # here would also translate the stationary opposite endpoint.
                composition.visit(self.item, move)
        if not view.coords.present(self.item, POSITION):
            composition.edit.controls.set(self.item, POSITION, point2(point))

    def companions(self, edit: GeometryEdit) -> Iterator[tuple[Graphic, Transform]]:
        atom = self.item
        move = edit.transforms.get(atom)
        if move is None:
            start, end = edit.before.anchor(atom), edit.controls.anchor(atom)
            if start is None or end is None or start == end:
                return
            move = Transform(Vec.of(start), Vec.of(end))
        for graphic in charge_graphics(atom):
            yield graphic, move

    def project(self, edit: GeometryEdit, move: Transform) -> None:
        atom = self.item
        if move.factor != 1:
            assert edit.page is not None
            for label in atom.texts:
                for run, style in styles(label, atom, edit.before):
                    edit.controls.set(run, RUN_SIZE, scaled_length(style.size, move.factor))
            size = edit.before.get(atom, LABEL_SIZE)
            if not atom.texts and (
                atom.element != 6
                or atom.charge
                or atom.radical is Radical.DOUBLET
                or size
                or atom.generic_nickname
                or atom.element_list
                or atom.isotope
                or carbon_labels_enabled(
                    atom.document.root,
                    terminal=atom.show_terminal_carbon_labels
                    if atom.is_explicit(Node.show_terminal_carbon_labels)
                    else None,
                    internal=atom.show_non_terminal_carbon_labels
                    if atom.is_explicit(Node.show_non_terminal_carbon_labels)
                    else None,
                )
                or not edit.page(atom).graph.degree(atom)
            ):
                size = size or edit.before.get(atom.document.root, LABEL_SIZE) or 10.0
                edit.controls.set(atom, LABEL_SIZE, scaled_length(size, move.factor))
        self.project_points(edit, move)

    def project_points(self, edit: GeometryEdit, move: Transform) -> None:
        """Project the skeleton without measuring captions, attachments or degree."""
        atom = self.item
        self.project_slots(edit, move)
        # A spatial-only atom gains a drawing position on its first 2D gesture.
        # An existing p and xyz can deliberately use different origins.
        if not edit.before.present(atom, POSITION) and (point := edit.controls.get(atom, XYZ)):
            edit.controls.set(atom, POSITION, point2(Vec.of(point)))


class AreaControls(MolecularControls[ColoredMolecularArea]):
    inheritance = Inheritance(leaf=True, similarity=True, independent_points=True)
    effects = combine(PAINT, affects(Effect.FRAME, ColoredMolecularArea.basis_objects))


class BondControls(MolecularControls[Bond]):
    pen_inputs = frozenset(BONDS)

    def series_pen(self, property_id: str) -> bool:
        return property_id in self.pen_inputs and not self.item.__cdxml_has_children__()

    def control_keys(self, handle: Handle, *, write: bool = False) -> tuple[ControlKey, ...] | None:
        if handle in (Handle.HEAD, Handle.TAIL):
            return self._atom(handle is Handle.HEAD).control_keys(Handle.ANCHOR, write=write)
        return super().control_keys(handle, write=write)

    @property
    def vertex(self) -> Bond:
        return self.item

    def places_automatic_caption(self, view: GeometrySource) -> bool:
        return self.item in view.page(self.item).graph.edges

    inheritance = Inheritance(leaf=True, similarity=True, independent_points=True)
    reference = True
    effects = combine(
        BONDS,
        PAINT,
        affects(Effect.ENDPOINTS, Bond.begin, Bond.end),
        affects(Effect.ATTACHMENT, Bond.begin_attach, Bond.end_attach),
        affects(Effect.TOPOLOGY, Bond.order, Bond.display, Bond.display2),
        affects(Effect.LAYER, Bond.z),
        affects(
            Effect.FRAME,
            Bond.crossing_bonds,
            Bond.crossing_bonds_text,
            Bond.connectivity,
            Bond.double_position,
        ),
    )

    def anchor(self, view: Selection) -> Vec | None:
        return view.coords.bond_center(self.item)

    def caption_basis(self, text: Text, view: GeometrySource) -> Reference | None:
        if point := view.coords.bond_center(self.item):
            return Reference(point2(point), (self.item, self.item.begin, self.item.end))
        return None

    def _atom(self, head: bool) -> AtomControls:
        return AtomControls(self.item.end if head else self.item.begin)

    def endpoint_owner(self, head: bool) -> Node:
        return self._atom(head).item

    def endpoint(self, view: Selection, head: bool) -> Vec | None:
        return self._atom(head).anchor(view)

    def check_endpoint(self, view: Selection, head: bool) -> None:
        atom = self._atom(head)
        if sheet(self.item) is not sheet(atom.item):
            raise MutationError("bond endpoint belongs to a different page")
        view.require_control(atom.item)

    def set_endpoint(self, composition: Composition, head: bool, point: Vec) -> None:
        self.check_endpoint(composition.selection, head)
        self._atom(head).place(composition, point)
