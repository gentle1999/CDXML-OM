"""Score the SVG against an unmodified application PNG on its original pixel grid."""

from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from importlib import import_module
from typing import cast

from .records import CorpusError

# Bound local regressions too. Losing one annotation on a large diagram can
# cost only a fraction of a percent of the whole image.
GRID = 8
THRESHOLD = 32


@dataclass(frozen=True)
class Difference:
    changed_pixels: int
    total_pixels: int
    mean_absolute_error: float
    tile_changes: list[int]
    mask_sha256: str | None = None


def compare(
    reference: bytes,
    svg: str,
    width: int,
    height: int,
    save_mask: Callable[[bytes], None] | None = None,
) -> Difference:
    try:
        renderer = import_module("resvg_py")
        image = import_module("PIL.Image")
        chops = import_module("PIL.ImageChops")
    except ImportError as exc:
        raise CorpusError(
            "Native comparison requires uv run --with resvg-py==0.6.0 --with pillow ..."
        ) from exc
    size = (width, height)
    png = renderer.svg_to_bytes(svg_string=svg, dpi=300, width=width, height=height)
    # Compare straight RGB on white, exactly as the viewer presents transparent exports.
    white = image.new("RGB", size, "white")
    with image.open(io.BytesIO(reference)) as a, image.open(io.BytesIO(png)) as b:
        if a.size != size or b.size != size:
            raise CorpusError(f"native PNG and SVG must both measure {width} × {height}")
        left = image.composite(a.convert("RGB"), white, a.convert("RGBA").getchannel("A"))
        right = image.composite(b.convert("RGB"), white, b.convert("RGBA").getchannel("A"))
        delta = chops.difference(left, right)
    del left, right, white
    red, green, blue = delta.split()
    largest = chops.lighter(chops.lighter(red, green), blue)
    histogram = cast(list[int], delta.histogram())
    error = sum((i % 256) * n for i, n in enumerate(histogram))
    # Use the same binary image for the counts and the offline overlay. A
    # browser's own SVG antialiasing can differ from the measured raster.
    mask = largest.point([int(i > THRESHOLD) for i in range(256)], mode="P")
    tiles: list[int] = []
    for j in range(GRID):
        for i in range(GRID):
            box = (
                i * width // GRID,
                j * height // GRID,
                (i + 1) * width // GRID,
                (j + 1) * height // GRID,
            )
            tiles.append(mask.crop(box).histogram()[1])
    digest = None
    if save_mask is not None:
        mask.putpalette([255, 255, 255, 222, 8, 42])
        stream = io.BytesIO()
        mask.save(stream, format="PNG", bits=1, transparency=0)
        data = stream.getvalue()
        digest = sha256(data).hexdigest()
        save_mask(data)
    pixels = width * height
    return Difference(sum(tiles), pixels, round(error / (3 * pixels), 6), tiles, digest)
