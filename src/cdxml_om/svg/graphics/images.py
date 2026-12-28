"""Keep an existing CDXML PNG inside a standalone SVG without opening any links."""

from __future__ import annotations

import base64

from cdxml_om._generated.models import EmbeddedObject
from cdxml_om.geometry.page import Image

from .._canvas import Canvas
from .._xml import child, group, rotate

_PNG_HEADER = bytes.fromhex("89504e470d0a1a0a0000000d49484452")
_PNG_END = bytes.fromhex("0000000049454e44ae426082")


def paint_image(canvas: Canvas, obj: EmbeddedObject, image: Image) -> None:
    payload = obj.png
    if not payload:
        canvas.style.issue(obj, "expected embedded PNG data and bounds")
        return
    if not payload.startswith(_PNG_HEADER) or not payload.endswith(_PNG_END):
        canvas.style.issue(obj, "unrecognized embedded PNG")
        return
    box = image.placement
    uri = "data:image/png;base64," + base64.b64encode(payload).decode("ascii")
    item = group(obj)
    rotate(item, image.degrees, image.center)
    child(
        item,
        "image",
        x=box.left,
        y=box.top,
        width=box.right - box.left,
        height=box.bottom - box.top,
        preserveAspectRatio="none",
        href=uri,
    )
    canvas.paint(item, image.frame, obj.z, alpha=obj.alpha)
