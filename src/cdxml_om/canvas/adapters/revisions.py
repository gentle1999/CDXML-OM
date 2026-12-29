"""Immutable views of a retained projection, with one lock per history."""

from __future__ import annotations

from collections.abc import Callable, Generator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Literal, TypeAlias
from weakref import ref

from cdxml_om.core.document import CDXMLDocument
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.handles import LiveHandle
from cdxml_om.core.transactions import Access, Caller

from .exchange import flatten_reaction_groups

Frame: TypeAlias = Literal["page", "auto", "content"]


@dataclass(frozen=True, slots=True)
class LayoutStats:
    """Logical inputs actually submitted by the last request, before native fan-out."""

    revision: int = 0
    pages: tuple[int, ...] = ()
    controls: int = 0
    additions: int = 0


@dataclass(slots=True)
class _Borrow:
    """An undo log can end the loan without keeping a discarded reader alive."""

    document: CDXMLDocument | None


class Drawing(LiveHandle):
    """A solved revision, isolated from further canvas edits. Both exports use this OM."""

    __cdxml_copy_hint__ = "Use drawing.to_document() to obtain an independent editable document."

    def __init__(
        self, document: CDXMLDocument, boxes: tuple[BoundingBox, ...], revision: int
    ) -> None:
        """Capture a caller-owned document. It can continue to change independently."""
        branch = document.copy()
        branch.mark_generator()
        self._bind(branch, tuple(boxes), revision, RLock(), None, None)

    @classmethod
    def __cdxml_borrow__(
        cls,
        document: CDXMLDocument,
        boxes: tuple[BoundingBox, ...],
        revision: int,
        *,
        history: RLock,
        rollback: ExitStack | None,
        access: ref[Access[Drawing]] | None,
    ) -> Drawing:
        """A session pins its previous view before any edit to this private projection."""
        view = cls.__new__(cls)
        view._bind(document, boxes, revision, history, rollback, access)
        return view

    def _bind(
        self,
        document: CDXMLDocument,
        boxes: tuple[BoundingBox, ...],
        revision: int,
        history: RLock,
        rollback: ExitStack | None,
        access: ref[Access[Drawing]] | None,
    ) -> None:
        self._access = access
        self._live = _Borrow(document)
        self._source: CDXMLDocument | Callable[[], CDXMLDocument] | None = None
        if rollback is not None:
            # A draft needs its version before it can escape. Rollback cannot
            # depend on being able to call the solver or snapshot builder.
            self._source = document.__cdxml_snapshot__()
            rollback.callback(setattr, self._live, "document", None)
        self._history = history
        self._reader = RLock()
        self._owner = Caller()
        self._frames = boxes
        self._revision = revision

    @property
    def revision(self) -> int:
        return self._revision

    @property
    def _document(self) -> CDXMLDocument:
        if self._live.document is not None:
            return self._live.document
        assert self._source is not None
        if not isinstance(self._source, CDXMLDocument):
            self._source = self._source()
        return self._source

    def _detach(self) -> None:
        if self._source is None:
            self._source = self._document.__cdxml_snapshot__()
        self._live.document = None

    def detach(self) -> None:
        """Pin one read version. Build an independent index only if it is read again."""
        with ExitStack() as release:
            try:
                release.enter_context(self._history)
                self._detach()
            finally:
                release.close()

    @contextmanager
    def _read(self) -> Generator[CDXMLDocument, None, None]:
        """Resolve a version before releasing its history to the next writer.

        Ordinary synchronous exports can borrow the live OM. A reader on a
        different thread or task takes a private branch so the writer can keep editing
        while that reader renders. Serialize lazy cache fills on this view only.
        """
        with ExitStack() as release:
            try:
                # An already built private branch no longer depends on the
                # history lock, even while another thread publishes a change.
                if isinstance(self._source, CDXMLDocument):
                    release.enter_context(self._reader)
                    yield self._source
                    return
                release.enter_context(self._history)
                if not self._owner.local:
                    self._detach()
                document = self._document
                if self._live.document is None:
                    release.close()
                    release.enter_context(self._reader)
                elif self._access is not None and (access := self._access()) is not None:
                    access.borrow(release)
                yield document
            finally:
                # Keep the outer stack armed across interrupted lock release.
                release.close()

    def to_document(self, *, flatten_reactions: bool = False) -> CDXMLDocument:
        """Copy the snapshot, optionally promoting reaction participants to the page."""
        with self._read() as document:
            result = document.copy()
        if flatten_reactions:
            flatten_reaction_groups(result)
        return result

    def to_cdxml(self, *, flatten_reactions: bool = False) -> str:
        if flatten_reactions:
            return self.to_document(flatten_reactions=True).to_string()
        with self._read() as document:
            return document.to_string()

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
        with self._read() as document:
            if not 1 <= page <= len(self._frames):
                raise ValueError(f"page {page} is unavailable")
            return document.to_svg(
                page=page,
                padding=padding,
                frame=self._frames[page - 1] if frame == "page" else frame,
                strict=strict,
                raster_size=raster_size,
                transparent_background=transparent_background,
                source_color_space=source_color_space,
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
        target = Path(path)
        match target.suffix.lower():
            case ".svg":
                if flatten_reactions:
                    raise ValueError("flatten_reactions applies only to CDXML output")
                content = self.to_svg(
                    page=page,
                    raster_size=raster_size,
                    transparent_background=transparent_background,
                    source_color_space=source_color_space,
                    frame=frame,
                    padding=padding,
                    strict=strict,
                )
            case ".cdxml":
                content = self.to_cdxml(flatten_reactions=flatten_reactions)
            case _:
                raise ValueError("expected a .cdxml or .svg file")
        target.write_text(content, encoding="utf-8")
