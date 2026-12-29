"""Vector approximations for organelle and pathway symbols in a local unit box."""

from __future__ import annotations

from math import cos, radians, sin

from cdxml_om._generated.enums import BioShapeType

from ..coordinates import Axes
from ..paths import Cubic, Path
from ..primitives import Vec
from .membranes import Contour, ellipse


def _sac(axes: Axes, rx: float, ry: float, spine: tuple[Vec, ...]) -> Path:
    """Sweep an elliptical pen along a Bézier spine and round both ends."""

    # Measure the spine in pen radii. This keeps the offsets perpendicular
    # even when the horizontal and vertical handles have unequal lengths.
    def point(v: Vec) -> Vec:
        return axes.point(v.x * rx, v.y * ry)

    rail = [Vec(p.x / rx, p.y / ry) for p in spine]
    path: list[Cubic] = []
    for _ in range(2):
        for i in range(0, len(rail) - 1, 3):
            a, b, c, d = rail[i : i + 4]
            first = None
            for k in range(3):
                u = k / 2
                v = 1 - u
                pos = a * v**3 + b * (3 * v * v * u) + c * (3 * v * u * u) + d * u**3
                tangent = (b - a) * (v * v) + (c - b) * (2 * u * v) + (d - c) * (u * u)
                bend = ((c - b) - (b - a)) * v + ((d - c) - (c - b)) * u
                normal = tangent.unit().right()
                # The offset rail shortens on an inside bend. Half-curve
                # derivatives supply the two handles on either side.
                curvature = 2 * tangent.cross(bend) / (3 * tangent.length**3)
                handle = tangent * ((1 - curvature) / 2)
                edge = pos + normal
                if first is not None:
                    path.append(Cubic(first, point(edge - handle), point(edge)))
                first = point(edge + handle)
        end = rail[-1]
        tip = (end - rail[-2]).unit()
        side = tip.right()
        for start, finish in ((side, tip), (tip, side * -1)):
            path.append(
                Cubic(
                    point(end + start + finish * 0.552285),
                    point(end + finish + start * 0.552285),
                    point(end + finish),
                )
            )
        rail.reverse()
    return Path(path[-1].end, tuple(path), closed=True)


def _golgi(axes: Axes) -> tuple[Contour, ...]:
    """Six bent sacs. The short outside pair are separated by a small gap."""
    spines = (
        (
            Vec(0.897, 0.382),
            Vec(0.835, 0.263),
            Vec(0.790, 0.140),
            Vec(0.766, 0.016),
            Vec(0.746, -0.092),
            Vec(0.712, -0.246),
            Vec(0.769, -0.349),
        ),
        (
            Vec(0.620, 0.932),
            Vec(0.658, 0.705),
            Vec(0.565, 0.487),
            Vec(0.472, 0.267),
            Vec(0.395, 0.084),
            Vec(0.318, -0.097),
            Vec(0.316, -0.284),
            Vec(0.315, -0.394),
            Vec(0.350, -0.651),
            Vec(0.552, -0.749),
        ),
        (
            Vec(0.150, 0.720),
            Vec(0.169, 0.624),
            Vec(0.134, 0.547),
            Vec(0.088, 0.447),
            Vec(-0.010, 0.230),
            Vec(-0.098, 0.036),
            Vec(-0.095, -0.191),
            Vec(-0.09, -0.494),
            Vec(-0.007, -0.715),
            Vec(0.181, -0.932),
        ),
        (
            Vec(-0.311, 0.388),
            Vec(-0.308, 0.206),
            Vec(-0.458, 0.001),
            Vec(-0.486, -0.181),
            Vec(-0.515, -0.372),
            Vec(-0.494, -0.564),
            Vec(-0.415, -0.749),
        ),
        (
            Vec(-0.857, -0.363),
            Vec(-0.830, -0.403),
            Vec(-0.833, -0.452),
            Vec(-0.836, -0.499),
            Vec(-0.840, -0.565),
            Vec(-0.843, -0.628),
            Vec(-0.777, -0.673),
        ),
        (
            Vec(-0.885, -0.044),
            Vec(-0.921, 0.066),
            Vec(-0.876, 0.182),
            Vec(-0.745, 0.316),
            Vec(-0.686, 0.377),
            Vec(-0.575, 0.459),
            Vec(-0.562, 0.508),
        ),
    )
    return tuple(Contour((_sac(axes, 0.1035, 0.0683, spine),)) for spine in spines)


