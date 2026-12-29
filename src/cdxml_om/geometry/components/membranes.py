"""Repeated parts of membrane, DNA and helical protein illustrations."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise
from math import ceil, cos, isfinite, pi, radians, sin, sqrt, tan, tau

from cdxml_om._generated.enums import BioShapeType, FillType
from cdxml_om._generated.models import BioShape, Curve
from cdxml_om.core.errors import CodecError

from ..coordinates import Axes
from ..paths import Cubic, Path
from ..primitives import Vec
from ..structure.patterns import wavy_bond


@dataclass(frozen=True, slots=True)
class Contour:
    paths: tuple[Path, ...]
    filled: bool = True
    source: Curve | None = None
    tint: float | None = None

    def paint(self, shape: BioShape) -> FillType | None:
        return shape.fill_type if self.filled and self.tint is None else None

    def pen(self, shape: BioShape, width: float) -> float:
        """Only the outline of a solid body disappears. Its inner strokes remain."""
        fill = self.paint(shape)
        if fill == FillType.SOLID:
            return 0.0
        return 0.24 if fill == FillType.SHADED else width


def _number(raw: str | None, default: float, *, positive: bool = True) -> float:
    try:
        value = default if raw is None else float(raw)
    except ValueError as exc:
        raise CodecError("invalid biological shape parameter") from exc
    if not isfinite(value) or (positive and value <= 0):
        raise CodecError("invalid biological shape parameter")
    return value


def ellipse(center: Vec, u: Vec, v: Vec) -> Path:
    vectors = (u, v, u * -1, v * -1)
    k = 0.5522847498307936
    return Path(
        center + vectors[0],
        tuple(
            Cubic(center + a + b * k, center + b + a * k, center + b)
            for a, b in zip(vectors, (*vectors[1:], vectors[0]), strict=True)
        ),
        closed=True,
    )


def _grid_chords(vertices: list[Vec], pixel: float) -> list[Vec]:
    """Merge successive equal pixel steps or a straight horizontal/vertical run."""

    # Use integer coordinates only for the decision. Snapping the actual
    # vertices would move every head and change the total guide length.
    def cell(p: Vec) -> Vec:
        return Vec(round(p.x / pixel), round(p.y / pixel))

    previous = cell(vertices[0])
    current = cell(vertices[1])
    result = [vertices[0]]
    for point, following in pairwise(vertices[1:]):
        end = cell(following)
        a, b = current - previous, end - current
        straight = (a.x == b.x == 0 or a.y == b.y == 0) and a.dot(b) >= 0
        if a != b and not straight:
            result.append(point)
            previous = current
        current = end
    result.append(vertices[-1])
    # A subpixel loop must still have a direction and a nonzero length.
    return result if len(result) > 2 else vertices


def _guide(axes: Axes, start: float, span: float, pixel: float | None = None) -> list[Vec]:
    """Flatten the cubic guide in the same direction as the native head sequence."""
    # ChemDraw breaks at *less* than 45 degrees. Each section starts at
    # the end of the sweep, so a short last chord lies at its lower angle.
    count = int(span / (pi / 4)) + 1
    angle = span / count
    if pixel is None:
        k = 4 * tan(angle / 4) / 3
    else:
        # The elliptical cubic's tangent length matters even when it differs
        # by less than a pixel. It can move a control step across a grid cell.
        k = sin(angle) * (sqrt(4 + 3 * tan(angle / 2) ** 2) - 1) / 3
    vertices = [axes.point(cos(start + span), sin(start + span))]
    for section in range(count):
        a = start + span - section * angle
        b = a - angle
        p = vertices[-1]
        q = axes.point(cos(a) + k * sin(a), sin(a) - k * cos(a))
        r = axes.point(cos(b) - k * sin(b), sin(b) + k * cos(b))
        s = axes.point(cos(b), sin(b))
        # At least eight steps per section. Long guides use a parameter
        # increment of 20 export pixels divided by the control polygon length.
        length = (q - p).length + (r - q).length + (s - r).length
        if not isfinite(length):
            raise CodecError("invalid membrane axes")
        increment = 4.8 / max(8 * 4.8, length)
        increment = max(increment, 1 / 512)
        for j in range(1, ceil(1 / increment)):
            t = increment * j
            u = 1 - t
            vertices.append(p * u**3 + q * (3 * t * u**2) + r * (3 * t**2 * u) + s * t**3)
        vertices.append(s)
    if pixel is not None:
        # Walk in drawing order before reversing. The first chord in a run
        # determines which subsequent vertices can be omitted.
        vertices = _grid_chords(vertices, pixel)
    vertices.reverse()
    return vertices


def _ring_length(axes: Axes) -> float:
    """Measure a closed guide with a chord tolerance of about 0.05 pt."""
    # At a pitch boundary the analytic circumference can fit a whole
    # extra pair of heads. Count along the flattened ring before spacing
    # the pairs on the cubic path. A chord has sagitta r * angle² / 8.
    radius = max(axes.major.length, axes.minor.length)
    count = min(4096, max(12, ceil(tau * sqrt(radius / 0.4))))
    points = (axes.point(cos(tau * i / count), sin(tau * i / count)) for i in range(count + 1))
    return sum((b - a).length for a, b in pairwise(points))


def _samples(
    axes: Axes, start: float, span: float, step: float, *, line: bool, pixel: float | None = None
) -> Iterator[tuple[Vec, Vec]]:
    """Walk by arc length so a flat elliptical segment keeps even spacing."""
    if line:
        vertices = [axes.point(-1, 0), axes.point(1, 0)]
    else:
        vertices = _guide(axes, start, span, pixel)
        # A very flat ellipse can end in a chord shorter than half a
        # 300 dpi pixel. Keep the endpoint, but measure its normal from
        # the next distinct sample so the heads do not tip into the row.
        if span != tau:
            threshold = min(0.12, step / 2)
            while len(vertices) > 2 and (vertices[1] - vertices[0]).length < threshold:
                del vertices[1]
            while len(vertices) > 2 and (vertices[-1] - vertices[-2]).length < threshold:
                del vertices[-2]
    distances = [(b - a).length for a, b in pairwise(vertices)]
    length = sum(distances)
    if not length or not isfinite(length / step) or length / step > 4096:
        raise CodecError("invalid number of membrane elements")
    closed = not line and span == tau
    # Fit whole intervals first, then distribute the fractional remainder.
    # Rounding up displaces the repeat by half a bead near the midpoint.
    measured = min(length, _ring_length(axes)) if closed else length
    intervals = max(1, int(measured / step))
    segment, elapsed = 0, 0.0
    for index in range(intervals if closed else intervals + 1):
        distance = index * length / intervals
        while segment + 1 < len(distances) and elapsed + distances[segment] < distance:
            elapsed += distances[segment]
            segment += 1
        tangent = (vertices[segment + 1] - vertices[segment]).unit()
        yield vertices[segment] + tangent * (distance - elapsed), tangent.right()


def membrane(
    shape: BioShape, axes: Axes, bold: float, *, pixel: float | None = None
) -> tuple[Contour, ...]:
    size = _number(shape.membrane_element_size, 10)
    kind = shape.bio_shape_type
    micelle = kind == BioShapeType.MEMBRANE_MICELLE
    line = kind == BioShapeType.MEMBRANE_LINE
    if micelle:
        core = axes.major * 1.2
        axes = Axes(axes.origin, core, core.right())
    start, span = 0.0, tau
    if kind == BioShapeType.MEMBRANE_ARC:
        first = _number(shape.membrane_start_angle, 0, positive=False)
        last = _number(shape.membrane_end_angle, 180, positive=False)
        start, span = radians(first % 360), radians((last - first) % 360) or tau
    heads: list[Path] = []
    tails: list[Path] = []
    radius = size / 2
    for p, n in _samples(axes, start, span, size, line=line, pixel=pixel):
        for sign in (-1,) if micelle else (-1, 1):
            direction = n * sign
            head = p + direction * size
            heads.append(ellipse(head, Vec(radius, 0), Vec(0, radius)))
            if micelle:
                # A single inward wavy tail reaches one head diameter
                # beyond the guide circle, using the document's wave pitch.
                tails.append(wavy_bond(head - direction * radius, p - direction * size, bold))
                continue
            for side in (-1, 1):
                shift = n.right() * (side * radius / 4)
                tails.append(
                    Path(head - direction * radius + shift, (p + shift + direction * (size / 20),))
                )
    tails_layer = Contour(tuple(tails), filled=False)
    if line or micelle or shape.fill_type == FillType.SOLID:
        return tails_layer, Contour(tuple(heads))
    # ChemDraw walks an arc back from its end. Concave-side heads can
    # overlap. Fill each over the preceding rim before stroking its own.
    return (tails_layer, *(Contour((head,)) for head in reversed(heads)))


def dna(shape: BioShape, axes: Axes) -> tuple[Contour, ...]:
    """Two offset ribbons along a directed baseline, with the child curve pens."""
    length = axes.major.length * 2
    origin = axes.origin - axes.major
    u = axes.major.unit()
    v = u.right()
    height = _number(shape.dna_wave_height, max(axes.minor.length * 2, 12))
    period = _number(shape.dna_wave_length, height * 1.32)
    thickness = _number(shape.dna_wave_width, height / 4)
    offset = _number(shape.dna_wave_offset, thickness, positive=False)
    if not isfinite(length / period) or length / period > 1024:
        raise CodecError("invalid number of DNA turns")
    # Complete half turns alternate which strand faces the viewer. Width
    # is an offset along the baseline, so the rails meet at flat ends.
    count = max(1, int(length / period * 2))
    step = u * (period / 2)
    run = step * 0.5
    shift = u * thickness
    rise = v * height
    curves = tuple(shape.curves)

    def strand(index: int) -> Contour:
        paths: list[Path] = []
        for i in range(count):
            start = origin + step * i + u * (offset if i % 2 != index else 0)
            end = start + step
            if index:
                start -= rise
            else:
                end -= rise
            paths.append(
                Path(
                    start,
                    (
                        Cubic(start + run, end - run, end),
                        end + shift,
                        Cubic(end + shift - run, start + shift + run, start + shift),
                    ),
                    closed=True,
                )
            )
        return Contour(
            tuple(paths),
            source=curves[index] if index < len(curves) else None,
            tint=0 if index else None,
        )

    return strand(0), strand(1)


def _cylinder(center: Vec, half: Vec, rise: Vec, cap: Vec) -> tuple[Path, Path]:
    """The top has a visible near rim. The bottom shows only its front edge."""
    top, bottom = center - rise, center + rise
    body = Path(
        top - half,
        (
            Cubic(top - half - cap, top + half - cap, top + half),
            bottom + half,
            Cubic(bottom + half + cap, bottom - half + cap, bottom - half),
        ),
        closed=True,
    )
    rim = Path(top + half, (Cubic(top + half + cap, top - half + cap, top - half),))
    return body, rim


def _loop(center: Vec, across: Vec, out: Vec, radius: float, pipe: float, extra: float) -> Path:
    """Trace the two sides of a connector around its centerline, including both end caps."""
    outer, inner = radius + pipe / 2, max(0.0, radius - pipe / 2)
    x, dx = across * outer, across * inner
    y, dy = out * (outer + extra), out * (inner + extra)
    crown, inside = center + y, center + dy
    left = Cubic(center - x + y * 0.5, crown - x * 0.5, crown)
    right = Cubic(crown + x * 0.5, center + x + y * 0.5, center + x)
    if not pipe:
        return Path(center - x, (left, right))
    cap = out * pipe
    return Path(
        center - x,
        (
            left,
            right,
            Cubic(center + x - cap, center + dx - cap, center + dx),
            Cubic(center + dx + dy * 0.5, inside + dx * 0.5, inside),
            Cubic(inside - dx * 0.5, center - dx + dy * 0.5, center - dx),
            Cubic(center - dx - cap, center - x - cap, center - x),
        ),
        closed=True,
    )


def _elbow(base: Vec, inward: Vec, out: Vec, radius: float, pipe: float, extra: float) -> Path:
    """A projecting terminal turns back towards the array and ends in a flat cut."""
    pivot = base + out * (2 * extra) + inward * radius
    outer, inner = radius + pipe / 2, max(0.0, radius - pipe / 2)
    start, end = pivot - inward * outer, pivot + out * outer
    bend = Cubic(start + out * (outer / 2), end - inward * (outer / 2), end)
    if not pipe:
        return Path(base, (start, bend))
    a, b = pivot - inward * inner, pivot + out * inner
    half, cap, reach = inward * (pipe / 2), out * pipe, inward * (10 * pipe)
    return Path(
        base - half,
        (
            start,
            bend,
            end + reach,
            b + reach,
            b,
            Cubic(b - inward * (inner / 2), a + out * (inner / 2), a),
            base + half,
            Cubic(base + half - cap, base - half - cap, base - half),
        ),
        closed=True,
    )


def helix(shape: BioShape, axes: Axes) -> tuple[Contour, ...]:
    """Draw rear tubes, cylinders and front tubes in their native stacking order."""
    diameter = _number(shape.cylinder_width, 10)
    height = _number(shape.cylinder_height, 48)
    gap = _number(shape.cylinder_distance, 5, positive=False)
    pipe = _number(shape.pipe_width, 1.5, positive=False)
    extra = _number(shape.helix_protein_extra, 6, positive=False)
    step = diameter + gap
    if (
        pipe < 0
        or step <= 0
        or not isfinite(axes.major.length / step)
        or axes.major.length / step > 512
    ):
        raise CodecError("invalid helix spacing")
    count = max(1, int(2 * axes.major.length / step))
    u = axes.major.unit()
    v = u.right()
    half = u * (diameter / 2)
    rise = v * (height / 2)
    first = axes.origin - axes.major + axes.minor + half
    centers = [first + u * (i * step) for i in range(count)]
    curves = tuple(shape.curves)
    parts: list[Contour] = []

    def add(paths: tuple[Path, ...], *, filled: bool = True) -> None:
        template = curves[len(parts)] if len(parts) < len(curves) else None
        parts.append(Contour(paths, filled, template))

    def tubes(*, front: bool) -> None:
        out = v * (-1 if front else 1)
        offset = out * (height / 2 + (pipe / 2 if front else pipe))
        for i in range(0 if front else 1, count + 1, 2):
            if i == 0:
                path = _elbow(first + offset, u, out, step / 2, pipe, extra)
            elif i == count:
                if front:
                    break
                path = _elbow(centers[-1] + offset, u * -1, out, step / 2, pipe, extra)
            else:
                center = (centers[i - 1] + centers[i]) * 0.5 + offset
                # The seven-helix symbol has a longer second intracellular loop.
                depth = extra if count == 7 and i == 3 else 0.0
                path = _loop(center, u, out, step / 2, pipe, depth)
            add((path,), filled=bool(pipe))

    tubes(front=False)
    for center in centers:
        add(_cylinder(center, half, rise, v * (diameter / 4)))
    tubes(front=True)
    return tuple(parts)
