"""Read authored references once, with the same parent and page conventions for every editor."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeAlias

from cdxml_om._generated.models import AltGroup, Annotation, Fragment, Group, Page
from cdxml_om.core.markers import Hint, LocalAxes, MarkerValue, Scalar

from ..coordinates import Coordinates
from ..primitives import Vec
from ..visibility import Representable, Scope
from .transform import Transform

Host: TypeAlias = Fragment | Group | Representable | AltGroup
CM_PER_POINT = 2.54 / 72


def rows(owner: Host, key: Hint) -> list[Annotation]:
    return [row for row in owner.annotations if row.keyword == key]


def has_hint(owner: Host, key: Hint) -> bool:
    """Even malformed or conflicting metadata occupies its original key."""
    return any(row.keyword == key for row in owner.annotations)


def hint(owner: Host, key: Hint) -> str | None:
    """Only one unambiguous annotation can establish a logical relationship."""
    matches = rows(owner, key)
    return matches[0].content if len(matches) == 1 else None


def marker(owner: Host, key: Hint) -> MarkerValue | None:
    matches = rows(owner, key)
    if len(matches) != 1:
        return None
    return owner.document.__cdxml_marker__(matches[0])


def number(owner: Host, key: Hint) -> float | None:
    value = marker(owner, key)
    return value.value if isinstance(value, Scalar) else None


def axes(owner: Host, *, parent_zoom: float = 1) -> LocalAxes | None:
    value = marker(owner, Hint.AXES)
    return value.relative_to(parent_zoom) if isinstance(value, LocalAxes) else None


def transform(axes: LocalAxes) -> Transform:
    return Transform(
        destination=Vec(axes.x / CM_PER_POINT, axes.y / CM_PER_POINT),
        degrees=axes.angle,
        factor=axes.zoom,
    )


def authored_frame(
    owner: Scope, coords: Coordinates, anchor: Callable[[Scope], Vec | None], *, infer: bool = False
) -> Transform | None:
    """Resolve a recorded frame. Only a needed missing ancestor uses an inferred pivot.

    The document stores expanded coordinates. The returned map therefore belongs
    at the boundary between local and sheet space, never on the expanded points.
    """
    if isinstance(owner, Page):
        box = coords.box(owner)
        if box and box.right > box.left and box.bottom > box.top:
            return Transform(destination=Vec(box.left, box.top))
        return Transform()
    value = axes(owner)
    if not infer and not value:
        return None
    parent = owner.parent
    outer = Transform()
    if isinstance(parent, (Page, Group)):
        outer = authored_frame(parent, coords, anchor, infer=True) or outer
    if value and value.relative_to(outer.factor):
        return transform(value).then(outer)
    if not infer:
        return None
    return Transform(
        destination=anchor(owner) or outer.destination, degrees=outer.degrees, factor=outer.factor
    )