def _reticulum(axes: Axes) -> tuple[Contour, ...]:
    """Five rotated copies of a curved sac, each carrying six small bodies."""
    rx, ry = 0.1778, 0.0566
    spine = (
        Vec(-0.048, 0.199),
        Vec(-0.174, 0.326),
        Vec(-0.004, 0.459),
        Vec(0.083, 0.584),
        Vec(0.170, 0.709),
        Vec(0.240, 0.846),
        Vec(0.520, 0.944),
    )
    large = (
        (0.666, 0.880),
        (0.510, 0.764),
        (0.403, 0.646),
        (0.304, 0.548),
        (0.193, 0.415),
        (0.153, 0.295),
    )
    small = (
        (0.637, 0.868),
        (0.467, 0.761),
        (0.368, 0.656),
        (0.284, 0.542),
        (0.199, 0.400),
        (0.132, 0.256),
    )
    layers: list[Contour] = []
    for x, y, angle, small_side in (
        (-0.048, 0.199, 0, False),
        (0.355, -0.676, 28.36, True),
        (-0.745, -0.062, 5.43, False),
        (0.214, -0.944, 35.21, True),
        (0.419, -0.244, 5.43, False),
    ):
        angle = radians(angle)
        u = axes.major * cos(angle) + axes.minor * (sin(angle) * ry / rx)
        v = axes.minor * cos(angle) - axes.major * (sin(angle) * rx / ry)
        frames = Axes(axes.point(x, y) - u * spine[0].x - v * spine[0].y, u, v)
        layers.append(Contour((_sac(frames, rx, ry, spine),)))
        dots: list[Path] = []
        for j, (a, b) in enumerate(small if small_side else large):
            r = 0.0604 if small_side or j >= 3 else 0.0724
            dots.append(ellipse(frames.point(a, b), axes.major * r, axes.minor * (r * ry / rx)))
        layers.append(Contour(tuple(dots)))
    return tuple(layers)


def _mitochondrion(axes: Axes, *, filled: bool) -> tuple[Contour, ...]:
    """Two nested silhouettes. The lighter inner membrane is one closed ribbon."""
    p = axes.point
    shell = p(-0.995, 0.166)
    body = Path(
        shell,
        (
            Cubic(p(-1.032, -0.327), p(-0.872, -1.01), p(0.028, -1)),
            Cubic(p(0.869, -0.991), p(0.988, -0.437), p(1, 0.086)),
            Cubic(p(1.006, 0.347), p(0.854, 1), p(0.017, 1)),
            Cubic(p(-0.944, 1), shell, shell),
        ),
        closed=True,
    )
    # Adjacent folds have different lengths and lean, and narrow at their
    # tips. Travel around the outer edge and back along the inner edge.
    start = p(-0.812, 0.231)
    folds = Path(
        start,
        (
            Cubic(p(-0.878, 0.221), p(-0.875, -0.036), p(-0.823, -0.228)),
            Cubic(p(-0.773, -0.414), p(-0.76, -0.523), p(-0.875, -0.272)),
            Cubic(p(-0.93, -0.168), p(-0.964, 0.093), p(-0.912, 0.264)),
            Cubic(p(-0.884, 0.389), p(-0.823, 0.426), p(-0.739, 0.391)),
            Cubic(p(-0.638, 0.349), p(-0.621, 0), p(-0.618, -0.201)),
            Cubic(p(-0.615, -0.428), p(-0.467, -0.467), p(-0.528, -0.146)),
            Cubic(p(-0.557, 0.034), p(-0.591, 0.283), p(-0.512, 0.568)),
            Cubic(p(-0.442, 0.825), p(-0.329, 0.929), p(-0.199, 0.784)),
            Cubic(p(-0.027, 0.603), p(-0.285, -0.181), p(-0.246, -0.46)),
            Cubic(p(-0.209, -0.726), p(-0.063, -0.666), p(-0.038, -0.515)),
            Cubic(p(-0.009, -0.344), p(-0.065, 0.28), p(-0.037, 0.508)),
            Cubic(p(0.015, 0.859), p(0.136, 0.91), p(0.27, 0.789)),
            Cubic(p(0.405, 0.668), p(0.342, -0.178), p(0.337, -0.286)),
            Cubic(p(0.33, -0.424), p(0.407, -0.424), p(0.432, -0.315)),
            Cubic(p(0.495, -0.042), p(0.407, 0.448), p(0.467, 0.578)),
            Cubic(p(0.574, 0.812), p(0.704, 0.549), p(0.712, 0.368)),
            Cubic(p(0.718, 0.2), p(0.688, -0.034), p(0.683, -0.205)),
            Cubic(p(0.678, -0.374), p(0.713, -0.423), p(0.768, -0.22)),
            Cubic(p(0.822, -0.026), p(0.767, 0.426), p(0.836, 0.386)),
            Cubic(p(0.909, 0.343), p(0.925, 0.133), p(0.906, -0.063)),
            Cubic(p(0.87, -0.337), p(0.849, -0.405), p(0.789, -0.533)),
            Cubic(p(0.722, -0.676), p(0.573, -0.658), p(0.585, -0.339)),
            Cubic(p(0.599, -0.035), p(0.62, 0.249), p(0.608, 0.369)),
            Cubic(p(0.595, 0.498), p(0.538, 0.506), p(0.531, 0.334)),
            Cubic(p(0.526, 0.216), p(0.553, -0.357), p(0.472, -0.596)),
            Cubic(p(0.39, -0.836), p(0.265, -0.779), p(0.232, -0.505)),
            Cubic(p(0.201, -0.247), p(0.298, 0.361), p(0.228, 0.495)),
            Cubic(p(0.166, 0.613), p(0.053, 0.529), p(0.081, 0.244)),
            Cubic(p(0.101, -0.028), p(0.145, -0.344), p(0.074, -0.638)),
            Cubic(p(-0.04, -1.023), p(-0.297, -0.863), p(-0.351, -0.644)),
            Cubic(p(-0.447, -0.255), p(-0.241, 0.362), p(-0.288, 0.515)),
            Cubic(p(-0.345, 0.7), p(-0.538, 0.435), p(-0.461, -0.015)),
            Cubic(p(-0.433, -0.237), p(-0.416, -0.538), p(-0.486, -0.603)),
            Cubic(p(-0.553, -0.659), p(-0.589, -0.655), p(-0.641, -0.508)),
            Cubic(p(-0.693, -0.361), p(-0.664, -0.138), p(-0.701, 0.023)),
            Cubic(p(-0.756, 0.231), start, start),
        ),
        closed=True,
    )
    return Contour((body,)), Contour((folds,), filled=filled, tint=150)


