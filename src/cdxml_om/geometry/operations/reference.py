"""Resolve the same positioning reference for dependency planning and evaluation."""

from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
from typing import TYPE_CHECKING

from cdxml_om._generated.models import Page
from cdxml_om.core.models import CDXMLElement

from .._registry import controls_for
from ..primitives import Vec
from ..visibility import Scope
from .relations import ancestors
from .spaces import CoordinateSpace, common_sheet
from .transform import ZERO, point2

if TYPE_CHECKING:
    from .selection import Selection


@dataclass(frozen=True, slots=True)
class ParentReference:
    """The nearest shared anchor chain. Finding it never measures the drawing."""

    sheet: Scope
    candidates: tuple[CDXMLElement, ...]
    local: bool

    @classmethod
    def of(cls, items: tuple[CDXMLElement, ...]) -> ParentReference:
        root = common_sheet(items)
        first, *peers = items
        local = all(controls_for(member).uses_parent_axes for member in items)
        candidates: list[CDXMLElement] = []
        if first is not root:
            other_paths = [set(ancestors(peer)) for peer in peers]
            for parent in ancestors(first):
                if parent is root and isinstance(root, Page):
                    break
                if all(parent in path for path in other_paths) and controls_for(parent).reference:
                    candidates.append(parent)
                if parent is root:
                    break
        return cls(root, tuple(candidates), local and first is not root)

    @property
    def axes(self) -> Scope | None:
        """A live body reference uses sheet directions even inside a rotated group."""
        if self.local and self.candidates and isinstance(self.candidates[0], Scope):
            return self.candidates[0]
        return None

    def anchor(self, view: Selection, *, local: bool = False) -> tuple[CDXMLElement, Vec]:
        for parent in self.candidates:
            if not controls_for(parent).anchors_children(view):
                continue
            if local and view.poses is not None and isinstance(parent, Scope):
                if (fixed := view.poses.origin(parent)) is not None:
                    return parent, fixed
            if (origin := view.anchor(parent)) is not None:
                return parent, origin
        return self.sheet, ZERO

    def space(
        self,
        view: Selection,
        *,
        page: CoordinateSpace | None = None,
        establish: ExitStack | None = None,
    ) -> CoordinateSpace:
        if (scope := self.axes) is not None and (declared := view.explicit_space(scope, page=page)):
            return declared
        parent, origin = self.anchor(view, local=self.local)
        base = page or view.space
        if self.local and view.poses is not None and isinstance(parent, Scope):
            if establish is not None:
                view.poses.establish(parent, origin, establish)
            return view.poses.space(parent, base, origin)
        return base.at(point2(origin))
