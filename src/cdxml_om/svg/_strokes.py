"""Linear ink shared by bonds, graphics and arrows."""

from __future__ import annotations

from dataclasses import dataclass
from math import cos, pi, sin

from lxml import etree

from cdxml_om._generated.enums import ArrowheadType
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.graphics.heads import Head
from cdxml_om.geometry.primitives import number
from cdxml_om.geometry.structure.patterns import UNITS_PER_POINT, fixed

from ._xml import child, path, path_data


def _pixel_step(points: float, scale: float) -> float:
    # Whole-pixel viewport dimensions slightly perturb the effective density.
    # Recover whole dots per inch for rounding, then place the interval with
    # the actual SVG scale. Native half pixels round up after 16.16 truncation.
    density = round(72 * scale)
    pixels = int(fixed(points) * density / (72 * UNITS_PER_POINT) + 0.5)
    return max(1, pixels) / scale


def bond_dashes(length: float, spacing: float) -> str:
    """Space equal dashes and gaps between two inked ends of a clipped bond."""
    # ChemDraw adds a gap for each 2.6 (13/5) HashSpacing units of visible length.
    # On a ring the inset stroke can therefore have fewer dashes than its mate.
    gaps = 5 * fixed(length) // (13 * fixed(max(0.1, spacing)))
    dash = number(length / (2 * gaps + 1))
    return f"{dash} {dash}"


@dataclass(frozen=True, slots=True)
class GraphicOutline:
    """Measured ink, optionally with a pen rounded on the native pixel grid."""

    ink: BoundingBox
    stroke: etree.Element | None = None
    width: float = 0
    rounded: bool = False

    def apply(self, dpi: int) -> None:
        if self.stroke is not None:
            self.apply_pen(_pixel_step(self.width, dpi / 72), dpi)

    def apply_pen(self, width: float, dpi: int) -> None:
        assert self.stroke is not None
        self.stroke.set("stroke-width", number(width))


@dataclass(frozen=True, slots=True)
class FixedDashes:
    """Repeated strokes whose pitch can depend on the final pixel grid."""

    element: etree.Element
    step: float
    cap_width: float = 0
    corner_radius: float = 0
    under_head: bool = False

    def apply(self, scale: float | None) -> None:
        step = max(0.1, self.step)
        diameter = self.cap_width
        if scale is not None:
            # ChemDraw rounds one on/off interval in pixels before repeating it.
            step = _pixel_step(step, scale)
            if diameter:
                diameter = _pixel_step(diameter, scale)
            if self.under_head:
                # A dashed equilibrium shaft starts one pixel inside the head.
                self.element.set("stroke-dashoffset", number(1 / scale))
            elif self.corner_radius:
                # The raster stroke begins one flattened segment before the
                # tangent. Subdivide until the sagitta is below 1/6 pixel.
                angle = pi / 2
                while self.corner_radius * scale * (1 - cos(angle / 2)) > 1 / 6:
                    angle /= 2
                self.element.set("stroke-dashoffset", number(self.corner_radius * angle))
                self._leading_segment(angle, step)
        # Two round caps add a full stroke width to each inked interval.
        ink = max(0, step - self.cap_width)
        gap = step + max(step, diameter) - ink
        self.element.set("stroke-dasharray", f"{number(ink)} {number(gap)}")

    def _leading_segment(self, angle: float, step: float) -> None:
        # An SVG rect starts at the tangent. The offset above advances the
        # pattern but cannot draw the part of the first dash *before* it.
        # Complete that segment in the same local frame as the rectangle.
        rect = self.element
        item = rect.getparent()
        assert item is not None
        r = self.corner_radius
        child(
            item,
            "line",
            x1=r * (1 - sin(angle)),
            y1=r * (1 - cos(angle)),
            x2=r,
            y2=0,
            transform=rect.get("transform"),
            stroke=rect.get("stroke"),
            stroke_width=rect.get("stroke-width"),
            stroke_dasharray=f"{number(step)} {number(step)}" if step < r * angle else None,
        )


def paint_head(
    item: etree.Element,
    head: Head,
    color: str,
    width: float,
    *,
    full_heads: list[etree.Element] | None = None,
) -> None:
    d = path_data(head.outline)
    if head.kind is ArrowheadType.ANGLE:
        path(item, d, color, width)
    elif head.kind is ArrowheadType.HOLLOW:
        path(item, d, color, width, fill="#ffffff")
    elif head.curved:
        shape = path(item, d, color, 0, fill=color)
        if full_heads is not None:
            # A miter would extend the one-pixel outline beyond the tip.
            shape.set("stroke-linejoin", "round")
            full_heads.append(shape)
    else:
        path(item, d, "none", 0, fill=color)