def _g_protein(kind: BioShapeType, axes: Axes) -> Path:
    """The two upright subunits meet the gamma subunit along its curved top."""
    p = axes.point
    if kind == BioShapeType.G_PROTEIN_GAMMA:
        start = p(0, -1)
        return Path(
            start,
            (
                Cubic(p(0.5, -1), p(0.5, -1), p(1, -1 / 3)),
                Cubic(p(0.5, 1), p(0.5, 1), p(0, 1)),
                Cubic(p(-0.5, 1), p(-0.5, 1), p(-1, -1 / 3)),
                Cubic(p(-0.5, -1), p(-0.5, -1), start),
            ),
            closed=True,
        )
    side = 1 if kind == BioShapeType.G_PROTEIN_ALPHA else -1
    # The lower cubic reaches its maximum at t=1/3, between its anchors.
    edge = 7 / 11
    start = p(-side, edge)
    return Path(
        start,
        (
            p(-side, -1),
            Cubic(p(0, -1), p(side, -2 / 11), p(side, edge)),
            Cubic(p(side, 16 / 11), p(0, edge), start),
        ),
        closed=True,
    )


def _channel(axes: Axes, side: int) -> Path:
    """A straight pore with a wider lower chamber and a narrow upper lip."""
    p = axes.point
    lip = p(side * 3 / 8, -1)
    return Path(
        lip,
        (
            Cubic(lip, p(side / 4, -0.5), p(side / 4, 0)),
            Cubic(p(side / 4, 0.5), p(side / 2, 1), p(side * 0.75, 1)),
            Cubic(p(side * 0.875, 1), p(side, 0.5), p(side, 0)),
            Cubic(p(side, -0.25), p(side * 0.75, -0.5), p(side / 2, -0.5)),
            Cubic(p(side / 2, -0.75), p(side * 7 / 16, -1), lip),
        ),
        closed=True,
    )


def _antibody(axes: Axes, side: int) -> tuple[Path, Path]:
    """Give each arm its own long and short chain with rounded ends."""

    def p(x: float, y: float) -> Vec:
        return axes.point(x * side, y)

    root = p(0.098, -0.28)
    long = Path(
        root,
        (
            Cubic(root, p(0.096, -0.506), p(0.21, -0.593)),
            Cubic(p(0.324, -0.68), p(0.663, -0.92), p(0.743, -0.974)),
            Cubic(p(0.851, -1.047), p(0.918, -0.952), p(0.804, -0.876)),
            Cubic(p(0.724, -0.823), p(0.394, -0.583), p(0.312, -0.502)),
            Cubic(p(0.232, -0.424), p(0.226, -0.29), p(0.226, -0.108)),
            Cubic(p(0.226, 0.074), p(0.237, 0.709), p(0.237, 0.874)),
            Cubic(p(0.237, 1.038), p(0.107, 1.044), p(0.097, 0.879)),
            Cubic(p(0.087, 0.714), p(0.098, 0.856), p(0.098, 0.709)),
        ),
        closed=True,
    )
    end = p(0.444, -0.453)
    short = Path(
        end,
        (
            Cubic(p(0.545, -0.54), p(0.762, -0.705), p(0.869, -0.774)),
            Cubic(p(1.006, -0.864), p(1.052, -0.781), p(0.927, -0.681)),
            Cubic(p(0.837, -0.609), p(0.596, -0.424), p(0.505, -0.355)),
            Cubic(p(0.414, -0.285), p(0.343, -0.366), end),
        ),
        closed=True,
    )
    return long, short


