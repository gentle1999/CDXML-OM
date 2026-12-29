"""Editable shaded shapes in the document's foreground and paper colours."""

from __future__ import annotations

from math import cos, hypot, radians, sin

from lxml import etree

from cdxml_om.geometry.paths import Cubic, Path
from cdxml_om.geometry.primitives import Vec, number

from ._xml import child, path_data

_CONTOUR_STEP = 11 / 384
_OVAL_STEP = 7 / 256


def _tone(ink: str, paper: str, level: int, *, oval: bool = False) -> str:
    """Mix before colour conversion, using the native 32 quadratic levels."""
    weight = (32 - level) ** 2

    def component(i: int) -> str:
        a, b = int(ink[i : i + 2], 16), int(paper[i : i + 2], 16)
        value = b * 1024 + (a - b) * weight
        # Ovals use byte channels. In a contour fill the channels are
        # expanded to 16 bits before interpolation, then the high byte is used.
        byte = value // 1024 if oval else (value * 257 // 1024) >> 8
        return f"{byte:02x}"

    return "#" + "".join(map(component, (1, 3, 5)))


def _oval_light(angle: float, axes: Vec | None) -> Vec:
    """Transform the upper-left page highlight into the ellipse's unit square."""
    theta = radians(angle)
    if axes is None or min(axes.x, axes.y) < 1e-8:
        return Vec(-2 / 7, -2 / 7).rotate(-theta)
    # A general oblique oval uses the same nested contours as a freehand
    # shape. Project its page-space diagonal before normalising by each radius.
    c, s = cos(theta), sin(theta)
    x = hypot(axes.x * c, axes.y * s)
    y = hypot(axes.x * s, axes.y * c)
    diagonal = Vec(-x, -y).rotate(-theta)
    local = Vec(diagonal.x / axes.x, diagonal.y / axes.y)
    # The diagonal intersects the oval at half a unit from the centre.
    # Apply the contour light rule below and keep the focus inside the rim.
    return local.unit() * min(0.48, 0.35 + 0.025 * local.length)


def _focus(rim: float, crossings: list[float]) -> float:
    """Estimate the light position along the unit box diagonal."""
    crossings.sort()
    # Closed contours enter and leave in pairs. Ignore tips narrower than
    # a fifth of the diagonal when looking for the body of the shape.
    for start, end in zip(crossings[::2], crossings[1::2], strict=True):
        if end - start < 0.2:
            continue
        # A pronounced notch facing the light pulls the focus inwards.
        # Bound the displacement to a quarter of the box. A notch facing
        # away from the light must not pull it across the centre.
        if crossings[0] < 0.5 and start - rim > 0.05:
            rim = min(start, rim + 0.25)
        return 0.125 + 0.7 * rim
    # On a narrow diagonal strip keep the focus clear of the centre.
    return min(0.375, 0.125 + 0.7 * rim)


def _light(shape: Path, *, lobe: bool = False) -> Vec:
    """Aim the highlight inside the curved upper-left edge, in page coordinates."""
    box = shape.box
    corner = Vec(box.left, box.top)
    size = Vec(box.right - box.left, box.bottom - box.top)
    if min(size.x, size.y) < 1e-8:
        return corner + size * 0.5

    def diagonal(p: Vec) -> Vec:
        # Distance along the light ray and signed offset to its side.
        x, y = (p.x - box.left) / size.x, (p.y - box.top) / size.y
        return Vec((x + y) / 2, x - y)

    # Find spans of the diagonal within the filled path. A crescent can
    # graze the light ray at its tip before it reaches the main body.
    crossings: list[float] = []
    first = previous = diagonal(shape.start)
    rim = far = previous.x

    def edge(p: Vec, q: Vec) -> None:
        # Assign a vertex on the ray to just one of the two half planes.
        if (p.y > 0) != (q.y > 0):
            crossings.append(p.x + (q.x - p.x) * p.y / (p.y - q.y))

    for segment in shape.segments:
        if isinstance(segment, Cubic):
            b, c, d = diagonal(segment.first), diagonal(segment.second), diagonal(segment.end)
            projected = Cubic(b, c, d)
            values = [v.x for v in projected.extrema(previous)]
            rim, far = min(rim, *values), max(far, *values)
            # Use exact extrema for the rim and sample only cubics whose
            # control polygon straddles the ray. The SVG keeps the original path.
            offsets = (previous.y, b.y, c.y, d.y)
            if not lobe and min(offsets) <= 0 < max(offsets):
                p = previous
                for part in projected.subdivide(previous, 4):
                    edge(p, part.end)
                    p = part.end
        else:
            d = diagonal(segment if isinstance(segment, Vec) else segment.end)
            edge(previous, d)
            rim, far = min(rim, d.x), max(far, d.x)
        previous = d
    if lobe:
        # The stem and the broad tip have different curvature. Measure the
        # full projected width so reversing the handles keeps the page light.
        return corner + size * (0.125 + 0.35 * (1 - (far - rim)))
    edge(previous, first)
    return corner + size * _focus(rim, crossings)


