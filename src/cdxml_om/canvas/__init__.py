"""Draw on physical pages without specifying any CDXML storage fields."""

from __future__ import annotations

from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from itertools import chain
from pathlib import Path
from typing import Literal, TypeVar
from weakref import ref

from cdxml_om.core.document import CDXMLDocument
from cdxml_om.core.handles import LiveHandle
from cdxml_om.core.transactions import Transaction, Transactions

from .adapters import INPUT_PLANS, Drawing, Frame, LayoutStats, Session
from .adapters.graph import measurements
from .adapters.graph.orientation import choose
from .adapters.graph.sequences import sequence_drawing
from .adapters.illustrations.authoring import make_part, sheet_settings, validate_parts
from .adapters.recovery import __cdxml_open_owned__, template_units
from .adapters.stylesheet import extract_style
from .changes import Journal
from .chemistry import BondKind, BondStyle
from .coordinates import Point, Space, Unit, Units
from .drawing import (
    Component,
    EnergyProfile,
    EquilibriumArrow,
    Group,
    Level,
    Page,
    Text,
    descendants,
)
from .parts import Part, PartKey
from .pens import ArrowStyle, FillStyle, HeadShape, HeadSide, LinePattern, ShaftMark
from .reactions import Reaction
from .shapes import Rectangle, Stroke
from .stereochemistry import AxialWinding, StereoCenter, StereoClass
from .structure import Atom, Bond, Molecule
from .style import Align, FontFace, Leading, Paragraph, Script, Span, TextFlow, sub, sup
from .stylesheet import StyleSettings

H = TypeVar("H", bound=Space | Bond)
R = TypeVar("R")

