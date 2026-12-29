"""Parametric outlines in the coordinate axes of a CDXML BioShape."""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt

from cdxml_om._generated.enums import BioShapeType, FillType, LineType
from cdxml_om._generated.models import BioShape
from cdxml_om.core.errors import CodecError
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.primitives import Vec, bounds, corners, expand, union

from ..coordinates import Axes
from ..paths import Cubic, Path
from ..style import DrawingStyle
from .membranes import Contour, dna, helix, membrane
from .organelles import organelle


@dataclass(frozen=True, slots=True)
class BioDrawing:
    contours: tuple[Contour, ...]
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
        if shape.bio_shape_type in (BioShapeType.MEMBRANE_LINE, BioShapeType.MEMBRANE_MICELLE):
            # The minor handle locates the axis of the row or the center
            # of the micelle, including a signed offset from xyz.
            return Axes(axes.origin + axes.minor, axes.major, axes.minor)
        # Reversing only the minor handle keeps the silhouette facing the same way.
        return axes.perpendicular()
    if box := style.coords.box(shape):
        p, q = corners(bounds(corners(box)))
        return Axes((p + q) * 0.5, Vec((q.x - p.x) / 2, 0), Vec(0, (q.y - p.y) / 2))
    raise CodecError("bio shape needs axes or bounds")


def export_contours(
    shape: BioShape, style: DrawingStyle, drawing: BioDrawing, *, pixel: float
) -> tuple[Contour, ...]:
    """Position repeated heads on the export grid without altering the page plan."""
    if shape.bio_shape_type in (
        BioShapeType.MEMBRANE_ARC,
        BioShapeType.MEMBRANE_ELLIPSE,
        BioShapeType.MEMBRANE_MICELLE,
    ):
        return membrane(
            shape, _axes(shape, style), shape.bold_width or style.bold_width, pixel=pixel
        )
    return drawing.contours


def bio_geometry(shape: BioShape, style: DrawingStyle) -> BioDrawing | None:
    kind = shape.bio_shape_type
    if kind == BioShapeType.VALUE_1_SUBSTRATE_ENZYME:
        size = shape.enzyme_receptor_size
        points = _enzyme(0.25 if size is None else size / 100)
    elif kind == BioShapeType.RECEPTOR:
        neck = shape.neck_width
        points = _receptor(0.25 if neck is None else neck / 100)
    else:
        points = []
    if kind in (
        None,
        BioShapeType.UNDEFINED,
        BioShapeType.T_RNA,
        BioShapeType.VALUE_2_SUBSTRATE_ENZYME,
    ):
        style.issue(shape, f"unsupported bio shape {kind}")
        return None
    axes = _axes(shape, style)
    if axes.major.length < 1e-8 or (
        abs(axes.major.cross(axes.minor)) < 1e-8
        and kind
        not in (
            BioShapeType.MEMBRANE_LINE,
            BioShapeType.MEMBRANE_MICELLE,
            BioShapeType.HELIX_PROTEIN,
            BioShapeType.DNA,
        )
    ):
        style.issue(shape, "degenerate bio shape axes")
        return None
    width = shape.line_width or style.line_width
    if shape.line_type in (LineType.BOLD, LineType.DASHED_BOLD):
        width = shape.bold_width or style.bold_width
    elif shape.line_type == LineType.WAVY:
        style.issue(shape, "wavy bio shape outlines are unsupported")
    if not points:
        if kind in (
            BioShapeType.MEMBRANE_ARC,
            BioShapeType.MEMBRANE_ELLIPSE,
            BioShapeType.MEMBRANE_LINE,
            BioShapeType.MEMBRANE_MICELLE,
        ):
            contours = membrane(shape, axes, shape.bold_width or style.bold_width)
        elif kind == BioShapeType.DNA:
            contours = dna(shape, axes)
        elif kind == BioShapeType.HELIX_PROTEIN:
            contours = helix(shape, axes)
        else:
            filled = shape.fade_percent != 1000 or shape.fill_type in (
                FillType.SOLID,
                FillType.SHADED,
            )
            contours = organelle(kind, axes, filled=filled)
        if not contours:
            style.issue(shape, f"unsupported bio shape {kind}")
            return None
        frame = union(
            expand(
                bounds(v for path in part.paths for v in path.vertices()),
                part.pen(shape, width) / 2,
            )
            for part in contours
        )
        return BioDrawing(contours, (), width, frame)
    coords = [axes.point(p.x, p.y) for p in points]
    outline = Path(
        coords[0],
        tuple(Cubic(coords[i], coords[i + 1], coords[i + 2]) for i in range(1, len(coords), 3)),
        closed=True,
    )
    rims: tuple[Path, ...] = ()
    body = Contour((outline,))
    pen = body.pen(shape, width)
    if pen and kind == BioShapeType.RECEPTOR and shape.line_type != LineType.DASHED:
        # Repeated cubic endpoints require the first nonzero tangents.
        right = _rim(coords[7], coords[9], coords[10], pen)
        left = _rim(coords[-8], coords[-10], coords[-11], pen)
        if right and left:
            rims = (right, left)
    return BioDrawing((body,), rims, width, expand(axes.box, pen / 2))
