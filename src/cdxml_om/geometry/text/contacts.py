"""Approximate the contact edges of saved Arial atom labels in page space.

These small envelopes describe where bonds stop. Text itself stays editable
and is painted by the SVG text engine.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from math import copysign, cos, radians, sin, tau

from cdxml_om._generated.enums import Justification
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.text.styles import arial_advance

from .runs import Span

Contour = tuple[Vec, ...]
Profile = tuple[tuple[int, int], ...]


def rect_profile(left: int, right: int, bottom: int = 4, top: int = 704) -> Profile:
    return ((left, bottom), (left, top), (right, top), (right, bottom))


def round_profile(
    left: int, right: int, bottom: int, top: int, *, upper: float = 1, lower: float = 1
) -> Profile:
    """Round letters have overshoots beyond the flat cap and baseline."""
    x = (left + right) / 2
    y = (top + bottom) / 2
    points: list[tuple[int, int]] = []
    for i in range(24):
        dx, dy = cos(i * tau / 24), sin(i * tau / 24)
        power = upper if dy > 0 else lower
        u = copysign(abs(dx) ** power, dx)
        v = copysign(abs(dy) ** power, dy)
        points.append((round(x + (right - x) * u), round(y + (top - y) * v)))
    return tuple(points)


# Approximate contact profiles from horizontal, vertical and oblique bonds.
# Coordinates are thousandths of an em above the baseline. Separate stems
# and bars leave the unprinted corner of an F, T or L open to oblique bonds.
_NORMAL: dict[str, tuple[Profile, ...]] = {
    "1": (
        (
            (113, 430),
            (113, 533),
            (208, 601),
            (285, 718),
            (353, 718),
            (353, 4),
            (263, 4),
            (263, 565),
        ),
    ),
    "3": (round_profile(36, 516, -8, 717),),
    "A": (((4, 4), (276, 704), (375, 704), (660, 4)),),
    "B": (
        (
            (75, 4),
            (75, 704),
            (372, 704),
            (510, 665),
            (570, 550),
            (535, 390),
            (610, 230),
            (580, 98),
            (465, 4),
        ),
    ),
    "C": (round_profile(55, 680, -8, 717),),
    "D": (rect_profile(80, 340), round_profile(78, 662, 4, 704)),
    "E": (
        rect_profile(80, 172),
        rect_profile(80, 604, 620),
        rect_profile(80, 565, 324, 405),
        rect_profile(80, 610, 4, 86),
    ),
    "F": (rect_profile(85, 178), rect_profile(85, 562, 620), rect_profile(85, 522, 320, 405)),
    "H": (rect_profile(85, 640),),
    "K": (
        rect_profile(75, 165),
        ((155, 340), (490, 704), (647, 704), (315, 375), (663, 4), (515, 4), (155, 288)),
    ),
    "L": (rect_profile(76, 167), rect_profile(76, 520, 4, 86)),
    "M": (rect_profile(76, 756),),
    "N": (rect_profile(80, 640),),
    # The measured diagonal radii of an O exceed the ellipse by about
    # 2% above its center and 5% below. Keep its four axial contacts fixed.
    "O": (round_profile(50, 730, -8, 717, upper=0.94, lower=0.86),),
    "P": (rect_profile(80, 170), round_profile(85, 620, 303, 704)),
    "S": (round_profile(46, 621, -8, 717),),
    "T": (rect_profile(25, 590, 622), rect_profile(262, 355)),
    "X": (((10, 4), (275, 365), (34, 704), (635, 704), (390, 365), (650, 4)),),
    "Y": (rect_profile(6, 660),),
    "e": (round_profile(40, 511, -8, 526), rect_profile(337, 481, 60, 165)),
    "h": (rect_profile(68, 155), rect_profile(68, 487, 4, 317), round_profile(65, 487, 91, 526)),
    "i": (rect_profile(68, 152),),
    "r": (rect_profile(67, 151, 4, 516), round_profile(103, 343, 380, 527)),
    "t": (
        rect_profile(77, 161, 0, 700),
        rect_profile(19, 258, 440, 515),
        rect_profile(104, 267, -4, 84),
    ),
    "u": (
        rect_profile(66, 484, 205, 516),
        round_profile(66, 484, -8, 397),
        rect_profile(400, 484, 4, 516),
    ),
    "[": (rect_profile(70, 258, -198, 702),),
    "]": (rect_profile(20, 208, -198, 702),),
    ",": (rect_profile(95, 180, -130, 92),),
    " ": (),
}
_HEAVY = {
    "L": (rect_profile(80, 218, 4, 699), rect_profile(80, 580, 4, 122)),
    "i": (rect_profile(75, 205),),
    "•": (round_profile(64, 404, 171, 512),),
}
_SLANTED = {
    "t": (((60, -10), (68, 100), (188, 650), (284, 696), (161, 100), (234, 85), (217, -10)),),
    "i": (((34, 4), (181, 708), (265, 708), (118, 4)),),
}


# A painter may replace the profile of a particular glyph without touching
# the vector contact or changing any text placement.
ProfileOverride = Callable[[str, int, tuple[Profile, ...]], tuple[Profile, ...]]


def contours(
    row: Sequence[Span],
    box: BoundingBox,
    baseline: float,
    *,
    anchor: Justification,
    offsets: tuple[float, ...] = (),
    override: ProfileOverride | None = None,
) -> tuple[Contour, ...]:
    """Place the contact edges of a row whose text anchor is known."""
    # An isolated boron and a terminal lowered hydrogen count have more
    # precise tangents in LabelInk, including the two different bowls of B.
    if not row or (len(row) == 1 and row[0].text == "B") or row[-1].face & 32:
        return ()
    shapes: list[Contour] = []
    x = box.left
    for span in row:
        if span.font != "Arial" or span.face & ~99:
            return ()
        shapes_by_char = _HEAVY if span.face & 1 else _SLANTED if span.face & 2 else _NORMAL
        em = span.em
        y = baseline + (-0.3925 * span.size if span.face & 64 else span.shift)
        for index, char in enumerate(span.text):
            if char not in shapes_by_char:
                return ()
            shapes_for_char = shapes_by_char[char]
            if override:
                shapes_for_char = override(char, span.face, shapes_for_char)
            # The saved box still measures the sum of unkerned advances.
            # Shift the actual ink without changing the width check below.
            start = x + offsets[index] if offsets else x
            for shape in shapes_for_char:
                shapes.append(
                    tuple(Vec(start + dx * em / 1000, y - dy * em / 1000) for dx, dy in shape)
                )
            x += arial_advance(char, em, bold=bool(span.face & 1))
    # Changing a face can leave a stale width. With a start anchor the
    # first glyph is still fixed and the current advances place the rest.
    if anchor is not Justification.LEFT and abs(x - box.right) > 0.05 * row[0].size:
        return ()
    return tuple(shapes)


def contact_distance(
    contours: tuple[Contour, ...], point: Vec, along: Vec, margin: float, width: float
) -> float:
    """Project just the part of each letter within reach of the stroke."""
    # The native near-axis case projects the facing edge of the whole
    # label. It switches to the strip intersection at ten degrees.
    if min(abs(along.x), abs(along.y)) < sin(radians(10)):
        axis = Vec(along.x, 0) if abs(along.x) > abs(along.y) else Vec(0, along.y)
        return max(0.0, max((p - point).dot(axis) for c in contours for p in c) + margin)
    band = margin + width / 2
    farthest = -margin
    for contour in contours:
        prev = contour[-1] - point
        x0, y0 = along.dot(prev), along.cross(prev)
        for vertex in contour:
            v = vertex - point
            x, y = along.dot(v), along.cross(v)
            if abs(y) <= band:
                farthest = max(farthest, x)
            for edge in (-band, band):
                if (y0 < edge < y) or (y < edge < y0):
                    farthest = max(farthest, x0 + (x - x0) * (edge - y0) / (y - y0))
            x0, y0 = x, y
    return farthest + margin
