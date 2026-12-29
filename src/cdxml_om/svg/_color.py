"""Optional conversion of Mac Generic RGB document paints to SVG sRGB."""

from __future__ import annotations

from functools import lru_cache
from math import ceil

from lxml import etree

from cdxml_om._generated.models import Bond, Node
from cdxml_om.geometry.coordinates.bindings import XYZ
from cdxml_om.geometry.page import PagePlan


class DepthColors:
    """ChemDraw perspective lightens the foreground according to spatial z."""

    def __init__(self, plan: PagePlan) -> None:
        # A single range for the sheet, including the drawing plane and
        # unshaded atoms. The integer Z stacking order is unrelated.
        self.depths = {n: p.z for n in plan.graph.points if (p := plan.style.coords.get(n, XYZ))}
        self.low = min(0.0, min(self.depths.values(), default=0.0))
        self.span = max(0.0, max(self.depths.values(), default=0.0)) - self.low

    def paint(self, item: etree.Element, source: Node | Bond) -> None:
        if not self.span:
            return
        if isinstance(source, Bond):
            z = (self.depths.get(source.begin, 0.0) + self.depths.get(source.end, 0.0)) / 2
        else:
            z = self.depths.get(source, 0.0)
        # Quantize to whole percentages, from full ink to 75% white.
        percent = ceil(75 * ((z - self.low) / self.span) - 0.5)
        for part in item.iter():
            for attr in ("stroke", "fill"):
                color = part.get(attr)
                if color and color.startswith("#") and len(color) == 7:
                    values = (int(color[i : i + 2], 16) for i in (1, 3, 5))
                    tint = "".join(f"{v + ceil((255 - v) * percent / 100):02x}" for v in values)
                    part.set(attr, "#" + tint)


# Linear Generic RGB -> linear sRGB. Derived by multiplying the inverse
# sRGB D50 colourant matrix by the Generic RGB D50 colourant matrix.
_TO_SRGB = (
    (1.02525212, -0.02656177, 0.00130063),
    (0.01940787, 0.94804288, 0.03259330),
    (-0.00176292, -0.00143645, 1.00321492),
)


def _encode(linear: float) -> str:
    value = min(1.0, max(0.0, linear))
    srgb = 12.92 * value if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055
    return f"{round(255 * srgb):02x}"


@lru_cache(maxsize=1024)
def _mac_paint(color: str) -> str:
    # The Mac Generic RGB profile stores gamma 1.8 in unsigned 8.8 format.
    r, g, b = ((int(color[i : i + 2], 16) / 255) ** (461 / 256) for i in (1, 3, 5))
    return "#" + "".join(_encode(x * r + y * g + z * b) for x, y, z in _TO_SRGB)


def convert_mac_colors(svg: etree.Element) -> None:
    """Convert final paints after mixing tints. Keep IDs, images and data untouched."""
    for node in svg.iter():
        for attribute in ("fill", "stroke", "stop-color"):
            value = node.get(attribute)
            if value and value.startswith("#") and len(value) == 7:
                node.set(attribute, _mac_paint(value))
