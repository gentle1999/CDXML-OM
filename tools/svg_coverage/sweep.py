"""Independent, reproducible typed edits across all reference drawings."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TypeAlias

from cdxml_om import (
    Arrow,
    Bond,
    BoundingBox,
    CDXMLDocument,
    CDXMLElement,
    Curve,
    Fragment,
    Graphic,
    Group,
    Node,
    Page,
    Point2D,
    Point3D,
    Text,
)
from cdxml_om.geometry.coordinates import STORED
from cdxml_om.geometry.visibility import visible

from .samples import BASELINE, references, samples
from .viewports import ViewportCase, capture_viewports

SWEEP_BASELINE = BASELINE.with_name("sweep.json")
SWEEP_PADDING = 16.0


class Operation(StrEnum):
    DOCUMENT_PEN = "document.pen"
    ARROW_HEAD = "arrow.head"
    ARROW_TAIL = "arrow.tail"
    CURVE_TRANSLATE = "curve.translate"
    GRAPHIC_AXIS = "graphic.axis"
    GRAPHIC_TRANSLATE = "graphic.translate"
    NODE_TRANSLATE = "node.translate"
    BOND_PEN = "bond.pen"
    TEXT_TRANSLATE = "text.translate"
    TEXT_SIZE = "text.size"


Change: TypeAlias = float | Point2D | Point3D | BoundingBox | tuple[Point2D, ...]


@dataclass(frozen=True, slots=True)
class Edit:
    """Document order distinguishes anonymous labels even in the same molecule."""

    sample: str
    source: Path
    operation: Operation
    index: int
    field: str
    destination: Change

    @property
    def name(self) -> str:
        return f"{self.sample}/{self.index}/{self.operation}"

    def edit(self) -> CDXMLDocument:
        doc = CDXMLDocument.from_file(self.source)
        self.apply(doc)
        return doc

    def target(self, doc: CDXMLDocument) -> CDXMLElement:
        item = doc.find(CDXMLElement)[self.index]
        if self.operation is Operation.TEXT_SIZE:
            if not isinstance(item, Text):
                raise ValueError(f"{self.name} no longer addresses a label")
            return item.runs[0]
        return item

    def apply(self, doc: CDXMLDocument) -> tuple[CDXMLElement, object]:
        item = self.target(doc)
        previous = getattr(item, self.field)
        setattr(item, self.field, self.destination)
        return item, previous


def _operations(d: CDXMLDocument) -> Iterator[tuple[Operation, int, str, Change]]:
    yield (Operation.DOCUMENT_PEN, 0, "line_width", (d.root.line_width or 0.6) + 0.5)
    for i, obj in enumerate(d.find(CDXMLElement)):
        if not isinstance(obj, (Arrow, Curve, Graphic, Node, Text, Bond)) or not visible(obj):
            continue
        if isinstance(obj, Arrow) and isinstance(obj.parent, (Page, Group)):
            if p := obj.head_3d:
                yield Operation.ARROW_HEAD, i, "head_3d", Point3D(p.x, p.y - 35, p.z)
            if p := obj.tail_3d:
                yield Operation.ARROW_TAIL, i, "tail_3d", Point3D(p.x + 20, p.y, p.z)
        if isinstance(obj, Curve) and (ps := obj.curve_points):
            yield (
                Operation.CURVE_TRANSLATE,
                i,
                "curve_points",
                tuple(Point2D(p.x, p.y - 35) for p in ps),
            )
        if isinstance(obj, Graphic) and isinstance(obj.parent, (Page, Group, Fragment)):
            if STORED.axes(obj) and (p := obj.major_axis_end_3d):
                yield (
                    Operation.GRAPHIC_AXIS,
                    i,
                    "major_axis_end_3d",
                    Point3D(p.x + 2, p.y + 1, p.z),
                )
            elif b := obj.bounding_box:
                yield (
                    Operation.GRAPHIC_TRANSLATE,
                    i,
                    "bounding_box",
                    BoundingBox(b.left, b.top - 12, b.right, b.bottom - 12),
                )
        if (
            isinstance(obj, Node)
            and isinstance(obj.parent, Fragment)
            and isinstance(obj.parent.parent, (Page, Group))
            and (point := obj.position)
        ):
            yield (
                Operation.NODE_TRANSLATE,
                i,
                "position",
                Point2D(round(point.x + 2, 8), round(point.y + 1, 8)),
            )
        if isinstance(obj, Bond) and (
            isinstance(obj.parent, Group)
            or (isinstance(obj.parent, Fragment) and isinstance(obj.parent.parent, (Page, Group)))
        ):
            yield (
                Operation.BOND_PEN,
                i,
                "line_width",
                (obj.line_width or d.root.line_width or 0.6) + 0.8,
            )
        if isinstance(obj, Text):
            if point := obj.position:
                yield Operation.TEXT_TRANSLATE, i, "position", Point2D(point.x, point.y - 12)
            if obj.runs and (size := obj.runs[0].size):
                yield Operation.TEXT_SIZE, i, "size", size + 2


def edits() -> Iterator[Edit]:
    for key, sample in sorted(references(samples()).items()):
        doc = CDXMLDocument.from_file(sample.source)
        for kind, index, field, destination in _operations(doc):
            yield Edit(key, sample.source, kind, index, field, destination)


@dataclass(frozen=True, slots=True)
class Original:
    sample: str
    source: Path

    @property
    def name(self) -> str:
        return f"{self.sample}/original"

    def edit(self) -> CDXMLDocument:
        return CDXMLDocument.from_file(self.source)


def originals() -> Iterator[Original]:
    for key, sample in sorted(references(samples()).items()):
        yield Original(key, sample.source)


def viewport_cases() -> Iterator[ViewportCase]:
    yield from originals()
    yield from edits()


def capture_sweep() -> dict[str, object]:
    return capture_viewports(viewport_cases(), padding=SWEEP_PADDING, workers=4)
