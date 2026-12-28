"""Recover authored relations that have no distinct CDXML shape.

Use ordinary nonprinting annotations, never a second copy of the geometry.
Opening an external drawing does not add annotations. Editing a container's
local axes records them so later local placements can use the same origin.
"""

from __future__ import annotations

from collections.abc import Callable, Generator
from contextlib import ExitStack, contextmanager

from cdxml_om._generated.models import Annotation, Fragment, Node, Text
from cdxml_om.core.errors import ReferenceResolutionError
from cdxml_om.core.markers import Hint as Hint
from cdxml_om.core.markers import LocalAxes, scalar
from cdxml_om.core.markers import Role as Role
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.operations.authored import axes, number
from cdxml_om.geometry.operations.markers import Host as Host
from cdxml_om.geometry.operations.markers import NewMarker
from cdxml_om.geometry.operations.markers import has_hint as has_hint
from cdxml_om.geometry.operations.markers import hint as hint
from cdxml_om.geometry.operations.markers import rows as _rows

from ..coordinates import ORIGIN, Placed, Space, Transform
from ..style import Align


def linked(owner: Host, key: Hint) -> CDXMLElement | None:
    """Resolve only one valid document link, including after a registry rename."""
    entries = _rows(owner, key)
    if len(entries) != 1:
        return None
    value = entries[0].raw_reference_id(Annotation.content.property_id)
    if not isinstance(value, int):
        return None
    try:
        return owner.document.get(value)
    except (ReferenceResolutionError, ValueError):
        return None


def follow_driver(owner: Host) -> CDXMLElement | None:
    return linked(owner, Hint.FOLLOW)


def label_alignment(node: Node) -> Align | None:
    """Only an authored, unambiguous label can be omitted for implicit carbon."""
    value = hint(node, Hint.ATOM_LABEL)
    return next((align for align in Align if align == value), None)


def default_width(owner: Fragment) -> float | None:
    return number(owner, Hint.WIDTH)


def magnification(owner: Host) -> float:
    """Native lengths include scale. Keep the dimensionless multiplier if authored."""
    return number(owner, Hint.ZOOM) or 1.0


def orientation(owner: Host) -> float:
    return number(owner, Hint.TURN) or 0


def _encode(pose: Transform) -> str:
    # A container has no CDXML fields for its chosen local origin, turn or scale.
    # Explicit child locations remain authoritative. Store no solved coordinates.
    return LocalAxes(*pose.origin, pose.angle, pose.zoom).encode()


def local_axes(owner: Host, parent: Space | None = None) -> Transform | None:
    """A missing, malformed or ambiguous hint never changes the native input."""
    zoom = parent.world.zoom if parent is not None else 1.0
    pose = axes(owner, parent_zoom=zoom)
    return Transform((pose.x, pose.y), pose.angle, pose.zoom) if pose else None


def restore(item: Placed, pose: Transform) -> None:
    item.move_to(item.units.read(pose.origin))
    item.rotate(pose.angle)
    item.scale(pose.zoom)


