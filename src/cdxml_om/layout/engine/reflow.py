"""A pure measurement pass over the old OM and a set of proposed controls."""

from __future__ import annotations

from dataclasses import dataclass

from cdxml_om._generated.models import Group
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates import Coordinates
from cdxml_om.geometry.operations.context import GeometrySource
from cdxml_om.geometry.operations.relations import Reconnection
from cdxml_om.geometry.page import PageUpdate

from ..followers import affected
from ..plan import INCOMPLETE, Adjustment, Layout, Projector
from .frames import Frame, FramePass, frames


@dataclass(frozen=True, slots=True)
class Reflow:
    """Solve controls and derived coordinates in one isolated candidate view."""

    ancestors: list[Frame]
    adjust: Adjustment | None = None
    strict: bool = False
    controls: Coordinates | Projector | None = None
    update: PageUpdate | None = None
    created: Group | None = None
    geometry_affected: bool = True
    reconnected: Reconnection | None = None
    deferred_points: bool = False
    participants: tuple[CDXMLElement, ...] = ()

    def __call__(self, lookup: FramePass | None = None) -> Layout | None:
        layout = Layout(self.controls, self.update)
        try:
            if self.adjust:
                self.adjust(layout)
            for frame in self.ancestors:
                frame.update(layout, lookup)
        except INCOMPLETE:
            if self.strict:
                raise
            # A malformed legacy drawing can be repaired one property at a time.
            # Avoid publishing a partial set of geometric changes.
            return None
        return layout


def capture(
    before: GeometrySource,
    owners: list[CDXMLElement],
    adjust: Adjustment | None = None,
    *,
    local: bool = True,
) -> Reflow:
    participants = affected(owners, before)
    return Reflow(
        frames(participants, before, local=local), adjust, participants=tuple(participants)
    )