class Shading:
    """Share paint servers only among shapes with matching paper and pen."""

    def __init__(self) -> None:
        self._ovals: dict[tuple[str, str, float, float, bool], str] = {}
        self._panels: dict[tuple[str, str, float, float, float], str] = {}
        self._outlines: dict[str, str] = {}

    def __bool__(self) -> bool:
        return bool(self._ovals or self._panels or self._outlines)

    def contour(
        self, parent: etree.Element, shape: Path, color: str, paper: str, *, lobe: bool
    ) -> None:
        """Reuse one Bézier outline for the 32 successively lighter native contours."""
        name = self._outlines.setdefault(path_data(shape), f"contour-{len(self._outlines)}")
        light = _light(shape, lobe=lobe)
        for i in range(32):
            inset = i * _CONTOUR_STEP
            child(
                parent,
                "use",
                href=f"#{name}",
                transform=f"translate({light * inset}) scale({number(1 - inset)})" if i else None,
                fill=_tone(color, paper, i),
            )

    def oval(self, ink: str, paper: str, angle: float, axes: Vec | None) -> str:
        light = _oval_light(angle, axes)
        key = (
            ink,
            paper,
            float(number(0.5 + light.x)),
            float(number(0.5 + light.y)),
            axes is not None,
        )
        name = self._ovals.setdefault(key, f"shade-{len(self._ovals)}")
        return f"url(#{name})"

    def panel(self, ink: str, paper: str, width: float, height: float, radius: float) -> str:
        # Object-bounding-box radii preserve a circular corner on a long panel.
        # The highlight moves inward as the rounded corners occupy more space.
        rx = radius / width if width else 0
        ry = radius / height if height else 0
        if radius:
            focus = 0.12 + 0.096 * (rx + ry)
        else:
            # Approximate the two measured insets for compact labels and
            # page-size backdrops with a continuous transition between them.
            focus = max(0.06156, min(4 / 35, 8 / max(1, min(width, height))))
        key = ink, paper, rx, ry, focus
        name = self._panels.setdefault(key, f"panel-{len(self._panels)}")
        return f"url(#{name})"

    def write(self, defs: etree.Element) -> None:
        for d, outline in self._outlines.items():
            child(defs, "path", id=outline, d=d)
        for (ink, paper, rx, ry, focus), name in self._panels.items():
            pattern = child(
                defs,
                "pattern",
                id=name,
                width=1,
                height=1,
                patternUnits="objectBoundingBox",
                patternContentUnits="objectBoundingBox",
            )
            # The outer rect clips its own corners. Each inset must also
            # retain the scaled corner radius, including at the highlight.
            for i in range(32):
                scale = 1 - i * _CONTOUR_STEP
                inset = focus * (1 - scale)
                child(
                    pattern,
                    "rect",
                    x=inset,
                    y=inset,
                    width=scale,
                    height=scale,
                    rx=rx * scale if rx and i else None,
                    ry=ry * scale if ry and i else None,
                    fill=_tone(ink, paper, i),
                )
        for (ink, paper, x, y, oblique), name in self._ovals.items():
            gradient = child(
                defs,
                "radialGradient",
                id=name,
                cx="50%",
                cy="50%",
                r="50%",
                fx=x,
                fy=y,
            )
            step = _CONTOUR_STEP if oblique else _OVAL_STEP
            child(gradient, "stop", offset=0, stop_color=paper)
            # Preserve flat bands with a short transition at each boundary.
            # A single smooth interpolation washes out the rim.
            for i in range(31, 0, -1):
                for level, delta in ((i, 0.2), (i - 1, -0.2)):
                    child(
                        gradient,
                        "stop",
                        offset=1 - (i + delta) * step,
                        stop_color=_tone(ink, paper, level, oval=not oblique),
                    )
