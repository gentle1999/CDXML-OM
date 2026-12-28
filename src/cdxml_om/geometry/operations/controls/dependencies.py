"""Dependencies declared by component adapters, shared by scheduling and measurement."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterator, Mapping
from dataclasses import dataclass
from enum import Enum, Flag, StrEnum, auto
from math import copysign, isfinite
from typing import ClassVar, Generic, TypeVar

from cdxml_om._generated.models import Bond, CDXMLRoot, Node, ObjectTag, Text, TLCPlate
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.core.models import CDXMLElement

from ...coordinates.bindings import BOX, OFFSET, Binding, CoordinateValue, Role, Writer
from ...coordinates.state import Assignment, Control, ControlKey, Handle
from ...coordinates.view import ComponentCoordinate
from ...primitives import Vec
from ...visibility import Representable, Scope, enclosing
from .effects import VISIBILITY, Effect


class MotionKind(Flag):
    NONE = 0
    DRAG = auto()
    TURN = auto()
    SCALE = auto()
    UNIFORM = auto()  # A stored frame or position request needs all its ink to move.
    POINT = auto()  # A single point can be edited without measuring any ink.
    ALL = DRAG | TURN | SCALE | UNIFORM | POINT


class Branch(Enum):
    """How to find the scheduling boundary while walking up to the sheet."""

    MEMBER = auto()
    MOLECULE = auto()
    ANNOTATION = auto()
    TABLE = auto()


@dataclass(frozen=True, slots=True)
class PairedHandles:
    """Legacy shapes whose box stores two points until explicit endpoints exist."""

    model: type[CDXMLElement]
    selector: str
    choices: tuple[StrEnum, ...]
    endpoints: tuple[Binding, Binding]


@dataclass(frozen=True, slots=True)
class IndependentInput:
    """A replaceable field. A single point can also certify consecutive drags."""

    accepts: Callable[[CoordinateValue | None], bool]
    point: Point2D | None = None

    @staticmethod
    def _bounded(value: CoordinateValue | None) -> bool:
        return isinstance(value, Point2D) and isfinite(value.x * value.x + value.y * value.y)

    @staticmethod
    def on_grid(value: CoordinateValue | None) -> bool:
        # Translations round once at 1e-10. Eight decimal places leave enough
        # precision for two differences and one sum inside this range.
        return isinstance(value, Point2D) and all(
            abs(v) <= 8192 and v == round(v, 8) and (v != 0 or copysign(1.0, v) > 0)
            for v in (value.x, value.y)
        )

    @classmethod
    def grid_anchor(cls, point: Point2D | None) -> IndependentInput | None:
        return cls(cls.on_grid, point) if cls.on_grid(point) else None

    @classmethod
    def anchor(cls, point: Point2D | None) -> IndependentInput | None:
        return cls(cls._bounded, point) if cls._bounded(point) else None


@dataclass(frozen=True, slots=True)
class Inheritance:
    """Controls that can follow a parent transform without running layout.

    An undeclared component, a missing required control or a child with its own
    placement policy requires an ordinary component solve.
    """

    slots: tuple[Binding, ...] = ()
    required: Binding | None = None
    leaf: bool = False
    # Stored frames and explicit dimensions may narrow the range of motions.
    similarity: bool = False
    independent_points: bool = False
    fixed_frame: Binding | None = None
    paired_handles: PairedHandles | None = None
    scale_sensitive: tuple[str, ...] = ()
    needs_bond: bool = False
    caption: type[CDXMLElement] | None = None
    needs_cleanup: str | None = None
    stationary: tuple[tuple[Binding, CoordinateValue], ...] = ()

    def blocked(self, *, framed: bool, sensitive: bool) -> MotionKind:
        """Narrow the permitted transforms for the actual controls on this component."""
        blocked = MotionKind.NONE
        if framed or not self.independent_points:
            blocked |= MotionKind.POINT
        if framed or not self.similarity:
            blocked |= MotionKind.TURN | MotionKind.SCALE
        elif sensitive:
            blocked |= MotionKind.SCALE
        return blocked


Owner = TypeVar("Owner", bound=CDXMLElement, covariant=True)


@dataclass(frozen=True, slots=True)
class Dependencies(Generic[Owner]):
    """A component's sources, measurement owners and coordinate references.

    An intrinsic slot can only be written by assignment or by a gesture on
    its controls. Other slots can also be placements, e.g. a caption baseline.
    Inheritance eligibility is independent of the scheduling boundary.
    """

    item: Owner
    branch: ClassVar[Branch] = Branch.MEMBER
    # Role with a complete set of controls. A partial shape can fall back to
    # an authored box, but entering or leaving that mode needs ordered layout.
    frame_role: ClassVar[Role] = Role.PLACEMENT
    # Independently addressable points. A gesture may still join their histories.
    point_inputs: ClassVar[tuple[Binding, ...]] = ()
    effects: ClassVar[Mapping[str, Effect]] = {}
    # The first input determines how to decode the second. A change to either
    # is installed atomically before dependent measurements are requested.
    decode_context: ClassVar[tuple[str, str] | tuple[()]] = ()
    inherited_defaults: ClassVar[Effect] = Effect.NONE
    pen_inputs: ClassVar[frozenset[str]] = frozenset()
    metadata_only: ClassVar[bool] = False
    reference: ClassVar[bool] = False
    authored_bounds: ClassVar[bool] = False
    inheritance: ClassVar[Inheritance | None] = None

    @classmethod
    def parameters(cls, kind: type[CDXMLElement]) -> frozenset[str]:
        """Include the typed switches used for inherited motion and direct layout."""
        keys = set(cls.effects) | cls.pen_inputs
        keys.update(cls.decode_context)
        if issubclass(kind, (Representable, ObjectTag)):
            keys.update(VISIBILITY)
        if spec := cls.inheritance:
            keys.update(spec.scale_sensitive)
            if spec.needs_cleanup:
                keys.add(spec.needs_cleanup)
            if (pair := spec.paired_handles) and pair.model is kind:
                keys.add(pair.selector)
        return frozenset(keys)

    @classmethod
    def defaults_for(cls, kind: type[CDXMLElement], parent: CDXMLElement | None) -> Effect:
        """The inheritance role is known even before a member joins its parent."""
        return cls.inherited_defaults

    def inherits(self, effect: Effect) -> bool:
        """Refine the role where a member's children supply their own controls."""
        return bool(effect & self.defaults_for(type(self.item), self.item.parent))

    def measures_defaults(self) -> bool:
        """Does an inherited style participate in a current frame or pivot?"""
        return True

    def effect(self, key: str) -> Effect:
        if key in VISIBILITY and isinstance(self.item, (Representable, ObjectTag)):
            return Effect.VISIBILITY
        return self.effects.get(key, Effect.NONE)

    def part_target(
        self, slot: Binding, value: CoordinateValue
    ) -> Vec | ComponentCoordinate | None:
        """Choose anchor motion or a shared field effect for a composite assignment."""
        return None

    def axes(self, slot: Binding) -> Scope | None:
        """Return the frame in which this component owns a logical control."""
        if slot.default_role in (Role.MODE, Role.SETTINGS):
            return None
        return self.item if isinstance(self.item, Scope) else enclosing(self.item)

    def frame_axes(self) -> Scope | None:
        return self.axes(BOX)

    @property
    def uses_parent_axes(self) -> bool:
        return True

    @property
    def defaults(self) -> CDXMLRoot | None:
        return None

    @property
    def label(self) -> Text | None:
        return None

    @property
    def atom(self) -> Node | None:
        return None

    def moves_atom(self, slot: Binding, pending: Collection[str] = ()) -> bool:
        """Can an assignment to this field change a molecular drawing point?"""
        return False

    @property
    def vertex(self) -> Node | Bond | None:
        return self.atom

    def skeleton(self) -> Iterator[Node] | None:
        """The same vertices define a selection's pivot and its anchor dependencies."""
        return None

    @property
    def fixed_attributes(self) -> bool:
        """Can a complete attribute snapshot bypass every pending gesture?"""
        return False

    def writer(self, slot: Binding) -> Writer:
        """The field convention, with component-specific exceptions in the adapter."""
        if slot is BOX and self.frame_role is Role.PLACEMENT:
            return Writer.GESTURE
        # Moving an attached baseline can also move its host's offset. An
        # empty tag has no such writer until its membership changes.
        if slot is OFFSET and not self.item.__cdxml_has_children__():
            return Writer.GESTURE
        return slot.writer

    def is_input(self, slot: Binding) -> bool:
        """Can the stored value be read independently of downstream placements?"""
        return self.writer(slot) is not Writer.LAYOUT

    def geometry_affected(self, change: ComponentCoordinate) -> bool:
        """A 3D point's depth is retained in the OM, independent of 2D ink."""
        if isinstance(point := change.value, Point3D):
            prior = change.slot.input(self.item)
            if isinstance(prior, Point3D):
                return (point.x, point.y) != (prior.x, prior.y)
        return True

    def assignment_keys(self, change: Assignment) -> tuple[ControlKey, ...] | None:
        """Which intrinsic inputs can be read through a pending assignment?

        Removing an input or changing the selector of a paired handle can
        change *which* controls the next read or write needs. Solve that
        component in order before relying on the previous binding convention.
        """
        if isinstance(change, Control):
            return ((self.item, change.slot),) if change.value is not None else None
        if self.inheritance and (pair := self.inheritance.paired_handles):
            if change.property_id == pair.selector and isinstance(self.item, pair.model):
                return None
        return ()

    def control_keys(self, handle: Handle, *, write: bool = False) -> tuple[ControlKey, ...] | None:
        """Return intrinsic dependencies, or request full measurement of this branch."""
        return None

    @property
    def paired_handles(self) -> bool:
        """Whether a stored rectangle can follow the motion as two directed points."""
        return False

    @property
    def independent_handles(self) -> bool:
        """Whether separate point writes have no component-local followers."""
        return False

    def replacement_check(
        self, slot: Binding, *, margins: BoundingBox | None = None
    ) -> Callable[[Vec], bool] | None:
        """Certify a run of absolute point replacements against its initial inputs."""
        return None

    def independent_input(self, slot: Binding) -> IndependentInput | None:
        """Certify values of an absolute input with no intermediate local placements."""
        return None

    @property
    def stationary_cleanup(self) -> bool:
        """Can repeated cleanups of this unmoved follower settle in one visit?"""
        return False

    def series_pen(self, property_id: str) -> bool:
        """Whether repeated pen values can discard their intermediate ink."""
        return False

    def series_input(self, slot: Binding) -> IndependentInput | None:
        """Certify a field once all ordered writers of the component are known.

        The scheduler also excludes other effects, transformed ancestors,
        external references, pending pivots and history-sensitive frames.
        """
        return self.independent_input(slot)

    def graph_inputs(self) -> Iterator[Node | Bond]:
        """Include endpoints even when the old shaft has no visible ink."""
        if vertex := self.vertex:
            yield vertex
            if isinstance(vertex, Bond):
                yield vertex.begin
                yield vertex.end

    @property
    def plate(self) -> TLCPlate | None:
        return None

    @property
    def layout_owner(self) -> CDXMLElement:
        return self.label or self.item

    def motion_owner(self, motions: Mapping[CDXMLElement, object]) -> CDXMLElement:
        """A transformed atom already carries its label's run changes."""
        return self.item
