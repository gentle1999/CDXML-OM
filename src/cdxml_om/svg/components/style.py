"""Fill the regions of diagrams using the document pen and fade amount."""

from __future__ import annotations

from cdxml_om._generated.enums import FillType
from cdxml_om.core.errors import CodecError


def diagram_fill(color: str, fade: float | None, fill: FillType | None) -> str:
    """ChemDraw mixes the pen with white for faded regions, even for FillType=None."""
    amount = 300 if fade is None else fade
    if not 0 <= amount <= 1000:
        raise CodecError("FadePercent is outside 0 to 1000")
    if amount == 1000:
        return color if fill == FillType.SOLID else "none"
    # The integral quantity is the ink removed from white, channel by
    # channel. Rounding the mixed value makes light panels one shade darker.
    channels = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{255 - int((255 - v) * amount / 1000):02x}" for v in channels)
