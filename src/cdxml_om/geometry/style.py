"""Common document defaults and resource lookups for one geometry pass."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import ExitStack, contextmanager
from copy import copy
from dataclasses import dataclass
from math import isclose
from typing import NamedTuple

from cdxml_om._generated.enums import LineType
from cdxml_om._generated.models import Arrow, Bond, CDXMLRoot, Color, Graphic, Page, Table
from cdxml_om.core.errors import CDXMLError, ResourceResolutionError
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.resources import BuiltinColor

from .coordinates import STORED, Coordinates
from .coordinates.bindings import BOX

DEFAULT_LINE_WIDTH = 0.6
DEFAULT_BOLD_WIDTH = 2.0


def fixed_bond_spacing(absolute: float | None, percent: float | None) -> float | None:
    """Decode the separation of parallel strokes in points.

    ChemDraw stores a fixed distance with a minus sign alongside a calculated
    percentage. A positive companion to a percentage leaves relative mode active.
    Also accept a standalone unsigned distance from older writers.
    """
    if absolute is None or (absolute > 0 and percent is not None):
        return None
    return abs(absolute)


def scaled_length(length: float, factor: float) -> float:
    """Use page-point precision so previews cannot flip a later SVG rounding tie."""
    value = length * factor
    rounded = round(value, 12)
    # A later inverse scale amplifies the relative error of a tiny pen or glyph.
    return rounded if isclose(value, rounded, rel_tol=1e-12) else value


class BondPen(NamedTuple):
    line: float
    bold: float
    margin: float
    spacing: float

    @classmethod
    def scaled(cls, root: CDXMLRoot, factor: float, bond: Bond | None = None) -> BondPen:
        """Resolve the same effective widths for a new or an existing edge."""
        line = bond.line_width if bond else None
        bold = bond.bold_width if bond else None
        margin = bond.margin_width if bond else None
        spacing = bond.hash_spacing if bond else None
        if margin is None:
            margin = root.margin_width
        return cls(
            scaled_length(line or root.line_width or DEFAULT_LINE_WIDTH, factor),
            scaled_length(bold or root.bold_width or DEFAULT_BOLD_WIDTH, factor),
            scaled_length(1.6 if margin is None else margin, factor),
            scaled_length(spacing or root.hash_spacing or 2.5, factor),
        )


class ShapePen(NamedTuple):
    """The effective stroke and the native widths controlling it."""

    width: float
    line: float | None
    bold: float | None

    @classmethod
    def scaled(
        cls, root: CDXMLRoot, factor: float, native: Graphic | Arrow, *, equilibrium: bool = False
    ) -> ShapePen:
        bold = native.line_type in (LineType.BOLD, LineType.DASHED_BOLD)
        # The ordinary width can still be needed for head dimensions and
        # equilibrium separation when the shaft is drawn with BoldWidth.
        line = None
        if not bold or equilibrium:
            line = scaled_length(native.line_width or root.line_width or DEFAULT_LINE_WIDTH, factor)
        if bold:
            width = scaled_length(
                native.bold_width or root.bold_width or DEFAULT_BOLD_WIDTH, factor
            )
            return cls(width, line, width)
        assert line is not None
        return cls(line, line, None)


def foreground_index(root: CDXMLRoot, page: Page) -> int | None:
    """A sheet can override the default, including with explicit black."""
    index = page.color
    if index is None and not isinstance(page.parent, Table):
        return root.color
    return index


def opacity(value: float | None) -> float:
    return 1.0 if value is None else min(1.0, max(0.0, value))


@dataclass(frozen=True, slots=True)
class GeometryIssue:
    """A placement or drawing diagnostic, associated with the originating OM object."""

    source: CDXMLElement
    message: str


class _Paint(NamedTuple):
    """Two byte encodings of the same CDXML channels, shared by all page views."""

    rounded: str
    truncated: str

    def rgb(self, truncate: bool) -> str:
        return self.truncated if truncate else self.rounded


_BLACK = _Paint("#000000", "#000000")
_WHITE = _Paint("#ffffff", "#ffffff")


class DrawingStyle:
    """Read effective pens, fonts and colors from the OM. Never retain a global cache."""

    def __init__(self, root: CDXMLRoot, *, coords: Coordinates = STORED) -> None:
        self.issues: list[GeometryIssue] = []
        self.root = root
        self.coords = coords
        self.truncate_rgb = False
        self._foreground = _BLACK
        self._colors = {0: _BLACK, 1: _WHITE}
        self._fonts: dict[int, str] = {}
        self._resources()
        self.line_width = self.root.line_width or DEFAULT_LINE_WIDTH
        self.bold_width = self.root.bold_width or DEFAULT_BOLD_WIDTH
        self.spacing = self.root.hash_spacing or 2.5
        margin = self.root.margin_width
        self.margin = margin if margin is not None else 1.6

    @property
    def draft(self) -> bool:
        return not self.coords.present(self.root, BOX)

    @property
    def foreground(self) -> str:
        return self._foreground.rgb(self.truncate_rgb)

    def candidate(self, coords: Coordinates) -> DrawingStyle:
        """Share append-only resource lookups across local measurements."""
        local = copy(self)
        local.coords = coords
        local.issues = []
        local._foreground = self._colors[0]
        return local

    def preserve_resources(self, undo: ExitStack) -> None:
        """Releasing a staged ID also releases any lookup made through that ID."""
        undo.callback(self._truncate_resources, len(self._colors), len(self._fonts))

    def _truncate_resources(self, colors: int, fonts: int) -> None:
        for rows, length in ((self._colors, colors), (self._fonts, fonts)):
            while len(rows) > length:
                rows.popitem()

    def for_page(self, page: Page) -> DrawingStyle:
        """Inherit the document foreground on a sheet, or the parent sheet's in a cell."""
        local = copy(self)
        with self.reading(page):
            color = foreground_index(self.root, page)
            local._foreground = self._paint(page, color)
        return local

    def issue(self, source: CDXMLElement, message: str) -> None:
        self.issues.append(GeometryIssue(source, message))

    @contextmanager
    def reading(self, source: CDXMLElement) -> Generator[None, None, None]:
        """Report a malformed drawing item without losing other page objects."""
        try:
            yield
        except CDXMLError as error:
            self.issue(source, str(error))

    def _color(self, index: int, row: Color) -> None:
        with self.reading(row):
            channels = [255 * max(0, min(v, 1)) for v in (row.r, row.g, row.b)]
            self._colors[index] = _Paint(
                "#" + "".join(f"{round(v):02x}" for v in channels),
                "#" + "".join(f"{int(v):02x}" for v in channels),
            )

    def _resources(self) -> None:
        with self.reading(self.root):
            for row in self.root.document.colors:
                self._color(self.root.document.__cdxml_index__(row), row)
        with self.reading(self.root):
            for font in self.root.document.fonts:
                with self.reading(font):
                    self.font(font, font.id)

    def color(self, source: CDXMLElement, index: int | None) -> str:
        return self._paint(source, index).rgb(self.truncate_rgb)

    def _paint(self, source: CDXMLElement, index: int | None) -> _Paint:
        if index is None:
            return self._foreground
        # An appended row cannot change any previously bound resource.
        # Resolve it on first use, even in a page measured before insertion.
        if index not in self._colors:
            try:
                row = self.root.document.__cdxml_resource__("color", index)
            except ResourceResolutionError as error:
                if error.reason != "missing":
                    self.issue(source, str(error))
                    return _BLACK
            else:
                if isinstance(row, BuiltinColor):
                    return self._colors[row.index]
                self._color(index, row)
        if index not in self._colors:
            self.issue(source, f"missing color {index}, using black")
        return self._colors.get(index, _BLACK)

    def font(self, source: CDXMLElement, index: int | None) -> str:
        if index is None:
            return "Arial"
        if index not in self._fonts:
            with self.reading(source):
                try:
                    self._fonts[index] = self.root.document.__cdxml_resource__("font", index).name
                except ResourceResolutionError as error:
                    if error.reason == "ambiguous":
                        # Never elect one of several definitions by document order.
                        self.issue(source, f"{error}, using Arial")
                        self._fonts[index] = "Arial"
        if index not in self._fonts:
            self.issue(source, f"missing font {index}, using Arial")
        return self._fonts.get(index, "Arial")
