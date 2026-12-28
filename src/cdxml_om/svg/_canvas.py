"""State owned by a single page export, never by the live CDXML tree."""

from __future__ import annotations

from copy import copy
from dataclasses import dataclass
from math import isfinite
from typing import Literal

from lxml import etree

from cdxml_om._generated.models import Page
from cdxml_om.core.errors import CDXMLError
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.page import plan_page
from cdxml_om.geometry.primitives import bounds, corners, expand, number, union
from cdxml_om.geometry.style import opacity as opacity
from cdxml_om.geometry.text.styles import first as first

from ._frame import draft_frame, fits_export, fixed_dpi, matches_dpi, raster_frame
from ._strokes import FixedDashes, GraphicOutline
from ._xml import SVG, add_metadata, child

Frame = Literal["auto", "page", "content"] | BoundingBox


@dataclass(frozen=True, slots=True)
class _Layer:
    order: tuple[bool, int]
    element: etree.Element
    box: BoundingBox
    # A measured outline can be tighter than the conservative content frame.
    outline: GraphicOutline | None
    # Draft exports can have a tighter footprint than a conservative editing frame.
    draft_ink: BoundingBox | None


@dataclass(frozen=True, slots=True)
class SVGIssue:
    """A skipped or approximated feature, linked to its source element."""

    tag: str
    object_id: str | None
    message: str

    def __str__(self) -> str:
        identity = f" id={self.object_id}" if self.object_id is not None else ""
        return f"<{self.tag}{identity}> {self.message}"


@dataclass(frozen=True, slots=True)
class SVGResult:
    """A standalone SVG and its viewBox in CDXML points."""

    svg: str
    bounds: BoundingBox
    issues: tuple[SVGIssue, ...]


class SVGRenderError(CDXMLError):
    """Raised when strict rendering encounters one or more diagnostics."""

    def __init__(self, issues: tuple[SVGIssue, ...]) -> None:
        self.issues = issues
        super().__init__(f"{len(issues)} SVG issue(s), first: {issues[0]}")


