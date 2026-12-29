"""State owned by a single page export, never by the live CDXML tree."""

from __future__ import annotations

from copy import copy
from dataclasses import dataclass
from math import isfinite
from typing import Literal, Protocol

from lxml import etree

from cdxml_om._generated.models import Bond, Node, Page
from cdxml_om.core.errors import CDXMLError
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.page import plan_page
from cdxml_om.geometry.paths import Path
from cdxml_om.geometry.primitives import Vec, bounds, corners, expand, number, union
from cdxml_om.geometry.style import opacity as opacity
from cdxml_om.geometry.text.styles import first as first

from ._color import DepthColors, convert_mac_colors
from ._frame import draft_frame, fits_export, fixed_dpi, matches_dpi, raster_frame
from ._shading import Shading
from ._strokes import FixedDashes, GraphicOutline
from ._xml import SVG, add_metadata, child, path_data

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


class _GridPlacement(Protocol):
    def apply(self, left: float, top: float) -> None: ...


class Canvas:
    """An SVG export consumes a page plan and owns only device and output state."""

    def __init__(
        self,
        page: Page,
        *,
        frame: Frame,
        padding: float,
        raster_size: tuple[int, int] | None,
        mac_colors: bool,
    ) -> None:
        if not isinstance(frame, BoundingBox) and frame not in ("auto", "content", "page"):
            raise ValueError("frame must be 'auto', 'content', 'page' or a BoundingBox")
        if not isfinite(padding) or padding < 0:
            raise ValueError("padding must be finite and non-negative")
        if raster_size is not None and (
            len(raster_size) != 2 or any(type(v) is not int or v <= 0 for v in raster_size)
        ):
            raise ValueError("raster_size must contain two positive pixel dimensions")
        if isinstance(frame, BoundingBox):
            spans = frame.right - frame.left, frame.bottom - frame.top
            if not all(isfinite(span) and span > 0 for span in spans):
                raise ValueError("frame bounds must have positive finite width and height")
        self.frame: Frame = frame
        self.padding = padding
        self.raster_size = raster_size
        self.raster = raster_size is not None
        # Only an explicit crop supplies a device grid before the shapes
        # are drawn. An automatic crop still depends on their vector bounds.
        self.export_dpi = (
            fixed_dpi(expand(frame, padding), raster_size)
            if isinstance(frame, BoundingBox) and raster_size is not None
            else None
        )
        self.page = page
        self._shades = Shading()
        self._depth: DepthColors | None = None
        self._clips: dict[str, str] = {}
        self.dashes: list[FixedDashes] = []
        self.hairlines: list[etree.Element] = []
        self.full_heads: list[etree.Element] = []
        self.diagram_pens: list[GraphicOutline] = []
        # Text run, original relative shift in points and y/x offsets in pixels.
        self.caption_offsets: list[tuple[etree.Element, float, float, float]] = []
        self.raster_placements: list[_GridPlacement] = []
        self.cell_placements: list[_GridPlacement] = []
        self._layers: list[_Layer] = []
        self.plan = plan_page(page)
        # Diagnostics from encoding (including device-specific adjustments)
        # must not accumulate on the page plan shared with other consumers.
        self.style = copy(self.plan.style)
        self.style.issues = []
        # The Mac graphics pen truncates fractional palette channels before
        # tinting. Glyph runs already carry the text engine's rounded colours.
        self.style.truncate_rgb = mac_colors
        self.background = "#ffffff"
        with self.style.reading(page):
            self.background = self.style.color(
                page, first(page.bgcolor, self.style.root.bgcolor, 1)
            )

    def shade(self, color: str, *, angle: float = 0, axes: Vec | None = None) -> str:
        return self._shades.oval(color, self.background, angle, axes)

    def shade_panel(self, color: str, width: float, height: float, radius: float) -> str:
        return self._shades.panel(color, self.background, width, height, radius)

    def clip(self, outline: str) -> str:
        """Register an even-odd clip in the current object's local coordinates."""
        key = self._clips.setdefault(outline, f"clip-{len(self._clips)}")
        return f"url(#{key})"

    def shade_contour(
        self, parent: etree.Element, shape: Path, color: str, *, lobe: bool = False
    ) -> None:
        # On a concave outline, shrinking about the highlight can move a
        # lobe outside its original silhouette. Clip only the shaded fill.
        tones = parent if lobe else child(parent, "g", clip_path=self.clip(path_data(shape)))
        self._shades.contour(tones, shape, color, self.background, lobe=lobe)

    def nested(self, page: Page | None = None) -> Canvas:
        """Start a local stacking order, sharing resources, issues and pixel adjustments."""
        local = copy(self)
        local._layers = []
        if page is not None:
            # Cell origins snap to the export grid, so nested captions and
            # borders are placed relative to a fresh local pixel origin.
            local.raster_placements = self.cell_placements
            local.page = page
            local.plan = self.plan.cell(page)
            local._depth = None
            local.style = copy(local.plan.style)
            local.style.issues = self.style.issues
            local.style.truncate_rgb = self.style.truncate_rgb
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
        perspective: Bond | Node | None = None,
    ) -> None:
        if len(item) == 0:
            return
        if perspective is not None and perspective.show_perspective:
            if self._depth is None:
                self._depth = DepthColors(self.plan)
            self._depth.paint(item, perspective)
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
            dpi = self.export_dpi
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
        self,
        strict: bool,
        *,
        transparent_background: bool = False,
    ) -> SVGResult:
        frame, raster_size = self.frame, self.raster_size
        box = self._frame(frame, self.padding, raster_size)
        background_alpha = None
        if not transparent_background and self.background != "#ffffff":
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
        tangent_start = False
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
                for run, dy, pixels, dx in self.caption_offsets:
                    if dx:
                        run.set("dx", number(dx * 72 / 600))
                    run.set("dy", number(dy + pixels * 72 / 600))
            elif (
                (frame == "auto" or isinstance(frame, BoundingBox))
                and len(self.style.root.pages) == 1
                and fixed_dpi(box, raster_size) == 300
            ):
                # Mac ChemDraw starts dashed round-corner frames exactly
                # at the tangent, like SVG's rect element.
                tangent_start = True
                for pen in self.diagram_pens:
                    pen.apply(300)
                for placement in self.raster_placements:
                    placement.apply(box.left, box.top)
                for placement in self.cell_placements:
                    placement.apply(0.0, 0.0)
        for pattern in self.dashes:
            pattern.apply(scale, tangent_start=tangent_start)
        if box.right - box.left < 1e-4 or box.bottom - box.top < 1e-4:
            box = BoundingBox(box.left, box.top, box.left + w, box.top + h)
        svg = etree.Element(
            f"{{{SVG}}}svg",
            nsmap={None: SVG},
            width=f"{number(w)}pt",
            height=f"{number(h)}pt",
            viewBox=" ".join(map(number, (box.left, box.top, w, h))),
        )
        if not transparent_background and self.background != "#ffffff":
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
        if self._shades or self._clips:
            defs = child(svg, "defs")
            self._shades.write(defs)
            for outline, key in self._clips.items():
                clip = child(defs, "clipPath", id=key)
                child(clip, "path", d=outline, clip_rule="evenodd")
        self.append_to(svg)
        if self.style.truncate_rgb:
            convert_mac_colors(svg)
        add_metadata(svg)
        return SVGResult(etree.tostring(svg, encoding="unicode"), box, issues)
