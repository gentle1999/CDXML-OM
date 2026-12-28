"""Fit a container against measured ink without discarding manual whitespace."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from cdxml_om._generated.models import Arrow, BioShape, Curve, Graphic
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.models import CDXMLElement

from ..coordinates import Coordinates
from ..coordinates.bindings import BOX, CENTER, CURVE, CURVE_3D, TAIL, XYZ, Role
from ..primitives import Vec, anchor_frame, rounded, union
from ..style import DEFAULT_LINE_WIDTH

# Stored bounds and their source coordinates round independently to 0.01 pt.
_EDGE_TOLERANCE = 0.025


def drawing_frame(item: CDXMLElement, coords: Coordinates, ink: BoundingBox) -> BoundingBox:
    """Use an authored handle for rounding without depending on an output frame."""
    if isinstance(item, (Arrow, Graphic)):
        if anchor := coords.get(item, TAIL) or coords.get(item, CENTER):
            return anchor_frame(ink, anchor)
    elif isinstance(item, Curve):
        if points := coords.get(item, CURVE) or coords.get(item, CURVE_3D):
            return anchor_frame(ink, points[0])
    elif isinstance(item, BioShape):
        if anchor := coords.get(item, XYZ):
            return anchor_frame(ink, anchor)
    if coords.role(item) in (Role.HANDLES, Role.PLACEMENT) and (box := coords.box(item)):
        return anchor_frame(ink, Vec(box.left, box.top))
    return rounded(ink)


def _minimum(saved: float, old: float, new: float) -> float:
    """A tight side tracks its ink. Spare space can be consumed, never used as a clip."""
    if abs(old - new) < 1e-9:
        return saved
    if abs(old - saved) <= _EDGE_TOLERANCE:
        return new
    # Leave deliberate margins and unrelated pre-existing overhangs alone.
    return new if new < min(old, saved) else saved


def _resize(saved: BoundingBox, old: BoundingBox, new: BoundingBox) -> BoundingBox:
    """Treat maxima as reflected minima so expansion is symmetric on all four sides."""
    box = BoundingBox(
        _minimum(saved.left, old.left, new.left),
        _minimum(saved.top, old.top, new.top),
        -_minimum(-saved.right, -old.right, -new.right),
        -_minimum(-saved.bottom, -old.bottom, -new.bottom),
    )
    if box.left > box.right or box.top > box.bottom:
        return saved
    return box


@dataclass(frozen=True, slots=True)
class FrameOrigin:
    """A temporary measurement of the frame and its content in one layout pass."""

    property_id: ClassVar[str] = BOX.property_id
    saved: BoundingBox
    ink: BoundingBox | None
    pen: float = DEFAULT_LINE_WIDTH

    @property
    def tight(self) -> bool:
        if self.ink is None:
            return False
        # A carried frame may have more decimal places than the file's
        # original edges. It stays tight when both moved by the same amount.
        return self.saved == rounded(self.ink) or rounded(self.saved, 10) == rounded(self.ink, 10)

    @property
    def follows_ink(self) -> bool:
        """Allow for independent rounding and the convention for outside pen edges."""
        if self.ink is None:
            return False
        saved, ink = self.saved, self.ink
        allowance = max(DEFAULT_LINE_WIDTH, self.pen / 2)
        return all(
            -_EDGE_TOLERANCE <= margin <= allowance + _EDGE_TOLERANCE
            for margin in (
                ink.left - saved.left,
                ink.top - saved.top,
                saved.right - ink.right,
                saved.bottom - ink.bottom,
            )
        )

    def dragged(self, current: BoundingBox | None) -> BoundingBox:
        """Keep the exact drag unless a follower also changed a side of the ink."""
        if self.ink is None or current is None:
            return self.saved

        def edge(saved: float, expected: float, actual: float) -> float:
            delta = actual - expected
            return round(saved + delta, 10) if abs(delta) > _EDGE_TOLERANCE else saved

        frame = BoundingBox(
            edge(self.saved.left, self.ink.left, current.left),
            edge(self.saved.top, self.ink.top, current.top),
            edge(self.saved.right, self.ink.right, current.right),
            edge(self.saved.bottom, self.ink.bottom, current.bottom),
        )
        if frame.left > frame.right or frame.top > frame.bottom:
            return current
        return frame

    def fit(self, current: BoundingBox | None) -> BoundingBox | None:
        if current is None:
            return None if self.tight else self.saved
        if self.ink is None:
            # The first object must not discard the empty document's chosen extent.
            return union((self.saved, current))
        return _resize(self.saved, self.ink, current)
