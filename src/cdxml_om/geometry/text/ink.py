"""Bounds and corner tangents for stopping bonds next to atom labels."""

from __future__ import annotations

from dataclasses import dataclass, replace

from cdxml_om._generated.enums import Justification
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.primitives import Vec, clearance, expand
from cdxml_om.geometry.text.styles import arial_advance

from .contacts import Contour, ProfileOverride, contact_distance, contours
from .runs import Span


@dataclass(frozen=True, slots=True)
class GlyphRun:
    spans: tuple[Span, ...]
    box: BoundingBox
    baseline: float
    anchor: Justification

    def profiles(self, override: ProfileOverride | None = None) -> tuple[Contour, ...]:
        return contours(self.spans, self.box, self.baseline, anchor=self.anchor, override=override)


@dataclass(frozen=True, slots=True)
class LabelInk:
    box: BoundingBox
    # Upper and lower corners can meet the bond at different tangents.
    right_radii: tuple[float, float] | None = None
    # A lowered suffix only occupies the part to the right of this corner.
    subscript: Vec | None = None
    left_radii: tuple[float, float] | None = None
    right_top: float | None = None
    contours: tuple[Contour, ...] = ()
    glyphs: GlyphRun | None = None
    # For a native isotopic formula the attachment is the element itself.
    # Keep its extent separate from the full saved prefix and suffix.
    attachment: BoundingBox | None = None

    @classmethod
    def estimate(cls, box: BoundingBox, *, upright_b: bool = False) -> LabelInk:
        """Remove side bearings once from a text run's full advance."""
        width = box.right - box.left
        bearing = min((box.bottom - box.top) * 0.10, width * 0.2)
        ink = BoundingBox(box.left + bearing, box.top, box.right - bearing, box.bottom)
        return cls(ink, _bowls(width) if upright_b else None)

    def distance(self, point: Vec, along: Vec, margin: float, width: float) -> float:
        if self.contours and (self.subscript is None or along.y <= 0):
            bounds = expand(self.box, margin)
            if not (
                bounds.left <= point.x <= bounds.right and bounds.top <= point.y <= bounds.bottom
            ):
                return 0.0
            return contact_distance(self.contours, point, along, margin, width)
        box = self.box
        radii = self.right_radii
        if along.x <= 0:
            radii = self.left_radii or ((0.0, 0.0) if radii else None)
        elif self.right_top is not None and point.y >= self.right_top - margin:
            # At small margins the atom can sit above the lowered suffix.
            # Retain the base text in that case so a ray still clears it.
            box = BoundingBox(box.left, self.right_top, box.right, box.bottom)
        radius = radii[int(along.y >= 0)] if radii else None
        if self.subscript is not None and along.y > 0:
            # If the ray clears the suffix, stop at the base text instead.
            exit_x = point.x + along.x * (box.bottom + margin - point.y) / along.y
            if max(point.x, exit_x) + margin < self.subscript.x:
                box = BoundingBox(box.left, box.top, box.right, self.subscript.y)
        return clearance(point, along, box, margin, radius=radius)


def saved_ink(
    ink: BoundingBox,
    row: list[Span],
    baseline: float,
    anchor: Justification,
    *,
    elemental: bool,
) -> LabelInk | None:
    """Contact geometry for a saved, unrotated atom label on a single line."""
    glyphs = GlyphRun(tuple(row), ink, baseline, anchor)
    if shapes := glyphs.profiles():
        return LabelInk(ink, contours=shapes, glyphs=glyphs)
    if len(row) < 2:
        return None
    size = max(span.size for span in row)
    prefix, *rest = row
    if (
        elemental
        and len(rest) == 1
        and prefix.font == rest[0].font == "Arial"
        and prefix.size == rest[0].size
        and prefix.text in ("CH", "NH")
        and rest[0].text == "3"
        and not prefix.face
        and rest[0].face == 32
    ):
        return _hydrogen_count_3(ink, baseline, size, carbon=prefix.text == "CH")
    if prefix.shift < 0 and all(s.shift == 0 for s in rest):
        # A leading superscript in a nickname such as tBu leaves space below.
        ink = BoundingBox(ink.left + prefix.width, baseline - size * 0.72, ink.right, baseline)
    elif not prefix.shift and all(s.text == "•" and s.shift < 0 for s in rest):
        # A raised radical dot must not consume the bond beside the base symbol.
        ink = BoundingBox(ink.left, baseline - size * 0.72, ink.left + prefix.width, baseline)
    elif prefix.shift < 0 and rest[-1].shift > 0 and any(s.shift == 0 for s in rest):
        # In labels such as ¹³CH₂ a bond from above still needs to clear the
        # mass number. A bond under C can approach closer than one under ₂.
        corner = Vec(ink.right - rest[-1].width, baseline + size * 0.01)
        upper = BoundingBox(ink.left, ink.top, corner.x, baseline)
        prefix_run = GlyphRun(tuple(row[:-1]), upper, baseline, anchor)
        return replace(
            LabelInk.estimate(ink),
            subscript=corner,
            contours=prefix_run.profiles(),
            glyphs=prefix_run,
        )
    return LabelInk.estimate(ink)


def _hydrogen_count_3(box: BoundingBox, baseline: float, size: float, *, carbon: bool) -> LabelInk:
    """Contact edges of a saved Arial CH₃ or NH₃, in the stored reading order."""
    # An oblique stroke can approach above the lowered 3. At the opposite
    # end it clears the round C or straight N, without reserving the suffix.
    left = box.left + (0.055 if carbon else 0.08) * size
    right = box.right - 0.036 * size
    return LabelInk(
        BoundingBox(left, baseline - 0.717 * size, right, baseline + 0.23 * size),
        right_radii=(0.19 * size, 0.18 * size),
        subscript=Vec(box.right - arial_advance("3", 0.75 * size), baseline + 0.01 * size),
        left_radii=(0.315 * size, 0.295 * size) if carbon else (0.0, 0.0),
        right_top=baseline - 0.315 * size,
    )


def _bowls(advance: float) -> tuple[float, float]:
    # The narrower upper bowl of a B leaves more room at its top right.
    return advance * 3 / 8, advance / 4


# Arial capitals without saved bounds, in em. The full advance determines
# the frame. Horizontal and oblique ChemDraw exports give the visible edges.
# Each entry is (advance, distance to left edge, distance to right edge).
_CAPITALS = {"B": (0.667, 0.259, 0.276), "H": (0.722, 0.276, 0.279)}


def capital(symbol: str, center: Vec, size: float) -> tuple[BoundingBox, LabelInk] | None:
    if symbol not in _CAPITALS:
        return None
    advance, left, right = _CAPITALS[symbol]
    half = advance * size / 2
    x, y = center.x, center.y
    frame = BoundingBox(x - half, y - size * 0.444, x + half, y + size * 0.39)
    ink = BoundingBox(x - left * size, y - size * 0.314, x + right * size, y + size * 0.386)
    return frame, LabelInk(ink, _bowls(2 * half) if symbol == "B" else (0.0, 0.0))
