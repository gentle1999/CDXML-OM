"""Bounds and corner tangents for stopping bonds next to atom labels."""

from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import accumulate
from math import radians

from cdxml_om._generated.enums import Justification
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.primitives import Vec, clearance, expand
from cdxml_om.geometry.text.styles import arial_advance

from .contacts import Contour, ProfileOverride, contact_distance, contours
from .kerning import pair_adjustment
from .metrics import TextLine
from .runs import Span


@dataclass(frozen=True, slots=True)
class GlyphRun:
    spans: tuple[Span, ...]
    box: BoundingBox
    baseline: float
    anchor: Justification

    @property
    def pair_offsets(self) -> tuple[float, ...]:
        """Recenter kerned letters inside a saved, unkerned advance."""
        if self.anchor != Justification.CENTER or len(self.spans) != 1:
            return ()
        span = self.spans[0]
        if span.font != "Arial" or span.face or len(span.text) < 2:
            return ()
        pairs = [
            pair_adjustment(span.text[i : i + 2], span.font, span.face, span.size)
            for i in range(len(span.text) - 1)
        ]
        if not any(pairs):
            return ()
        return tuple(accumulate(pairs, initial=-sum(pairs) / 2))

    def profiles(self, override: ProfileOverride | None = None) -> tuple[Contour, ...]:
        return contours(
            self.spans,
            self.box,
            self.baseline,
            anchor=self.anchor,
            offsets=self.pair_offsets,
            override=override,
        )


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
    radial_contact: float | None = None

    @classmethod
    def estimate(cls, box: BoundingBox, *, upright_b: bool = False) -> LabelInk:
        """Remove side bearings once from a text run's full advance."""
        width = box.right - box.left
        bearing = min((box.bottom - box.top) * 0.10, width * 0.2)
        ink = BoundingBox(box.left + bearing, box.top, box.right - bearing, box.bottom)
        return cls(ink, _bowls(width) if upright_b else None)

    def distance(self, point: Vec, along: Vec, margin: float, width: float) -> float:
        if self.radial_contact is not None:
            return self.radial_contact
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


def rotated_ink(line: TextLine, origin: Vec, angle: float, box: BoundingBox) -> LabelInk:
    """Turn the contact edges with the text, keeping its page-aligned frame."""
    local = line.ink
    glyphs = GlyphRun(tuple(line.spans), local, line.origin.y, line.anchor)
    shapes = glyphs.profiles()
    if not shapes:
        b = LabelInk.estimate(local).box
        shapes = (
            (
                Vec(b.left, b.top),
                Vec(b.right, b.top),
                Vec(b.right, b.bottom),
                Vec(b.left, b.bottom),
            ),
        )
    theta = radians(angle)
    turned = tuple(tuple(origin + (p - origin).rotate(theta) for p in c) for c in shapes)
    return LabelInk(box, contours=turned)


def saved_ink(
    ink: BoundingBox,
    line: TextLine,
    center: Vec | None,
    *,
    elemental: bool,
) -> LabelInk | None:
    """Contact geometry for a saved, unrotated atom label on a single line."""
    row, baseline, anchor = line.spans, line.origin.y, line.anchor
    glyphs = GlyphRun(tuple(row), ink, baseline, anchor)
    if shapes := glyphs.profiles():
        return LabelInk(ink, contours=shapes, glyphs=glyphs)
    if len(row) < 2:
        return None
    size = max(span.size for span in row)
    prefix, *rest = row
    if (
        center is not None
        and prefix.text == "R"
        and not prefix.face
        and rest[0].face == 32
        and 0.35 * size <= baseline - center.y <= 0.4 * size
    ):
        # Some automatic R groups use the full-size numeral for their old
        # anchor. Clear the actual lowered digit, including the narrow stem of 1.
        x = line.right_index_x(center)
        if x != line.origin.x:
            index = rest[0]
            bearing = (0.203 if index.text == "1" else 0.044) * index.em
            left = ink.left + (x - line.origin.x) + 0.08 * size
            return LabelInk(
                BoundingBox(left, ink.top, x - bearing, ink.bottom),
                right_radii=(0.0, 0.0),
                right_top=baseline - 0.315 * size,
            )
    if (
        elemental
        and len(rest) == 1
        and prefix.font == rest[0].font == "Arial"
        and prefix.size == rest[0].size
        and prefix.text in ("CH", "NH")
        and rest[0].text in ("2", "3")
        and not prefix.face
        and rest[0].face == 32
    ):
        if rest[0].text == "2":
            # A vertical bond under N stops at the foot of N, not at the
            # lower 2. Retain the unlowered glyphs for a wide wedge from above.
            corner = Vec(ink.right - arial_advance("2", rest[0].em), baseline - size * 0.004)
            upper = BoundingBox(ink.left, ink.top, corner.x, baseline)
            return replace(
                LabelInk.estimate(ink),
                subscript=corner,
                glyphs=GlyphRun((prefix,), upper, baseline, anchor),
            )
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