class Relations:
    """Assign all visible object IDs before adding optional semantic information."""

    def __init__(self, require: Callable[[Host], None]) -> None:
        self._require = require
        self._pending: dict[tuple[Host, Hint], str | Host] = {}
        self._originals: dict[tuple[Host, Hint], str | None] | None = None
        self._undo: ExitStack | None = None
        self._retired: set[tuple[Host, Hint]] = set()
        self._appended: dict[Host, None] = {}
        self.inherited_axes: set[Host] = set()

    @contextmanager
    def provisional(
        self, originals: dict[tuple[Host, Hint], str | None], undo: ExitStack
    ) -> Generator[None, None, None]:
        """Only optional annotations born in this transaction may disappear."""
        self._originals = originals
        self._undo = undo
        try:
            yield
            # As in a single flush, append anonymous pose rows after the
            # component's own metadata, with the scale preceding the angle.
            # Imported rows and markers with public IDs stay in place.
            ordered = dict.fromkeys(o for o, key in self._pending if key is not Hint.TURN)
            ordered.update(self._appended)
            for owner in ordered:
                for pose in (Hint.ZOOM, Hint.TURN):
                    slot = owner, pose
                    if (
                        self.created(owner, pose)
                        and slot not in self._retired
                        and slot not in self._pending
                    ):
                        if value := hint(owner, pose):
                            self._retired.add(slot)
                            self._pending[slot] = value
            for owner, key in self._retired:
                for row in _rows(owner, key):
                    owner.annotations.remove(row)
        finally:
            self._appended.clear()
            self._retired.clear()
            self.inherited_axes.clear()
            self._originals = None
            self._undo = None

    def appended_runs(self, text: Text) -> None:
        """Keep new glyph runs ahead of anonymous pose hints born in this draft."""
        if self.created(text, Hint.ZOOM):
            self._require(text)
            self._appended[text] = None

    def touched(self, owner: Host, key: Hint) -> bool:
        """A re-solved gesture can start before a previously published marker."""
        return self._originals is not None and (owner, key) in self._originals

    def restore_value(self, owner: Host, key: Hint) -> None:
        """Reinstate the original spelling when all drivers of a draft hint withdraw."""
        if self._originals is not None and (owner, key) in self._originals:
            original = self._originals[owner, key]
            self.set_value(owner, key, original or "", optional=original is None)

    def created(self, owner: Host, key: Hint) -> bool:
        slot = owner, key
        return (
            self._originals is not None
            and slot in self._originals
            and self._originals[slot] is None
        )

    def remember(self, owner: Host, key: Hint, value: str) -> None:
        self._require(owner)
        if key in (Hint.LEVEL, Hint.FOLLOW):
            raise TypeError(f"{key} requires a bound target")
        self._pending[owner, key] = value

    def mark(self, owner: Host, role: Role, *, active: bool = True) -> None:
        slot = owner, Hint.ROLE
        if not active:
            if self.created(owner, Hint.ROLE):
                self._pending.pop(slot, None)
                self._retired.add(slot)
        elif slot not in self._pending and not has_hint(owner, Hint.ROLE):
            if role is Role.FLEXIBLE_SHAFT:
                self.set_value(owner, Hint.ROLE, role)
            else:
                self.remember(owner, Hint.ROLE, role)

    def set_value(self, owner: Host, key: Hint, value: str, *, optional: bool = False) -> None:
        self._require(owner)
        if key in (Hint.LEVEL, Hint.FOLLOW):
            raise TypeError(f"{key} requires a bound target")
        rows = _rows(owner, key)
        if len(rows) > 1:
            raise ValueError(f"ambiguous {key} annotations")
        if optional and not rows and (owner, key) not in self._pending:
            return
        if self._originals is not None and key in (
            Hint.AXES,
            Hint.TURN,
            Hint.ZOOM,
            Hint.ROLE,
            Hint.HEAD_SIZING,
            Hint.CORNER_ROUNDING,
        ):
            slot = owner, key
            if slot not in self._originals:
                assert self._undo is not None
                self._undo.callback(self._originals.pop, slot, None)
                self._originals[slot] = (rows[0].content or "") if rows else None
            original = self._originals[slot]
            if optional and original is None:
                self._pending.pop(slot, None)
                self._retired.add(slot)
                return
            self._retired.discard(slot)
            if key is Hint.AXES and original is not None:
                if LocalAxes.parse(original) == LocalAxes.parse(value):
                    value = original
            if key in (Hint.ZOOM, Hint.TURN) and original is not None:
                try:
                    if scalar(key, original) == scalar(key, value):
                        value = original
                except ValueError:
                    # An opaque source row is never owned by a draft.
                    return
        if not rows:
            self.remember(owner, key, value)
        elif rows[0].content != value:
            rows[0].content = value

    def _link(self, owner: Host, key: Hint, target: Host) -> None:
        self._require(owner)
        if owner.document is not target.document or owner is target:
            raise ValueError(f"invalid {key} target")
        owner.document.__cdxml_check_link__(target)
        self._pending[owner, key] = target

    def attach_level(self, owner: Text, center: Node) -> None:
        self._link(owner, Hint.LEVEL, center)

    def follow(self, owner: Host, driver: Host) -> None:
        self._link(owner, Hint.FOLLOW, driver)

    def scale(self, owner: Host, item: Placed) -> None:
        zoom = item.local.zoom
        if zoom == magnification(owner):
            return
        self.set_value(owner, Hint.ZOOM, str(zoom), optional=zoom == 1)

    def pose(self, owner: Host, item: Placed) -> None:
        self.scale(owner, item)
        if item.local.angle != orientation(owner):
            self.set_value(owner, Hint.TURN, str(item.local.angle), optional=item.local.angle == 0)

    def axes(self, owner: Host, item: Placed, *, initial: bool = False) -> None:
        if initial:
            self.remember(owner, Hint.AXES, _encode(item.local))
        else:
            self.set_value(owner, Hint.AXES, _encode(item.local))

    def release_axes(self, owner: Host) -> None:
        """Retire only an inferred frame introduced by this preview."""
        slot = owner, Hint.AXES
        if self.created(owner, Hint.AXES):
            self._pending.pop(slot, None)
            self._retired.add(slot)

    def update_axes(self, owner: Host, item: Placed) -> None:
        if local_axes(owner) is not None:
            self.set_value(owner, Hint.AXES, _encode(item.local))
        elif (
            item.local.origin != ORIGIN or item.local.angle or item.local.zoom != 1
        ) and not has_hint(owner, Hint.AXES):
            self.axes(owner, item)

    def finish(self) -> None:
        pose: list[NewMarker] = []
        for (owner, key), value in self._pending.items():
            if isinstance(value, CDXMLElement):
                owner.document.__cdxml_project_link__(owner, key, value)
                continue
            if key in (Hint.ZOOM, Hint.TURN):
                pose.append(NewMarker(owner, key, scalar(key, value)))
            else:
                owner.annotations.create(keyword=key.value, content=str(value))
        if pose:
            pose.sort(key=lambda marker: marker.key is Hint.TURN)
            pose[0].owner.document.__cdxml_project_pose__(tuple(pose))
        self._pending.clear()
