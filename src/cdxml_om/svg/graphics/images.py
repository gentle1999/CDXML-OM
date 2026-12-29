"""Keep embedded PNG and JPEG data inside a standalone SVG without opening any links."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from math import ceil, floor

from lxml import etree

from cdxml_om._generated.models import EmbeddedObject
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.page import Image
from cdxml_om.geometry.primitives import grid_units, number

from .._canvas import Canvas
from .._xml import child, group, rotate

_PNG_HEADER = bytes.fromhex("89504e470d0a1a0a0000000d49484452")
_PNG_END = bytes.fromhex("0000000049454e44ae426082")
_PIXEL = 72 / 300


@dataclass(frozen=True, slots=True)
class _BitmapPlacement:
    element: etree.Element
    box: BoundingBox

    def apply(self, left: float, top: float) -> None:
        # ChemDraw covers whole columns, but starts on the first scanline
        # below the top edge. Rounding width and height separately drifts
        # by a pixel at the opposite edge, especially on small icons.
        x = floor(grid_units(self.box.left - left, _PIXEL))
        y = floor(grid_units(self.box.top - top, _PIXEL)) + 1
        right = ceil(grid_units(self.box.right - left, _PIXEL))
        bottom = ceil(grid_units(self.box.bottom - top, _PIXEL))
        if right <= x or bottom <= y:
            return
        self.element.set("x", number(left + x * _PIXEL))
        self.element.set("y", number(top + y * _PIXEL))
        self.element.set("width", number((right - x) * _PIXEL))
        self.element.set("height", number((bottom - y) * _PIXEL))


def paint_image(canvas: Canvas, obj: EmbeddedObject, image: Image) -> None:
    payload = obj.png
    mime = "png"
    if payload:
        if not payload.startswith(_PNG_HEADER) or not payload.endswith(_PNG_END):
            canvas.style.issue(obj, "unrecognized embedded PNG")
            return
    elif hex_data := obj.jpeg:
        try:
            payload = bytes.fromhex(hex_data)
        except ValueError:
            canvas.style.issue(obj, "unrecognized embedded JPEG")
            return
        mime = "jpeg"
        if not payload.startswith(b"\xff\xd8\xff") or not payload.endswith(b"\xff\xd9"):
            canvas.style.issue(obj, "unrecognized embedded JPEG")
            return
    else:
        canvas.style.issue(obj, "expected embedded PNG data and bounds")
        return
    box = image.placement
    uri = f"data:image/{mime};base64," + base64.b64encode(payload).decode("ascii")
    item = group(obj)
    rotate(item, image.degrees, image.center)
    element = child(
        item,
        "image",
        x=box.left,
        y=box.top,
        width=box.right - box.left,
        height=box.bottom - box.top,
        preserveAspectRatio="none",
        href=uri,
    )
    if canvas.export_dpi == 300 and not image.degrees and box.right > box.left:
        canvas.raster_placements.append(_BitmapPlacement(element, box))
    canvas.paint(item, image.frame, obj.z, alpha=obj.alpha)
