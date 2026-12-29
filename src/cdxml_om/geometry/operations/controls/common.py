"""Component adapters map a typed OM object to its effective controls and back."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, ClassVar, TypeVar

from cdxml_om._generated.models import (
    Annotation,
    CDXMLRoot,
    ChemicalProperty,
    EmbeddedObject,
    Font,
    Fragment,
    GEPPlate,
    Graphic,
    Group,
    ObjectTag,
    Page,
    PlasmidMarker,
    Table,
    Text,
    TLCPlate,
)
from cdxml_om.core.errors import MutationError
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.core.models import CDXMLElement

from ...coordinates import ComponentCoordinate, Coordinates, GeometryModel, Role
from ...coordinates.bindings import (
    ANGLE,
    BOX,
    CELL,
    OFFSET,
    POSITION,
    Binding,
    CoordinateValue,
    Presence,
    Writer,
    rotation_input,
)
from ...page.measure import Container, measure_body
from ...primitives import Vec, displaced_edges
from ...visibility import Drawable, Scope, enclosing
from ..changes import GeometryEdit
from ..context import Follower, GeometrySource
from ..transform import Transform, midpoint, point2
from .dependencies import Dependencies, Inheritance
from .effects import ATOMS, BONDS, CAPTIONS, LABELS, STROKES, Effect, affects, combine

if TYPE_CHECKING:
    from ..compose import Composition
    from ..selection import Selection

Attachment = ObjectTag | PlasmidMarker | Text

Owner = TypeVar("Owner", bound=CDXMLElement, covariant=True)


@dataclass(frozen=True, slots=True)
class Reference:
    """A measured value and the same inputs that must invalidate it."""

    value: Point2D | BoundingBox
    drivers: tuple[CDXMLElement, ...]

    def through(self, item: CDXMLElement) -> Reference:
        return Reference(self.value, (item, *self.drivers))


def rotation(edit: GeometryEdit, item: EmbeddedObject | Text, degrees: float) -> None:
    if degrees:
        edit.controls.set(item, ANGLE, rotation_input(edit.before.rotation(item) + degrees))


@dataclass(frozen=True, slots=True)
class Controls(Dependencies[Owner]):
    """An adapter is stateless apart from the owner. Every read takes a view."""

    position_role: ClassVar[Role] = Role.ANCHOR

    def precise_axis(self, slot: Binding) -> bool:
        """Does the difference between independent points encode a short length?"""
        return False

    def map_control(
        self, slot: Binding, value: CoordinateValue, move: Transform
    ) -> CoordinateValue:
        """Project a single handle during either explicit or inherited gestures."""
        if isinstance(value, Point2D):
            return move.point(value)
        if isinstance(value, Point3D):
            return move.spatial(value, precise=self.precise_axis(slot))
        if isinstance(value, BoundingBox):
            return move.pair(value)
        raise MutationError("point sequences require a curve control")

    def box_role(self, present: Presence) -> Role:
        """Interpret a box against the other controls present in this exact view."""
        return self.frame_role

    def basis(self, slot: Binding, view: GeometrySource) -> Reference | None:
        """Resolve an inferred field without consulting its own saved output."""
        if (
            slot is BOX
            and isinstance(self.item, Container)
            and (box := view.measure_extent(self.item))
        ):
            return Reference(box, (self.item,))
        return None

    def attachments(self) -> Iterator[Attachment]:
        if isinstance(self.item, Drawable) and not isinstance(self.item, GEPPlate):
            yield from self.item.object_tags

    def places_automatic_caption(self, view: GeometrySource) -> bool:
        """Whether this component supplies a more specific rule than anchor translation."""
        return False

    def caption_basis(self, text: Text, view: GeometrySource) -> Reference | None:
        if isinstance(self.item, POSITION.owners) and (anchor := view.coords.anchor(self.item)):
            return Reference(anchor, (self.item,))
        return None

    def anchors_children(self, view: Selection) -> bool:
        return self.reference

    def anchor(self, view: Selection) -> Vec | None:
        if isinstance(self.item, POSITION.owners) and (p := view.coords.anchor(self.item)):
            return Vec.of(p)
        return None

    def body_anchor(self, coords: Coordinates) -> Vec | None:
        """The component's own anchor for changes to a subset of its controls."""
        item = self.item
        if isinstance(item, POSITION.owners) and (point := coords.anchor(item)):
            return Vec.of(point)
        if (
            isinstance(item, BOX.owners)
            and coords.role(item) is Role.PLACEMENT
            and (box := coords.box(item))
        ):
            return midpoint(box)
        return None

    def endpoint_owner(self, head: bool) -> CDXMLElement:
        return self.item

    def attached_anchor(self, view: Selection) -> Vec | None:
        if not isinstance(self.item.parent, Scope) and (detail := view.detail(self.item)):
            if detail.anchor:
                return Vec.of(detail.anchor)
            if detail.head and detail.tail:
                return (Vec.of(detail.head) + Vec.of(detail.tail)) * 0.5
        return None

    def endpoint(self, view: Selection, head: bool) -> Vec | None:
        return None

    def check_endpoint(self, view: Selection, head: bool) -> None:
        raise MutationError("component has no editable endpoints")

    def set_endpoint(self, composition: Composition, head: bool, point: Vec) -> None:
        raise MutationError("component has no editable endpoints")

    def place(self, composition: Composition, point: Vec) -> None:
        view = composition.selection
        if (origin := view.anchor(self.item)) is not None:
            composition.transform(Transform(origin, point))
            return
        view.require_control(self.item)
        if not isinstance(self.item, POSITION.owners):
            raise MutationError("component has no position to move")
        composition.edit.controls.set(self.item, POSITION, point2(point))

    def remeasure(
        self,
        model: GeometryModel,
        measured: BoundingBox | None,
        prior: BoundingBox | None = None,
    ) -> None:
        """Keep the original residual between a saved and an estimated frame.

        An imported label may reserve extra space for an annotation, and a
        drawing may use stroke centerlines for a saved edge. Applying the
        measured displacement avoids discarding either convention.
        """
        saved = model.box(self.item)
        if saved and prior and measured:
            measured = displaced_edges(saved, prior, measured)
        self.write_frame(model, measured)

    def write_frame(self, model: GeometryModel, measured: BoundingBox | None) -> None:
        model.resize(self.item, measured)

    def follow(self, before: GeometrySource, edit: GeometryEdit | None = None) -> Follower | None:
        """Capture a saved placement that must follow a change to the input controls."""
        return None

    def companions(self, edit: GeometryEdit) -> Iterator[tuple[Graphic, Transform]]:
        """Additional independent drawings whose own controls follow this edit."""
        return iter(())

    def assign(self, edit: GeometryEdit, change: ComponentCoordinate) -> Effect:
        """Project an explicit typed assignment and any linked controls."""
        edit.controls.propose(change)
        return self.effect(change.slot.property_id)

    @staticmethod
    def check_rotation(degrees: float) -> None:
        """Reject an unrepresentable turn before appending a logical operation."""

    def project(self, edit: GeometryEdit, move: Transform) -> None:
        self.project_slots(edit, move)

    def project_points(self, edit: GeometryEdit, move: Transform) -> None:
        """An adapter may omit derived work when only intrinsic points are observed."""
        self.project(edit, move)

    def project_slots(
        self, edit: GeometryEdit, move: Transform, *, omit: tuple[Binding, ...] = ()
    ) -> None:
        item = self.item
        for source in edit.before.of(item):
            value, role = source.value, source.role
            if value is None or role in (Role.BOUNDS, Role.SHEET, Role.SETTINGS, Role.CELL):
                continue
            if source.slot in omit:
                continue
            if role is Role.OFFSET:
                if isinstance(item, (ObjectTag, PlasmidMarker, ChemicalProperty)):
                    if offset := edit.before.offset(item):
                        vector = move.vector(Vec.of(offset)).cleaned()
                        edit.controls.set(item, OFFSET, point2(vector))
                continue
            if role is Role.PLACEMENT and move.degrees:
                raise MutationError(f"{type(item).__name__} has no orientation control")
            mapped = self.map_control(source.slot, value, move)
            edit.controls.propose(replace(source, value=mapped))


