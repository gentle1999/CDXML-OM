"""Small endpoint corrections used exclusively when painting to a fixed pixel grid."""

from __future__ import annotations

from dataclasses import replace

from cdxml_om.geometry.primitives import Vec, clearance
from cdxml_om.geometry.structure.strokes import Contact, Pen
from cdxml_om.geometry.text.contacts import Profile, rect_profile, round_profile
from cdxml_om.geometry.text.ink import LabelInk


def _adjust_profile(char: str, face: int, shapes: tuple[Profile, ...]) -> tuple[Profile, ...]:
    # Raster exports place the foot of K below the baseline and the
    # crossbar of an italic t slightly above its slanted stem.
    if char == "K" and not (face & 3):
        return rect_profile(75, 165, -10), shapes[1]
    if char == "t" and face & 3 == 2:
        return *shapes, rect_profile(45, 300, 430, 515), round_profile(105, 215, -95, 90)
    return shapes


def raster_contact(end: Contact, pen: Pen) -> Vec:
    """Keep the physical frame and the original contact of each track unchanged."""
    u = end.along
    if end.joined:
        # Close antialiasing seams. Overdraw at most half a pixel at
        # 600 dpi along either axis and remain within the pen.
        extra = min(pen.width / 18, 0.06 / max(abs(u.x), abs(u.y)))
        return end.project(end.offset - extra)
    label = end.label
    if not label or not label.contours or not label.glyphs:
        return end.point
    glyphs = label.glyphs
    distance = end.offset
    if any("K" in span.text or "t" in span.text for span in glyphs.spans):
        adjusted = replace(label, contours=glyphs.profiles(_adjust_profile))
        distance = adjusted.distance(end.origin, u, end.gap, end.width)
    if label.subscript is None and (u.x == 0 or u.y == 0):
        # A fractional cap overshoot can shift every bar of a hashed wedge.
        flat = clearance(end.origin, u, LabelInk.estimate(glyphs.box).box, end.gap)
        if abs(flat - distance) <= 0.1:
            distance = flat
    return end.project(distance)
