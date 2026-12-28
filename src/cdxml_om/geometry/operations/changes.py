"""One gesture on a stable coordinate view, before projection onto the OM."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from cdxml_om._generated.models import Fragment, Group, ObjectTag
from cdxml_om.core.models import CDXMLElement

from ..coordinates import ComponentCoordinate, Coordinates, GeometryModel
from ..coordinates.bindings import BOX
from ..coordinates.state import ControlKey, Parameter
from ..primitives import Vec
from ..visibility import Scope, containers
from .transform import Transform

if TYPE_CHECKING:
    from .context import FollowerTarget
    from .selection import PageLookup


@dataclass(frozen=True, slots=True)
class PositionGoal:
    """Verify a placement in the same shared sheet as the original selection."""

    items: tuple[CDXMLElement, ...]
    target: Vec
    move: Transform
    companions: tuple[CDXMLElement, ...] = ()
    include_external_vertices: bool = True


@dataclass(slots=True)
class GeometryEdit:
    """Collect every changed control in the same typed model."""

    before: Coordinates
    selected: tuple[CDXMLElement, ...] = field(default=(), kw_only=True)
    page: PageLookup | None = field(default=None, kw_only=True)
    controls: GeometryModel = field(init=False)
    transforms: dict[CDXMLElement, Transform] = field(default_factory=dict[CDXMLElement, Transform])
    strokes: tuple[Parameter, ...] = ()
    fixed: frozenset[ControlKey] = frozenset()
    placements: tuple[ComponentCoordinate, ...] = ()
    refit: frozenset[Scope] = frozenset()
    followers: tuple[FollowerTarget, ...] = ()

    # An explicitly selected annotation has its own displacement, even if its
    # host moves as an indirect consequence of changing a different control.
    caption_moves: dict[ObjectTag, Vec] = field(default_factory=dict[ObjectTag, Vec])
    goal: PositionGoal | None = None
    stationary: set[Scope] = field(default_factory=set[Scope])

    def __post_init__(self) -> None:
        self.controls = GeometryModel(source=self.before)

    def pin(self, item: CDXMLElement) -> None:
        """The frame of this branch must account for some stationary ink."""
        self.stationary.update(containers(item))

    def owners(self) -> list[CDXMLElement]:
        # An empty or hidden group can have just a frame, without any controls.
        affected = dict.fromkeys(c.owner for c in self.controls.difference(self.before))
        for stroke in self.strokes:
            affected[stroke.owner] = None
        for target in self.followers:
            if target.relabel is not None:
                affected[target.relabel.owner] = None
        for tag in self.caption_moves:
            affected[tag] = None
        for item in self.transforms:
            if isinstance(item, (Group, Fragment)) and self.before.present(item, BOX):
                affected[item] = None
        return list(affected)
