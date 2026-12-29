"""Encode a shared page plan in the original document order and stacking levels."""

from __future__ import annotations

from typing import Literal

from cdxml_om._generated.models import (
    Arrow,
    BioShape,
    Bond,
    ColoredMolecularArea,
    Curve,
    EmbeddedObject,
    Fragment,
    GEPPlate,
    Graphic,
    Node,
    ObjectTag,
    Page,
    PlasmidMap,
    Spectrum,
    Table,
    Text,
    TLCPlate,
)
from cdxml_om.geometry.components.bioshape import BioDrawing
from cdxml_om.geometry.components.gel import GelDrawing
from cdxml_om.geometry.components.plasmid import PlasmidDrawing
from cdxml_om.geometry.components.spectrum import SpectrumDrawing
from cdxml_om.geometry.components.table import TableDrawing
from cdxml_om.geometry.components.tlc import PlateDrawing
from cdxml_om.geometry.graphics.shapes import Bracket, Shape
from cdxml_om.geometry.graphics.strokes import Drawing
from cdxml_om.geometry.graphics.symbols import Symbol
from cdxml_om.geometry.page import Area, Geometry, Image, Item
from cdxml_om.geometry.primitives import union
from cdxml_om.geometry.structure.bonds import BondGeometry
from cdxml_om.geometry.structure.labels import Attachment, NodeLabels
from cdxml_om.geometry.text.placement import Placement

from ._canvas import Canvas, Frame, SVGResult
from ._xml import group
from .components.bioshape import paint_bioshape
from .components.gel import paint_gel
from .components.plasmid import paint_plasmid
from .components.spectrum import paint_spectrum
from .components.table import paint_table
from .components.tlc import paint_plate
from .graphics.images import paint_image
from .graphics.shapes import paint_graphic
from .graphics.strokes import paint_drawing
from .structure.bonds import paint_bond
from .structure.graph import paint_area, paint_attachment, paint_highlight
from .text.layout import paint_label


def _node(canvas: Canvas, node: Node, labels: NodeLabels) -> None:
    if labels.explicit:
        entry = group(node)
        for text, plan in labels.explicit:
            entry.append(paint_label(canvas, text, plan).element)
        canvas.paint(
            entry,
            union(p.frame for _, p in labels.explicit),
            node.z,
            alpha=node.alpha,
            perspective=node,
        )
    elif isinstance(labels.generated, Attachment):
        paint_attachment(canvas, node, labels.generated)
    elif labels.generated is not None:
        label = paint_label(canvas, node, labels.generated)
        canvas.paint(label.element, label.frame, node.z, alpha=node.alpha, perspective=node)


def _paint(canvas: Canvas, item: Item, geometry: Geometry) -> None:
    if isinstance(item, Node) and isinstance(geometry, NodeLabels):
        if geometry.highlight:
            paint_highlight(canvas, item, geometry.highlight)
        _node(canvas, item, geometry)
    elif isinstance(item, Bond) and isinstance(geometry, BondGeometry):
        if geometry.highlight:
            paint_highlight(canvas, item, geometry.highlight)
        paint_bond(canvas, item, geometry)
    elif isinstance(item, Text) and isinstance(geometry, Placement):
        label = paint_label(canvas, item, geometry)
        # Attached stereo and residue tags are usually saved without a Z.
        # Their captions travel with the owning structure, above its backdrop.
        z = item.z
        if z is None and isinstance(item.parent, ObjectTag):
            owner = item.parent.parent
            if isinstance(owner, (Node, Bond, Fragment, Graphic)):
                z = owner.z
        canvas.paint(label.element, label.frame, z, draft_ink=label.draft_ink)
    elif isinstance(item, (Arrow, Curve, Graphic)) and isinstance(geometry, Drawing):
        paint_drawing(canvas, item, geometry)
    elif isinstance(item, Graphic) and isinstance(geometry, (Bracket, Shape, Symbol)):
        paint_graphic(canvas, item, geometry)
    elif isinstance(item, Table) and isinstance(geometry, TableDrawing):
        paint_table(canvas, item, geometry, _draw_page)
    elif isinstance(item, GEPPlate) and isinstance(geometry, GelDrawing):
        paint_gel(canvas, item, geometry)
    elif isinstance(item, TLCPlate) and isinstance(geometry, PlateDrawing):
        paint_plate(canvas, item, geometry)
    elif isinstance(item, BioShape) and isinstance(geometry, BioDrawing):
        paint_bioshape(canvas, item, geometry)
    elif isinstance(item, Spectrum) and isinstance(geometry, SpectrumDrawing):
        paint_spectrum(canvas, item, geometry)
    elif isinstance(item, PlasmidMap) and isinstance(geometry, PlasmidDrawing):
        paint_plasmid(canvas, item, geometry)
    elif isinstance(item, ColoredMolecularArea) and isinstance(geometry, Area):
        paint_area(canvas, item, geometry)
    elif isinstance(item, EmbeddedObject) and isinstance(geometry, Image):
        paint_image(canvas, item, geometry)
    else:
        raise TypeError(f"unexpected {type(geometry).__name__} for {type(item).__name__}")


def render_page(
    page: Page,
    *,
    padding: float = 2.0,
    frame: Frame = "auto",
    strict: bool = False,
    raster_size: tuple[int, int] | None = None,
    transparent_background: bool = False,
    source_color_space: Literal["srgb", "mac-generic-rgb"] = "srgb",
) -> SVGResult:
    """Render one logical page as static SVG using its original CDXML coordinates.

    The automatic frame prefers a single document's bounding box, then the page,
    then the painted objects. For a draft without document bounds, a target
    raster may identify a tight crop of the content instead of the whole sheet.
    Use frame=previous.bounds with padding=0 to compare edits in a fixed
    viewport. Padding is in points. Strict mode rejects diagnostics.
    An optional (width, height) in pixels matches fixed dash patterns and
    the automatic frame's graphic margins and pen widths to a ChemDraw export.
    Object coordinates stay in points. No reference image is read.
    """
    if source_color_space not in ("srgb", "mac-generic-rgb"):
        raise ValueError("source_color_space must be srgb or mac-generic-rgb")
    canvas = Canvas(
        page,
        frame=frame,
        padding=padding,
        raster_size=raster_size,
        mac_colors=source_color_space == "mac-generic-rgb",
    )
    _draw_page(canvas)
    return canvas.finish(strict, transparent_background=transparent_background)


def _draw_page(canvas: Canvas) -> None:
    for item, geometry in canvas.plan.layers():
        with canvas.style.reading(item):
            _paint(canvas, item, geometry)
