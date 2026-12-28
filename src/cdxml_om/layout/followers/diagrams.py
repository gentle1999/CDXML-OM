"""Edits that alter diagram dimensions without changing a stored frame directly."""

from __future__ import annotations

from cdxml_om._generated.models import (
    Border,
    PlasmidMarker,
    PlasmidRegion,
    TLCLane,
    TLCPlate,
    TLCSpot,
)
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.operations.context import GeometrySource
from cdxml_om.geometry.operations.controls import controls_for
from cdxml_om.geometry.operations.controls.diagrams import automatic_labels
from cdxml_om.geometry.primitives import Vec

from ..plan import Adjustment, Layout
from .attachments import relative_captions

DIAGRAM_PARTS = (Border, PlasmidMarker, PlasmidRegion, TLCLane, TLCSpot)


def follow_plate(item: CDXMLElement, prior: GeometrySource) -> Adjustment | None:
    """Keep residual label offsets across spot, lane and inherited pen changes."""
    adapter = controls_for(item)
    if adapter.defaults:
        plates = [p for p in item.document.find(TLCPlate) if not p.line_width]
    elif plate := adapter.plate:
        plates = [plate]
    else:
        return None
    before = {plate: labels for plate in plates if (labels := automatic_labels(plate, prior))}
    offsets = [
        follower
        for plate in plates
        for lane in plate.tlc_lanes
        for spot in lane.tlc_spots
        if (follower := relative_captions(spot, prior))
    ]
    if not before and not offsets:
        return None

    def update(layout: Layout) -> None:
        for follow in offsets:
            follow(layout)
        for plate, originals in before.items():
            for text, after in automatic_labels(plate, layout).items():
                old = originals.get(text)
                position = layout.coords.anchor(text)
                if old and position and old.follows(Vec.of(position)):
                    layout.translate(text, after.anchor - old.anchor)

    return update