def _ribosome(axes: Axes, *, large: bool) -> Path:
    p = axes.point
    curves: tuple[Cubic, ...]
    if large:
        start = p(-0.881, 0.779)
        curves = (
            Cubic(p(-1.664, -1.545), p(1.70, -1.631), p(0.866, 0.749)),
            Cubic(p(0.578, 1.424), p(0.45, 0.33), p(0.128, 0.866)),
            Cubic(p(-0.161, 1.345), p(-0.218, 0.35), p(-0.531, 0.829)),
            Cubic(p(-0.793, 1.232), start, start),
        )
    else:
        start = p(-0.996, -0.405)
        curves = (
            Cubic(p(-1.027, -1.139), p(-0.9, 0.047), p(-0.647, -0.595)),
            Cubic(p(-0.387, -1.254), p(-0.344, -0.991), p(-0.176, -0.639)),
            Cubic(p(-0.016, -0.303), p(0.016, -0.312), p(0.165, -0.648)),
            Cubic(p(0.313, -0.98), p(0.322, -1.205), p(0.647, -0.577)),
            Cubic(p(0.914, -0.059), p(1.038, -1.36), p(0.99, -0.453)),
            Cubic(p(0.949, 0.317), p(0.828, 0.625), p(0.462, 0.844)),
            Cubic(p(0.099, 1.06), p(-0.198, 1.052), p(-0.473, 0.821)),
            Cubic(p(-0.731, 0.606), p(-0.963, 0.367), start),
        )
    return Path(start, curves, closed=True)


def organelle(kind: BioShapeType, axes: Axes, *, filled: bool) -> tuple[Contour, ...]:
    p = axes.point

    if kind == BioShapeType.CLOUD:
        # Unequal lobes meet at cusps. A smooth interpolation through a
        # radial array of points rounds those cusps into waves.
        start = p(-1, 0.032)
        cloud = Path(
            start,
            (
                Cubic(p(-0.994, 0.329), p(-0.795, 0.50), p(-0.622, 0.509)),
                Cubic(p(-0.445, 0.519), p(-0.36, 0.417), p(-0.36, 0.417)),
                Cubic(p(-0.36, 0.417), p(-0.388, 0.991), p(-0.038, 1)),
                Cubic(p(0.294, 1.009), p(0.286, 0.588), p(0.314, 0.588)),
                Cubic(p(0.314, 0.588), p(0.337, 0.768), p(0.551, 0.759)),
                Cubic(p(0.878, 0.745), p(0.775, 0.176), p(0.775, 0.176)),
                Cubic(p(0.775, 0.176), p(1, -0.028), p(1, -0.356)),
                Cubic(p(1, -0.685), p(0.767, -0.948), p(0.61, -0.954)),
                Cubic(p(0.377, -0.963), p(0.218, -0.727), p(0.218, -0.727)),
                Cubic(p(0.218, -0.727), p(0.155, -1), p(0.024, -1)),
                Cubic(p(-0.107, -1), p(-0.178, -0.764), p(-0.178, -0.764)),
                Cubic(p(-0.178, -0.764), p(-0.257, -0.94), p(-0.471, -0.94)),
                Cubic(p(-0.758, -0.94), p(-0.744, -0.454), p(-0.744, -0.454)),
                Cubic(p(-0.744, -0.454), p(-1.003, -0.264), start),
            ),
            closed=True,
        )
        return (Contour((cloud,)),)
    if kind == BioShapeType.MITOCHONDRION:
        return _mitochondrion(axes, filled=filled)
    if kind in (BioShapeType.RIBOSOME_A, BioShapeType.RIBOSOME_B):
        return (Contour((_ribosome(axes, large=kind == BioShapeType.RIBOSOME_A),)),)
    if kind in (
        BioShapeType.G_PROTEIN_ALPHA,
        BioShapeType.G_PROTEIN_BETA,
        BioShapeType.G_PROTEIN_GAMMA,
    ):
        return (Contour((_g_protein(kind, axes),)),)
    if kind == BioShapeType.ION_CHANNEL:
        return (Contour((_channel(axes, 1), _channel(axes, -1))),)
    if kind == BioShapeType.IMMUNOGLOBULIN:
        return (Contour(_antibody(axes, 1) + _antibody(axes, -1)),)
    if kind == BioShapeType.ENDOPLASMIC_RETICULUM:
        return _reticulum(axes)
    if kind == BioShapeType.GOLGI:
        return _golgi(axes)
    return ()
