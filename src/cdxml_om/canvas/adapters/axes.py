"""Project and recognize handles derived from a shaft's endpoints and bend."""

from __future__ import annotations

from cdxml_om.core.errors import CodecError
from cdxml_om.geometry.coordinates import Axes
from cdxml_om.geometry.graphics.arcs import Arc
from cdxml_om.geometry.graphics.arrows import Shaft
from cdxml_om.geometry.primitives import Vec

from ..pens import Depths
from ..shapes import Ellipse
from .context import points, pt

XYZ = tuple[float, float, float]


def depth(v: Vec, z_cm: float, *, precise: bool = False) -> XYZ:
    if precise:
        return v.x, v.y, pt(z_cm, precise=True)
    return points(v.x), points(v.y), pt(z_cm)


def arc_handles(
    start: Vec,
    end: Vec,
    angle: float,
    turn: float,
    depths: Depths,
    ellipse: Ellipse | None = None,
) -> tuple[XYZ, XYZ, XYZ]:
    directions = None
    if ellipse:
        directions = Vec(*ellipse.major).rotate(turn), Vec(*ellipse.minor).rotate(turn)
    axes = Arc.fit_axes(start, end, angle, directions)
    # A circle has no preferred direction. Carry the local frame so a
    # turn before creation and the same turn after a preview agree.
    if directions is None and turn:
        axes = Axes(axes.origin, axes.major.rotate(turn), axes.minor.rotate(turn))
    center, major, minor = axes.origin, axes.origin + axes.major, axes.origin + axes.minor
    first = depth(center, depths.center)
    second = depth(major, depths.major)
    third = depth(minor, depths.minor)
    if first[:2] in (second[:2], third[:2]):
        first = depth(center, depths.center, precise=True)
        second = depth(major, depths.major, precise=True)
        third = depth(minor, depths.minor, precise=True)
    return first, second, third


def fitted_circle(shaft: Shaft, turn: float, depths: Depths) -> bool:
    """An exact circular fit is derivable. Even a single rounded guide is independent."""
    if not (shaft.center and shaft.major and shaft.minor):
        return False
    try:
        center, major, minor = arc_handles(shaft.start, shaft.end, shaft.angle, turn, depths)
    except (CodecError, ArithmeticError):
        return False
    return (
        Vec(*center[:2]) == shaft.center
        and Vec(*major[:2]) == shaft.major
        and Vec(*minor[:2]) == shaft.minor
    )
