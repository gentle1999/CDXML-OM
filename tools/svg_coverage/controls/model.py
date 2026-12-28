"""Render a single deliberate CDXML fault in an isolated copy of the drawing."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

from cdxml_om import BioShape, Bond, BoundingBox, CDXMLDocument, CDXMLElement, Graphic
from cdxml_om.svg import render_page

from ..samples import Sample


@dataclass(frozen=True)
class Control:
    edit: Callable[[CDXMLDocument], None]
    en: str
    zh: str
    color: bool = False

    def svg(self, sample: Sample, *, frame: BoundingBox | None = None) -> str:
        document = CDXMLDocument.from_file(sample.source)
        # Isolate the chosen defect from secondary movement or text reflow.
        document.auto_layout = False
        size = sample.raster_size
        if frame is None:
            frame = render_page(document.pages[0], strict=True, raster_size=size).bounds
        self.edit(document)
        # Resolve pixel-dependent pen widths, dashes and text offsets in
        # the original frame even when this edit removes the outermost mark.
        return document.to_svg(frame=frame, padding=0, strict=True, raster_size=size)


@dataclass(frozen=True)
class Region:
    sample: str
    # Left and top included, right and bottom excluded, in the original PNG.
    box: tuple[int, int, int, int]
    control: Control | None = None


T = TypeVar("T", bound=CDXMLElement)


def target(document: CDXMLDocument, model: type[T], identifier: int) -> T:
    obj = document.get(model, identifier)
    if obj is None:
        raise ValueError(f"missing {model.__name__} {identifier} for negative control")
    return obj


def hide(
    model: type[Graphic | Bond | BioShape], identifier: int
) -> Callable[[CDXMLDocument], None]:
    def edit(document: CDXMLDocument) -> None:
        target(document, model, identifier).visible = False

    return edit


def join_crossing(identifier: int) -> Callable[[CDXMLDocument], None]:
    """Leave the foreground stroke in place and fill only the gap below it."""

    def edit(document: CDXMLDocument) -> None:
        target(document, Bond, identifier).crossing_bonds = ()

    return edit


def caption(document: CDXMLDocument, value: str, x: float, y: float) -> None:
    """Simulate a renderer leaking metadata into the visible drawing."""
    text = document.pages[0].texts.create(position=(x, y))
    text.runs.create(content=value, font_id=3, size=6)