class PageControls(Controls[Page]):
    inheritance = Inheritance(similarity=True)
    frame_role = Role.SHEET

    @property
    def fixed_attributes(self) -> bool:
        return not isinstance(self.item.parent, Table)

    def writer(self, slot: Binding) -> Writer:
        # A table can move its cells. Sheet dimensions and outer paper bounds
        # never follow the ink, even when the contents have a pending motion.
        if slot in (CELL, BOX) and not self.fixed_attributes:
            return Writer.GESTURE
        return Writer.ASSIGNMENT

    def axes(self, slot: Binding) -> Scope | None:
        # A cell placement belongs to the outer table, its contents to the cell.
        if slot in (CELL, BOX) and isinstance(self.item.parent, Table):
            return enclosing(self.item.parent)
        return None

    def attachments(self) -> Iterator[Attachment]:
        if isinstance(parent := self.item.parent, Table):
            yield from parent.object_tags


class DocumentControls(Controls[CDXMLRoot]):
    authored_bounds = True

    @property
    def defaults(self) -> CDXMLRoot:
        return self.item

    def frame_axes(self) -> Scope | None:
        pages = self.item.pages
        return pages[0] if len(pages) == 1 else None

    frame_role = Role.BOUNDS
    effects = combine(
        ATOMS,
        BONDS,
        STROKES,
        CAPTIONS,
        LABELS,
        affects(Effect.PLATE, TLCPlate.line_width),
        affects(Effect.MOLECULE, CDXMLRoot.bond_length),
    )


