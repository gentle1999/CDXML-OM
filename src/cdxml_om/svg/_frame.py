"""Resolve the pixel margins of a single-page ChemDraw drawing."""

from __future__ import annotations

from math import ceil, floor

from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.primitives import expand

_EPSILON = 1e-8
# ChemDraw writes coordinates and bounds separately to hundredths of a point.
_SAVED_MARGIN = 0.5
_TOLERANCE = 0.011


def matches_dpi(width: float, height: float, pixels: tuple[int, int], dpi: int) -> bool:
    """Check a known export resolution, allowing both edges to round outwards."""
    return all(
        -_EPSILON <= px - span * (dpi / 72) <= 2 + _EPSILON
        for px, span in zip(pixels, (width, height), strict=True)
    )


def fits_export(width: float, height: float, pixels: tuple[int, int]) -> bool:
    """Can the output dimensions come from a common whole-number DPI?"""
    # The highest candidate requires the least extra space for rounding.
    dpi = floor(72 * min(pixels[0] / width, pixels[1] / height) + _EPSILON)
    # Each end of a saved bounding box is rounded to hundredths of a
    # point. Allow for that uncertainty when recognizing a hairline.
    slack = 2 * _TOLERANCE * dpi / 72
    return dpi > 0 and all(
        -_EPSILON <= px - span * dpi / 72 <= 2 + slack
        for px, span in zip(pixels, (width, height), strict=True)
    )


def fixed_dpi(box: BoundingBox, pixels: tuple[int, int]) -> int | None:
    """A reused, already padded viewBox must fit the pixel grid exactly."""
    width, height = box.right - box.left, box.bottom - box.top
    if min(width, height) < 1e-4:
        return None
    dpi = round(72 * pixels[0] / width)
    if dpi > 0 and all(
        abs(span * dpi / 72 - px) <= _EPSILON
        for span, px in zip((width, height), pixels, strict=True)
    ):
        return dpi
    return None


def _fits_grid(crop: BoundingBox, px: int, py: int, dpi: int) -> bool:
    """Can the four known edges fit between whole pixel boundaries?"""
    scale = dpi / 72

    def span(start: float, end: float) -> int:
        return ceil((end - _TOLERANCE) * scale) - floor((start + _TOLERANCE) * scale)

    return span(crop.left, crop.right) <= px and span(crop.top, crop.bottom) <= py


def _density(
    width: float, height: float, px: int, py: int, tight_crop: BoundingBox | None
) -> int | None:
    """Infer whole DPI only when both dimensions admit a single answer."""
    # Rounding both ends of an interval outwards can add up to two pixels.
    # Allow for floating point error at an integral DPI boundary.
    low = ceil(72 * max((px - 2) / width, (py - 2) / height) - _EPSILON)
    high = floor(72 * min(px / width, py / height) + _EPSILON)
    if low <= 0 or high < low or high > low + 1:
        return None
    if tight_crop is None:
        return low if low == high else None
    # A tight crop fixes the origin as well as the span. Even a single
    # candidate can need another pixel once both ends are rounded outwards.
    fits = [dpi for dpi in range(low, high + 1) if _fits_grid(tight_crop, px, py, dpi)]
    return fits[0] if len(fits) == 1 else None


def _origin(start: float, end: float, size: int, pixel: float) -> float:
    """Center the crop on the pixel grid without cutting into its margins."""
    first, last = start / pixel, end / pixel
    center = (first + last - size) / 2
    # When the spare pixel can go on either side, keep it at the leading edge.
    snapped = ceil(center - 0.5 - _EPSILON)
    if last - size - _EPSILON <= snapped <= first + _EPSILON:
        return snapped * pixel
    return center * pixel


def _on_grid(crop: BoundingBox, pixels: tuple[int, int], dpi: int) -> BoundingBox:
    pixel = 72 / dpi
    x = _origin(crop.left, crop.right, pixels[0], pixel)
    y = _origin(crop.top, crop.bottom, pixels[1], pixel)
    return BoundingBox(x, y, x + pixels[0] * pixel, y + pixels[1] * pixel)


