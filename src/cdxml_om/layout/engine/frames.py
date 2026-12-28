"""Propagate changed extents through saved fragments, groups and document frames."""

from __future__ import annotations

from collections.abc import MutableMapping
from contextlib import ExitStack
from dataclasses import dataclass

from cdxml_om._generated.models import (
    CDXMLRoot,
    Fragment,
    Group,
    Page,
)
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.components import Component
from cdxml_om.geometry.coordinates.bindings import BOX, Role
from cdxml_om.geometry.operations import GeometryEdit
from cdxml_om.geometry.operations.context import GeometrySource
from cdxml_om.geometry.operations.controls import controls_for
from cdxml_om.geometry.operations.poses import Pose, Poses
from cdxml_om.geometry.operations.transform import Transform
from cdxml_om.geometry.page.drawing import outer_sheet
from cdxml_om.geometry.page.measure import (
    Container,
    PageExtents,
    extent,
    measure_scope,
    paper_frame,
)
from cdxml_om.geometry.primitives import displaced_edges
from cdxml_om.geometry.visibility import Scope

from ..followers import RelativeCaptions, relative_captions
from ..plan import Layout
from ..scene import FrameOrigin, ManualFrame


class FramePass:
    """Stage references only for the accepted measurement, never for a rejected trial."""

    def __init__(
        self,
        origins: MutableMapping[Container, ManualFrame],
        poses: Poses,
        changes: dict[Scope, Pose] | None,
    ) -> None:
        self.origins = origins
        self.poses = poses
        self.changes = changes
        self._pending: dict[Container, ManualFrame] = {}

    def origin(self, owner: Container, before: FrameOrigin) -> FrameOrigin:
        if manual := self.origins.get(owner):
            return manual.measure(owner, self.poses)
        if not before.follows_ink:
            self._pending[owner] = ManualFrame.capture(owner, before, self.poses)
        return before

    def move(
        self,
        owner: Container,
        before: FrameOrigin,
        after: BoundingBox | None,
        motion: Transform,
        *,
        stationary: bool,
        refit: bool,
    ) -> BoundingBox:
        """Preserve the local rectangle across turns, even during temporary overflow."""
        manual = self.origins.get(owner)
        if before.ink and after:
            # A jointly projected member may resize or move independently of
            # its parent. Carrying the old rectangle would discard that change.
            drag = not refit and not motion.degrees and motion.factor == 1
            authored = controls_for(owner).authored_bounds
            if drag and authored and isinstance(owner, Scope) and not stationary:
                # Bond ink is measured to hundredths of a point. If the whole
                # frame moved, do not infer a displacement from two rounded edges.
                if manual is None and not before.follows_ink:
                    manual = self._pending[owner] = ManualFrame.capture(owner, before, self.poses)
                if manual and manual.measure(owner, self.poses).saved == before.saved:
                    return manual.measure(owner, self.poses, self.changes).saved
                carried = motion.pair(before.saved)
                if manual is None:
                    return FrameOrigin(carried, motion.pair(before.ink)).dragged(after)
                return carried
            if drag or not authored or (manual is None and before.follows_ink):
                return displaced_edges(before.saved, before.ink, after)
        if manual is None:
            manual = self._pending[owner] = ManualFrame.capture(owner, before, self.poses)
        current = manual.measure(owner, self.poses, self.changes)
        return current.fit(after) or current.saved

    def publish(self, undo: ExitStack) -> None:
        for owner, frame in self._pending.items():
            if previous := self.origins.get(owner):
                undo.callback(self.origins.__setitem__, owner, previous)
            else:
                undo.callback(self.origins.pop, owner, None)
            self.origins[owner] = frame


@dataclass(frozen=True, slots=True)
class Frame:
    owner: Container
    before: FrameOrigin | None
    motion: Transform | None = None
    stationary: bool = False
    refit: bool = False
    captions: RelativeCaptions | None = None
    unchanged: PageExtents | None = None

    def update(self, layout: Layout, lookup: FramePass | None) -> None:
        if self.captions is not None:
            self.captions(layout, self.motion)
        if self.before is None or layout.coords.role(self.owner) is not Role.BOUNDS:
            return
        before = self.before
        after = extent(self.owner, layout, self.unchanged)
        layout.measured[self.owner] = after
        if self.motion is not None:
            if lookup:
                layout.resize(
                    self.owner,
                    lookup.move(
                        self.owner,
                        before,
                        after,
                        self.motion,
                        stationary=self.stationary,
                        refit=self.refit,
                    ),
                )
            elif after and before.ink:
                layout.remeasure(self.owner, after, before.ink)
            else:
                layout.resize(self.owner, after or self.motion.envelope(before.saved))
            return
        if after is None:
            if isinstance(self.owner, Component):
                # An incomplete diagram can still use a previously stored frame.
                return
            if isinstance(self.owner, (Group, Fragment)) and layout.page(
                self.owner
            ).contents.hidden(self.owner):
                # Hide the frame from its parent without deleting the original box.
                return
            if isinstance(self.owner, CDXMLRoot) and any(
                layout.page(p).contents.hidden(p) for p in self.owner.pages
            ):
                return
        if after == before.ink:
            return
        origin = lookup.origin(self.owner, before) if lookup else before
        if after and before.ink and origin.follows_ink:
            # The displacement retains small offsets in the serialized drawing.
            layout.remeasure(self.owner, after, before.ink)
        else:
            layout.resize(self.owner, origin.fit(after))


def frames(
    owners: list[CDXMLElement],
    before: GeometrySource,
    *,
    local: bool = False,
    edit: GeometryEdit | None = None,
    inherited: frozenset[Scope] = frozenset(),
) -> list[Frame]:
    """Visit each ancestor once, with children before parents even across reactions."""
    depths: dict[Container, int] = {}
    for owner in owners:
        branch: list[Container] = []
        current: CDXMLElement | None = owner
        while current is not None:
            if isinstance(current, Container):
                branch.append(current)
                if isinstance(current, Fragment) and not isinstance(current.parent, (Page, Group)):
                    # The internal graph of an abbreviation has its own coordinates.
                    break
            current = current.parent
        for depth, item in enumerate(reversed(branch)):
            depths[item] = depth
    result: list[Frame] = []
    for owner in sorted(depths, key=depths.__getitem__, reverse=True):
        if owner in inherited:
            continue  # Its own frame travels with its authored controls.
        origin = None
        unchanged = None
        if before.coords.present(owner, BOX) and (box := before.coords.box(owner)):
            if isinstance(owner, CDXMLRoot) and len(owner.pages) == 1:
                page = owner.pages[0]
                # A membership edit names its container. Only an actual page
                # transform carries the root frame along with that coordinate system.
                moving = page in inherited or (edit is not None and page in edit.transforms)
                if not moving and paper_frame(page, box, before.coords.box(page)):
                    continue
            if local and isinstance(owner, CDXMLRoot) and len(owner.pages) > 1:
                # The affected set includes shared vertices and reaction members.
                # A crop still needs the untouched sheets, but only their extents.
                changed = {outer_sheet(item) for item in owners}
                unchanged = {
                    page: measure_scope(before.page(page), page)
                    for page in owner.pages
                    if page not in changed
                }
            origin = FrameOrigin(
                box, extent(owner, before, unchanged), before.style(owner).line_width
            )
        captions = (
            relative_captions(owner, before, edit) if isinstance(owner, (Group, Fragment)) else None
        )
        if origin or captions:
            result.append(Frame(owner, origin, captions=captions, unchanged=unchanged))
    return result