__all__ = [
    "Align",
    "ArrowStyle",
    "Atom",
    "AxialWinding",
    "Bond",
    "BondKind",
    "BondStyle",
    "Canvas",
    "Component",
    "Drawing",
    "LayoutStats",
    "EnergyProfile",
    "EquilibriumArrow",
    "FillStyle",
    "FontFace",
    "Group",
    "HeadShape",
    "HeadSide",
    "Leading",
    "Level",
    "LinePattern",
    "Molecule",
    "Page",
    "Paragraph",
    "Part",
    "PartKey",
    "Point",
    "Reaction",
    "Rectangle",
    "Script",
    "ShaftMark",
    "Span",
    "StereoCenter",
    "StereoClass",
    "Stroke",
    "StyleSheet",
    "Text",
    "TextFlow",
    "Unit",
    "sub",
    "sup",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class StyleSheet(StyleSettings):
    """A reusable style snapshot with no reference to the source drawing."""

    @classmethod
    def from_document(cls, document: CDXMLDocument) -> StyleSheet:
        """Copy document-level drawing defaults without importing the artwork."""
        return extract_style(cls, document)

    @classmethod
    def from_string(cls, source: str | bytes | bytearray) -> StyleSheet:
        """Read drawing defaults from CDXML text, CDXML bytes or binary CDS bytes."""
        return cls.from_document(CDXMLDocument.__cdxml_style_source__(source))

    @classmethod
    def from_file(cls, path: str | Path) -> StyleSheet:
        """Read a ChemDraw .cds style sheet or extract the defaults from CDXML."""
        return cls.from_document(CDXMLDocument.__cdxml_style_source__(Path(path)))


class Canvas(LiveHandle):
    """A drawing with one or more independent top-left, right-and-down pages."""

    __cdxml_copy_hint__ = "Use Canvas.from_document(canvas.to_document()) to edit a separate copy."

    def __init__(self, *, unit: str = "cm", stylesheet: StyleSheet | None = None) -> None:
        if stylesheet is not None and type(stylesheet) is not StyleSheet:
            raise TypeError("stylesheet must be a StyleSheet")
        self._pages: list[Page] = []
        self._sheets: tuple[Page, ...] = ()
        self._transactions = Transactions(self._edit_scope, self._flush)
        self._session = Session(managed=True, access=self._transactions.access)
        journal = Journal(
            INPUT_PLANS,
            access=ref(self._transactions.access),
            publication=ref(self._session.publication),
        )
        self._units = Units(
            Unit(unit), journal, stylesheet or StyleSheet(), choose, sequence_drawing, measurements
        )

    @classmethod
    def _open(cls, doc: CDXMLDocument, unit: str) -> Canvas:
        # Recover local axes in their canonical units. The display unit must not
        # introduce another conversion into a stored origin or child offset.
        canvas = cls()
        doc.mark_generator()
        projection, canvas._pages, canvas._units = __cdxml_open_owned__(doc, canvas._units)
        canvas._session = Session(
            projection, publication=canvas._session.publication, access=canvas._transactions.access
        )
        canvas.unit = unit
        return canvas

    @classmethod
    def from_document(cls, document: CDXMLDocument, *, unit: str = "cm") -> Canvas:
        """Branch from the document's current typed drawing, including pending edits."""
        return cls._open(document.copy(), unit)

    @classmethod
    def from_string(cls, source: str | bytes | bytearray, *, unit: str = "cm") -> Canvas:
        return cls._open(CDXMLDocument.from_string(source), unit)

    @classmethod
    def from_template(cls, document: CDXMLDocument, *, unit: str = "cm") -> Canvas:
        """Create an empty canvas with the source print layout, palette and drawing defaults.

        No pages, object identities or source document are retained. Use
        from_stylesheet for portable drawing standards without printer settings.
        """
        canvas = cls()
        canvas._units = template_units(document, canvas._units)
        canvas.unit = unit
        return canvas

    @classmethod
    def from_stylesheet(cls, path: str | Path, *, unit: str = "cm") -> Canvas:
        """Start an empty drawing with settings from a .cds file or a CDXML template."""
        return cls(stylesheet=StyleSheet.from_file(path), unit=unit)

    @classmethod
    def from_file(cls, path: str | Path, *, unit: str = "cm") -> Canvas:
        """Open a CDXML drawing or start an empty canvas from a .cds style sheet."""
        if Path(path).suffix.lower() == ".cds":
            return cls.from_stylesheet(path, unit=unit)
        return cls._open(CDXMLDocument.from_file(path), unit)

    def find(self, kind: type[H]) -> tuple[H, ...]:
        """Return logical components across all pages without requesting layout."""
        with self._transactions.access.operation():
            return tuple(
                item
                for page in self.pages
                for item in chain((page,), descendants(page))
                if isinstance(item, kind)
            )

    def get(self, object_id: int) -> Space | Bond | None:
        """Look up a materialized handle, including an imported native identity."""
        with self._transactions.access.operation():
            return self._session.get(object_id)

    def object_id(self, item: Space | Bond) -> int | None:
        """Return the assigned identifier, if this handle has been materialized."""
        with self._transactions.access.operation():
            return self._session.object_id(item)

    @property
    def stylesheet(self) -> StyleSheet:
        """The physical drawing defaults shared by every page and group."""
        return self._units.stylesheet

    @property
    def last_layout(self) -> LayoutStats:
        return self._session.stats

    @property
    def unit(self) -> Unit:
        return self._units.unit

    @unit.setter
    def unit(self, value: str) -> None:
        self._units.unit = value

    @property
    def pages(self) -> tuple[Page, ...]:
        # Page membership is append-only. Reading one page need not copy the book.
        with self._transactions.access.operation():
            if len(self._sheets) != len(self._pages):
                self._sheets = tuple(self._pages)
            return self._sheets

    def part(
        self, kind: str, *children: Part, key: PartKey | None = None, **fields: object
    ) -> Part:
        """Describe one reusable component. Points and boxes use the current canvas unit.

        Use logical keys for links, names for fonts and colours, and the model's
        Python field names. Scalar style parameters use the model's units.
        """
        return make_part(self.unit, kind, children, key, fields)

    def add_page(
        self,
        *,
        width: float,
        height: float,
        parts: Sequence[Part] = (),
        settings: Mapping[str, object] | None = None,
    ) -> Page:
        """Start a page, optionally with explicit sheet settings and self-contained parts."""
        with self._transactions.access.operation():
            options = sheet_settings(self.unit, settings) if settings else ()
            content = tuple(parts)
            if content:
                validate_parts(content)
            page = Page(self._units, width, height, parts=content, settings=options)
            self._units.__cdxml_changes__.append(self._pages, page)
            return page

    @contextmanager
    def _cleanup(self, item: Space) -> Generator[None, None, None]:
        """Isolate a whole command, including any read-back checks, from its caller."""
        if item.units is not self._units or item.sheet not in self.pages:
            raise ValueError("the selection must belong to this canvas")
        item.check_active()
        with self.begin_nested() if self.in_transaction else self.transaction():
            yield

    def clean_up_structure(self, molecule: Molecule, *, bond_length: float | None = None) -> None:
        """Redraw a concrete graph about its current centre, preserving its live handles.

        Requires RDKit. The target median bond length is in canvas units or
        defaults to the active style sheet. Unresolvable stereo aborts the edit.
        """
        from .cleanup.structure import arrange

        with self._cleanup(molecule):
            arrange(molecule, bond_length)

    def clean_up_reaction(self, reaction: Reaction, *, max_width: float | None = None) -> None:
        """Reflow a single step on its page or group without redrawing participants."""
        from .cleanup.reaction import arrange

        with self._cleanup(reaction.group):
            if reaction.group.reaction is not reaction:
                raise ValueError("expected the surface's own reaction step")
            arrange(reaction, max_width=max_width)

    def clean_up_biopolymer(
        self,
        molecule: Molecule,
        *,
        residues_per_line: int | None = None,
        residues_per_block: int | None = None,
    ) -> None:
        """Align contracted residues. Keep termini and hidden definitions attached."""
        from .cleanup.biopolymer import arrange

        with self._cleanup(molecule):
            arrange(molecule, residues_per_line, residues_per_block)

    def to_document(self, *, flatten_reactions: bool = False) -> CDXMLDocument:
        """Copy the document, optionally promoting reactions for ChemDraw exchange."""
        return self._export(None, lambda d: d.to_document(flatten_reactions=flatten_reactions))

    @contextmanager
    def _edit_scope(self, nested: bool) -> Generator[None, None, None]:
        scope = self._session.savepoint if nested else self._session.transaction
        with scope(self._units.__cdxml_changes__) as undo:
            undo.callback(setattr, self._units, "unit", self._units.unit)
            undo.callback(setattr, self, "_sheets", self._sheets)
            yield
            if not nested and self._pages:
                self._flush()

    @property
    def in_transaction(self) -> bool:
        """Whether a unit of work is open on this canvas."""
        return self._transactions.in_transaction

    def begin(self) -> Transaction[Drawing]:
        """Start a transaction immediately. End it with commit() or rollback()."""
        return self._transactions.begin()

    def begin_nested(self) -> Transaction[Drawing]:
        """Open a savepoint without solving or publishing any pending edits.

        Commit merges into the enclosing transaction. Rollback restores the
        handles, bindings and pending edits from entry to the savepoint.
        """
        return self._transactions.begin_nested()

    @property
    def in_nested_transaction(self) -> bool:
        """Whether an explicit savepoint is open in the current transaction."""
        return self._transactions.in_nested_transaction

    def transaction(self) -> AbstractContextManager[Transaction[Drawing]]:
        """Commit a with-block on normal exit or roll back on any exception."""
        return self._transactions.transaction()

    def commit(self) -> None:
        """Merge the current savepoint or publish the root as one revision."""
        self._transactions.commit()

    def rollback(self) -> None:
        """Restore the handles, bindings and pending edits from this level's entry.

        If the originating task or thread has finished, discard all levels
        of the abandoned manual transaction.
        """
        self._transactions.rollback()

    def _flush(self) -> Drawing:
        return self._session.solve(self.pages)

    def _export(self, page: int | None, read: Callable[[Drawing], R]) -> R:
        """An implicit export accepts edits on success. A preview stays private."""
        if self.in_transaction:
            drawing = self._transactions.flush(lambda: self._session.solve(self.pages, page=page))
            # A previously handed-out preview can already be detached. Its
            # history lock then protects the preview alone, not this export.
            with self._transactions.access.operation():
                return read(drawing)
        self._transactions.access.check_publication()
        with self._transactions.access.operation():
            return self._session.request(self.pages, page, read)

    def flush(self) -> Drawing:
        """Solve pending edits. A transaction keeps the result private until commit."""
        return self._transactions.flush()

    def layout(self) -> Drawing:
        """Solve once when several consumers need the same drawing."""
        return self.flush()

    def rebuild(self) -> Drawing:
        """Project every logical page into a blank document without consuming edits.

        Object IDs and resource indices are assigned afresh. Use layout() for
        the source-preserving projection, including unknown XML extensions.
        """
        self._transactions.access.check_publication()
        with self._transactions.access.operation():
            return Session().solve(self.pages)

    def to_cdxml(self, *, flatten_reactions: bool = False) -> str:
        """Keep editable groups by default. Flatten them for a ChemDraw resave."""
        return self._export(None, lambda d: d.to_cdxml(flatten_reactions=flatten_reactions))

    def to_svg(
        self,
        *,
        page: int = 1,
        raster_size: tuple[int, int] | None = None,
        transparent_background: bool = False,
        source_color_space: Literal["srgb", "mac-generic-rgb"] = "srgb",
        frame: Frame = "page",
        padding: float = 0,
        strict: bool = True,
    ) -> str:
        return self._export(
            page,
            lambda drawing: drawing.to_svg(
                page=page,
                raster_size=raster_size,
                transparent_background=transparent_background,
                source_color_space=source_color_space,
                frame=frame,
                padding=padding,
                strict=strict,
            ),
        )

    def save(
        self,
        path: str | Path,
        *,
        page: int = 1,
        raster_size: tuple[int, int] | None = None,
        transparent_background: bool = False,
        source_color_space: Literal["srgb", "mac-generic-rgb"] = "srgb",
        frame: Frame = "page",
        padding: float = 0,
        strict: bool = True,
        flatten_reactions: bool = False,
    ) -> None:
        with self._transactions.access.operation():
            target = Path(path)
            requested = page if target.suffix.lower() == ".svg" else None
        self._export(
            requested,
            lambda drawing: drawing.save(
                target,
                page=page,
                raster_size=raster_size,
                transparent_background=transparent_background,
                source_color_space=source_color_space,
                frame=frame,
                padding=padding,
                strict=strict,
                flatten_reactions=flatten_reactions,
            ),
        )