class AnnotationControls(Controls[Annotation]):
    """A nonprinting metadata record never affects measured ink or a parent's transform."""

    metadata_only = True
    inheritance = Inheritance(leaf=True, similarity=True, independent_points=True)
    effects = affects(Effect.METADATA, Annotation.keyword, Annotation.content)
    decode_context = (Annotation.keyword.property_id, Annotation.content.property_id)


class FontControls(Controls[Font]):
    effects = affects(Effect.FONT, Font.name)


class ContainerControls(Controls[Group | Fragment]):
    inherited_defaults = Effect.MOLECULE
    effects = affects(Effect.VISIBILITY, Fragment.number_residue_blocks, Fragment.sequence_type)
    authored_bounds = True
    inheritance = Inheritance((BOX,), similarity=True, independent_points=True, fixed_frame=BOX)
    frame_role = Role.BOUNDS
    reference = True

    @classmethod
    def defaults_for(cls, kind: type[CDXMLElement], parent: CDXMLElement | None) -> Effect:
        if kind is Fragment and not isinstance(parent, (Page, Group)):
            return Effect.NONE
        return cls.inherited_defaults

    def inherits(self, effect: Effect) -> bool:
        if isinstance(self.item, Group) and not self.item.bonds:
            return False
        return super().inherits(effect)

    def caption_basis(self, text: Text, view: GeometrySource) -> Reference | None:
        tag = text.parent
        if isinstance(tag, ObjectTag) and view.coords.offset(tag):
            if body := measure_body(view.page(self.item), self.item):
                return Reference(point2(midpoint(body)), (self.item,))
        return None

    def anchor(self, view: Selection) -> Vec | None:
        # Offset labels follow the host body, even if they overhang its frame.
        if any(view.coords.offset(tag) for tag in self.item.object_tags):
            if body := measure_body(view.page(self.item), self.item):
                return midpoint(body)
        # Include authored margins, just as the enclosing scope does.
        if saved := view.coords.get(self.item, BOX):
            return midpoint(saved)
        return None