class Canvas:
    """An SVG export consumes a page plan and owns only device and output state."""

    def __init__(self, page: Page, *, raster: bool = False) -> None:
        self.page = page
        self.dashes: list[FixedDashes] = []
        self.hairlines: list[etree.Element] = []
        self.full_heads: list[etree.Element] = []
        # Text run, original relative shift in points, correction in pixels.
        self.caption_offsets: list[tuple[etree.Element, float, float]] = []
        self._layers: list[_Layer] = []
        self.plan = plan_page(page)
        # Diagnostics from encoding (including device-specific adjustments)
        # must not accumulate on the page plan shared with other consumers.
        self.style = copy(self.plan.style)
        self.style.issues = []
        self.raster = raster
        self.background = "#ffffff"
        with self.style.reading(page):
            self.background = self.style.color(
                page, first(page.bgcolor, self.style.root.bgcolor, 1)
            )

    def nested(self, page: Page | None = None) -> Canvas:
        """Start a local stacking order, sharing resources, issues and pixel adjustments."""
        local = copy(self)
        local._layers = []
        if page is not None:
            local.page = page
            local.plan = self.plan.cell(page)
            local.style = copy(local.plan.style)
            local.style.issues = self.style.issues
        return local

    def append_to(self, parent: etree.Element) -> None:
        for layer in sorted(self._layers, key=lambda layer: layer.order):
            parent.append(layer.element)

    def paint(
        self,
        item: etree.Element,
        box: BoundingBox,
        z: int | None,
        *,
        background: bool = False,
        alpha: float | None = None,
        outline: GraphicOutline | None = None,
        draft_ink: BoundingBox | None = None,
    ) -> None:
        if len(item) == 0:
            return
        if alpha is not None:
            item.set("opacity", number(opacity(alpha)))
        self._layers.append(_Layer((not background, z or 0), item, box, outline, draft_ink))

    def _raster_frame(
        self, saved: BoundingBox, padding: float, pixels: tuple[int, int], *, fixed: bool = False
    ) -> BoundingBox:
        outlines = [layer.outline for layer in self._layers if layer.outline]
        if not outlines:
            return expand(saved, padding)
        if fixed:
            box = expand(saved, padding)
            dpi = fixed_dpi(box, pixels)
        else:
            ink = union(outline.ink for outline in outlines)
            outer = union(
                layer.outline.ink if layer.outline else layer.box for layer in self._layers
            )
            rounded_frame = any(o.rounded and o.ink == outer for o in outlines) or (
                ink == outer and all(o.rounded for o in outlines)
            )
            box, dpi = raster_frame(saved, ink, outer, padding, pixels, rounded_frame=rounded_frame)
        if dpi is not None:
            for outline in outlines:
                outline.apply(dpi)
        return box

    def _frame(
        self, frame: Frame, padding: float, raster_size: tuple[int, int] | None
    ) -> BoundingBox:
        if isinstance(frame, BoundingBox):
            spans = frame.right - frame.left, frame.bottom - frame.top
            if not all(isfinite(span) and span > 0 for span in spans):
                raise ValueError("frame bounds must have positive finite width and height")
            if raster_size is not None:
                return self._raster_frame(frame, padding, raster_size, fixed=True)
            return expand(frame, padding)
        if frame == "auto" and len(self.style.root.pages) == 1:
            with self.style.reading(self.style.root):
                if (box := self.style.coords.box(self.style.root)) is not None:
                    saved = bounds(corners(box))
                    if raster_size is not None:
                        return self._raster_frame(saved, padding, raster_size)
                    return expand(saved, padding)
                if raster_size is not None and self._layers:
                    ink = union(layer.draft_ink or layer.box for layer in self._layers)
                    return draft_frame(
                        expand(self._page_frame("page"), padding),
                        expand(ink, padding),
                        raster_size,
                    )
        return expand(self._page_frame(frame), padding)

    def _page_frame(self, frame: Frame) -> BoundingBox:
        if frame != "content":
            with self.style.reading(self.page):
                if (box := self.style.coords.box(self.page)) is not None:
                    return bounds(corners(box))
                if self.page.width and self.page.height:
                    return BoundingBox(0, 0, self.page.width, self.page.height)
        if self._layers:
            return union(layer.box for layer in self._layers)
        return BoundingBox(0, 0, 1, 1)

    def finish(
        self, frame: Frame, padding: float, strict: bool, raster_size: tuple[int, int] | None
    ) -> SVGResult:
        if not isinstance(frame, BoundingBox) and frame not in ("auto", "content", "page"):
            raise ValueError("frame must be 'auto', 'content', 'page' or a BoundingBox")
        if not isfinite(padding) or padding < 0:
            raise ValueError("padding must be finite and non-negative")
        if raster_size is not None and (
            len(raster_size) != 2 or any(type(v) is not int or v <= 0 for v in raster_size)
        ):
            raise ValueError("raster_size must contain two positive pixel dimensions")
        box = self._frame(frame, padding, raster_size)
        background_alpha = None
        if self.background != "#ffffff":
            with self.style.reading(self.page):
                background_alpha = self.page.bgalpha
            if background_alpha is None:
                with self.style.reading(self.style.root):
                    background_alpha = self.style.root.bgalpha
        issues = tuple(
            SVGIssue(i.source.xml_tag, i.source.id_text, i.message)
            for i in (*self.plan.issues, *self.style.issues)
        )
        if strict and issues:
            raise SVGRenderError(issues)
        w, h = max(1e-4, box.right - box.left), max(1e-4, box.bottom - box.top)
        # Only now are the content bounds and the SVG meet scale known.
        scale = None
        if raster_size is not None:
            scale = min(raster_size[0] / w, raster_size[1] / h)
            for shape in self.hairlines:
                shape.set("stroke-width", number(1 / scale))
            if self.full_heads and fits_export(w, h, raster_size):
                for shape in self.full_heads:
                    shape.set("stroke-width", number(1 / scale))
            if (
                (frame == "auto" or isinstance(frame, BoundingBox))
                and len(self.style.root.pages) == 1
                and matches_dpi(w, h, raster_size, 600)
            ):
                # The nominal resolution stays fixed when a caption edit
                # changes the integer crop by a fraction of a pixel.
                for run, dy, pixels in self.caption_offsets:
                    run.set("dy", number(dy + pixels * 72 / 600))
        for pattern in self.dashes:
            pattern.apply(scale)
        if box.right - box.left < 1e-4 or box.bottom - box.top < 1e-4:
            box = BoundingBox(box.left, box.top, box.left + w, box.top + h)
        svg = etree.Element(
            f"{{{SVG}}}svg",
            nsmap={None: SVG},
            width=f"{number(w)}pt",
            height=f"{number(h)}pt",
            viewBox=" ".join(map(number, (box.left, box.top, w, h))),
        )
        if self.background != "#ffffff":
            child(
                svg,
                "rect",
                x=box.left,
                y=box.top,
                width=w,
                height=h,
                fill=self.background,
                opacity=opacity(background_alpha),
            )
        self.append_to(svg)
        add_metadata(svg)
        return SVGResult(etree.tostring(svg, encoding="unicode"), box, issues)
