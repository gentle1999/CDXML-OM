"""Local rectangles, content extents and authored margins."""

from __future__ import annotations

from dataclasses import dataclass, replace

from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.coordinates.bindings import BOX
from cdxml_om.geometry.operations.controls import controls_for
from cdxml_om.geometry.operations.local import (
    Correction,
    LocalControl,
    difference,
    offset,
)
from cdxml_om.geometry.operations.poses import Pose, Poses
from cdxml_om.geometry.operations.transform import Transform
from cdxml_om.geometry.page.bounds import FrameOrigin as FrameOrigin
from cdxml_om.geometry.page.measure import Container
from cdxml_om.geometry.visibility import Scope


@dataclass(frozen=True, slots=True)
class ManualFrame:
    """A local authored rectangle with slack on its four edges, even after expansion."""

    rectangle: LocalControl
    margins: Correction | None
    empty: bool
    pen: float
    alignment: Transform

    @staticmethod
    def reference(owner: Container) -> Scope | None:
        return controls_for(owner).frame_axes()

    @classmethod
    def capture(
        cls,
        owner: Container,
        before: FrameOrigin,
        poses: Poses,
    ) -> ManualFrame:
        basis = poses.world(cls.reference(owner))
        # Store the authored rectangle in axes parallel to its own sides.
        # This keeps all four corners recoverable after non-orthogonal turns.
        alignment = Transform(degrees=-basis.degrees)
        parallel = alignment.then(basis)
        local = LocalControl.bind(owner, BOX, before.saved, parallel)
        assert isinstance(local.value, BoundingBox)
        margins = (
            difference(parallel.inverse().pair(before.ink), local.value) if before.ink else None
        )
        return cls(local, margins, before.ink is None, before.pen, alignment)

    def reparent(self, before: Transform, after: Transform) -> ManualFrame:
        """Change the basis, preserving all four authored corners and their margins."""
        if before == after:
            return self
        return replace(self, alignment=self.alignment.then(before).then(after.inverse()))

    def measure(
        self, owner: Container, poses: Poses, changes: dict[Scope, Pose] | None = None
    ) -> FrameOrigin:
        basis = poses.world(self.reference(owner), changes)
        motion = self.alignment.then(basis)
        assert isinstance(self.rectangle.value, BoundingBox)
        if motion.degrees:
            saved = motion.envelope(self.rectangle.value)
        else:
            value = self.rectangle.project(owner, BOX, motion)
            assert isinstance(value, BoundingBox)
            saved = value
        basis_ink = offset(self.rectangle.value, self.margins)
        assert isinstance(basis_ink, BoundingBox)
        content = None if self.empty else motion.envelope(basis_ink)
        return FrameOrigin(saved, content, self.pen)
