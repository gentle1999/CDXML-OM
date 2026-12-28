"""Parametric outlines in the coordinate axes of a CDXML BioShape."""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt

from cdxml_om._generated.enums import BioShapeType, LineType
from cdxml_om._generated.models import BioShape
from cdxml_om.core.errors import CodecError
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.primitives import Vec, bounds, corners, expand

from ..coordinates import Axes
from ..paths import Cubic, Path
from ..style import DrawingStyle


@dataclass(frozen=True, slots=True)
class BioDrawing:
    outline: Path
    rims: tuple[Path, ...]
    width: float
    frame: BoundingBox


def _enzyme(opening: float) -> list[Vec]:
    """Top half of the single-substrate outline, from the back to the notch."""
    if not 0 <= opening <= 0.5:
        raise CodecError("EnzymeReceptorSize is outside 0 to 50")
    # The lip extends past its end anchor. Normalize by the maximum of the
    # cubic, not by the control polygon, so resizing the opening keeps the axes.
    t = 1 / (1 - opening + sqrt(opening * (1 + opening)))
    extra = 3 * t * t * (1 - t) * opening - (1 - t) ** 3
    unit = 2 / (2 + 2 * opening + extra)
    lip = -1 + (2 + 2 * opening) * unit
    r = unit * opening
    upper = [
        Vec(-1, 0),
        Vec(-1, -2 * opening),
        Vec(-1 + 2 * r, -1),
        Vec(lip - unit, -1),
        Vec(lip, -1),
        Vec(lip + r, -2 * opening),
        Vec(lip, -2 * opening),
        Vec(lip - r, -2 * opening),
        Vec(lip - 2 * r, -opening),
        Vec(lip - 2 * r, 0),
    ]
    return upper + [Vec(p.x, -p.y) for p in reversed(upper[:-1])]


def _receptor(neck: float) -> list[Vec]:
    """From the base up the right stem to the center of the cup, then back."""
    if not 0 <= neck <= 1:
        raise CodecError("NeckWidth is outside 0 to 100")
    # The outside of the cup has its extremum halfway along its cubic.
    unit = 1 / (neck + 1.875)
    x = neck * unit
    rim = x + 1.5 * unit
    right = [
        Vec(0, 1),
        Vec(2 * unit, 1),
        Vec(unit, 0.5),
        Vec(x, 0.5),
        Vec(x, 0.5),
        Vec(x, 0),
        Vec(x, 0),
        Vec(x + 3 * unit, 0),
        Vec(rim, -1),
        Vec(rim, -1),
        Vec(rim, -0.5),
        Vec(rim, -0.5),
        Vec(0, -0.5),
    ]
    return right + [Vec(-p.x, p.y) for p in reversed(right[:-1])]


def _rim(before: Vec, tip: Vec, after: Vec, width: float) -> Path | None:
    """Clip a sharp stroke join to one pen width along its bisector."""
    a = (before - tip).unit()
    b = (after - tip).unit()
    bisector = (a + b).unit() * -1
    half = width / 2 if a.cross(b) > 0 else -width / 2
    left, right = a.right() * -half, b.right() * half
    sine = abs(a.cross(bisector))
    if sine < 1e-6:
        return None
    reach = min(width, abs(half) / sine)

    def corner(offset: Vec, along: Vec) -> Vec:
        dot = along.dot(bisector)
        if abs(dot) < 1e-6:
            return tip + offset
        return tip + offset + along * ((reach - offset.dot(bisector)) / dot)

    vertices = (tip, tip + left, corner(left, a), corner(right, b), tip + right)
    return Path(vertices[0], vertices[1:], closed=True)


def _axes(shape: BioShape, style: DrawingStyle) -> Axes:
    if axes := style.coords.axes(shape):
        # Reversing only the minor handle keeps the silhouette facing the same way.
        return axes.perpendicular()
    if box := style.coords.box(shape):
        p, q = corners(bounds(corners(box)))
        return Axes((p + q) * 0.5, Vec((q.x - p.x) / 2, 0), Vec(0, (q.y - p.y) / 2))
    raise CodecError("bio shape needs axes or bounds")


def bio_geometry(shape: BioShape, style: DrawingStyle) -> BioDrawing | None:
    kind = shape.bio_shape_type
    if kind == BioShapeType.VALUE_1_SUBSTRATE_ENZYME:
        size = shape.enzyme_receptor_size
        points = _enzyme(0.25 if size is None else size / 100)
    elif kind == BioShapeType.RECEPTOR:
        neck = shape.neck_width
        points = _receptor(0.25 if neck is None else neck / 100)
    else:
        style.issue(shape, f"unsupported bio shape {kind}")
        return None
    axes = _axes(shape, style)
    if abs(axes.major.cross(axes.minor)) < 1e-8:
        style.issue(shape, "degenerate bio shape axes")
        return None
    coords = [axes.point(p.x, p.y) for p in points]
    outline = Path(
        coords[0],
        tuple(Cubic(coords[i], coords[i + 1], coords[i + 2]) for i in range(1, len(coords), 3)),
        closed=True,
    )
    width = shape.line_width or style.line_width
    if shape.line_type == LineType.BOLD:
        width = shape.bold_width or style.bold_width
    elif shape.line_type == LineType.WAVY:
        style.issue(shape, "wavy bio shape outlines are unsupported")
    rims: tuple[Path, ...] = ()
    if kind == BioShapeType.RECEPTOR and shape.line_type != LineType.DASHED:
        # Repeated cubic endpoints require the first nonzero tangents.
        right = _rim(coords[7], coords[9], coords[10], width)
        left = _rim(coords[-8], coords[-10], coords[-11], width)
        if right and left:
            rims = (right, left)
    return BioDrawing(outline, rims, width, expand(axes.box, width / 2))