def _fits_viewport(box: BoundingBox, px: int, py: int) -> bool:
    """Both spans must fit at one scale, allowing outward rounding at both ends."""
    width, height = box.right - box.left, box.bottom - box.top
    if min(width, height) <= 0:
        return False
    scale = min(px / width, py / height)
    return max(px - width * scale, py - height * scale) <= 2 + _EPSILON


def draft_frame(page: BoundingBox, content: BoundingBox, pixels: tuple[int, int]) -> BoundingBox:
    """Recognize a native content crop when only the sheet bounds were supplied."""
    # Prefer the page whenever both frames could explain the target.
    if _fits_viewport(page, *pixels) or not _fits_viewport(content, *pixels):
        return page
    width, height = content.right - content.left, content.bottom - content.top
    dpi = _density(width, height, *pixels, content)
    return _on_grid(content, pixels, dpi) if dpi else content


def raster_frame(
    saved: BoundingBox,
    ink: BoundingBox,
    outer: BoundingBox,
    padding: float,
    pixels: tuple[int, int],
    *,
    rounded_frame: bool,
) -> tuple[BoundingBox, int | None]:
    """Return the padded crop and, where unambiguous, the native pixel density."""
    gaps = (
        ink.left - saved.left,
        ink.top - saved.top,
        saved.right - ink.right,
        saved.bottom - ink.bottom,
    )
    # Other content may reach farther than the measured graphic on any side.
    left = ink.left == outer.left and abs(gaps[0] - _SAVED_MARGIN) <= _TOLERANCE
    top = ink.top == outer.top and abs(gaps[1] - _SAVED_MARGIN) <= _TOLERANCE
    right = ink.right == outer.right and abs(gaps[2] - _SAVED_MARGIN) <= _TOLERANCE
    bottom = ink.bottom == outer.bottom and abs(gaps[3] - _SAVED_MARGIN) <= _TOLERANCE
    tight = ink == outer and all(abs(gap) <= _TOLERANCE for gap in gaps)
    # A drawing saved after vector export may reserve a full point around
    # its strokes. Require all four margins and an unambiguous pixel grid.
    full = ink == outer and all(abs(gap - 1) <= _TOLERANCE for gap in gaps)
    if full:
        left = top = right = bottom = True
    if not (left or top or right or bottom or tight):
        return expand(saved, padding), None
    # For a rounded rectangle or a set of cubic paths, saved bounds can come
    # from a flattened outline. Require a full margin on at least one edge
    # and a positive allowance within the same half point on all four.
    if rounded_frame and not tight and all(0 < gap <= _SAVED_MARGIN + _TOLERANCE for gap in gaps):
        left = top = right = bottom = True

    x0, x1 = ink.left if left else saved.left, ink.right if right else saved.right
    y0, y1 = ink.top if top else saved.top, ink.bottom if bottom else saved.bottom
    # Solve the SVG meet scale with one pixel already reserved per matched
    # edge. The limiting axis can change when the margins are replaced.
    width, height = x1 - x0 + 2 * padding, y1 - y0 + 2 * padding
    px, py = pixels[0] - left - right, pixels[1] - top - bottom
    if min(width, height, px, py) <= 0:
        return expand(saved, padding), None
    dpi = _density(width, height, px, py, expand(ink, padding) if tight else None)
    pixel = 72 / dpi if dpi else max(width / px, height / py)
    # A thumbnail can fit less than one pixel in the saved margin. Without
    # evidence of a native grid, do not enlarge the frame to make room.
    if dpi is None and (full or pixel >= _SAVED_MARGIN):
        return expand(saved, padding), None
    box = BoundingBox(
        x0 - pixel if left else x0,
        y0 - pixel if top else y0,
        x1 + pixel if right else x1,
        y1 + pixel if bottom else y1,
    )
    padded = expand(box, padding)
    if dpi is None:
        return padded, None

    # Include the export's rounding allowance in the viewBox. Stretching
    # the drawing to fill those pixels would shift marks across the page.
    return _on_grid(padded, pixels, dpi), dpi
