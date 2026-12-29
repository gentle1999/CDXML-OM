"""Bidirectional mapping between logical text spans and retained native runs."""

from __future__ import annotations

from collections.abc import Iterator
from itertools import groupby
from typing import NamedTuple

from cdxml_om._generated.creation import TextRunValues
from cdxml_om._generated.models import Node, Text, TextRun
from cdxml_om.core.errors import ResourceResolutionError
from cdxml_om.geometry.coordinates.state import Parameter
from cdxml_om.geometry.operations.context import FollowerTarget, RetainedRuns
from cdxml_om.geometry.style import opacity, scaled_length
from cdxml_om.geometry.text.runs import SYMBOL_CODEPOINTS
from cdxml_om.geometry.text.styles import default_face, has_run_colors, inherited_face, styles

from ..style import RGB, FontFace, Lettering, Script, Span, align_spans
from . import bounds, lettering
from .context import Projection
from .inputs import RUN_FACE

_SYMBOL_CODES = {chr(greek): chr(code) for code, greek in SYMBOL_CODEPOINTS.items()}


def _family(run: TextRun) -> str:
    """Resolve the effective family even when only a caption or label supplies it."""
    try:
        font = run.font_resource
        if font is None and isinstance(text := run.parent, Text):
            root = text.document.root
            if isinstance(owner := text.parent, Node):
                font = (
                    text.label_font_resource
                    or owner.label_font_resource
                    or root.label_font_resource
                )
            else:
                font = text.caption_font_resource or root.caption_font_resource
    except ResourceResolutionError:
        # Keep an unresolved font ID untouched for the native validator.
        return "Arial"
    return font.name if font and font.name else "Arial"


def run_size(base: float, ratio: float) -> float:
    """Scale each glyph run from the same physical base on create and update."""
    return scaled_length(base, ratio) if ratio != 1 else base


class _Piece(NamedTuple):
    value: str
    font: str
    face: int
    color: RGB | None
    ratio: float
    opacity: float

    @property
    def decoded(self) -> str:
        return self.value.translate(SYMBOL_CODEPOINTS) if self.font == "Symbol" else self.value

    def create(self, ctx: Projection, text: Text, size: float) -> TextRunValues:
        return TextRunValues(
            content=self.value,
            color=text.color if self.color is None else ctx.color(self.color),
            size=run_size(size, self.ratio),
            face=self.face,
            font_id=ctx.font(self.font),
            alpha=self.opacity if self.opacity != 1 else None,
        )


def _face(style: Lettering, span: Span, formula: bool = False) -> int:
    face = FontFace.BOLD if style.bold or span.bold else FontFace.REGULAR
    if span.underline:
        face |= FontFace.UNDERLINE
    if style.italic or span.italic:
        face |= FontFace.ITALIC
    if span.script is Script.SUPER:
        face |= FontFace.SUPER
    elif span.script is Script.SUB:
        face |= FontFace.SUB
    elif formula or span.script is Script.FORMULA:
        face |= FontFace.CHEMICAL
    return int(face)


def _encode(style: Lettering, span: Span, *, formula: bool = False) -> Iterator[_Piece]:
    face = _face(style, span, formula)
    if span.font:
        value = span.text
        if span.font == "Symbol":
            value = "".join(_SYMBOL_CODES.get(c, c) for c in value)
        yield _Piece(value, span.font, face, span.color, span.size_ratio, span.opacity)
        return
    for symbol, chars in groupby(span.text, key=_SYMBOL_CODES.__contains__):
        value = "".join(_SYMBOL_CODES[c] if symbol else c for c in chars)
        yield _Piece(
            value, "Symbol" if symbol else "Arial", face, span.color, span.size_ratio, span.opacity
        )


def matches_formula(text: Text, style: Lettering, size: float) -> bool:
    """Check that regenerating these glyphs would preserve every visual override."""
    pieces = tuple(part for span in style.spans for part in _encode(style, span, formula=True))
    if len(pieces) != len(text.runs):
        return False
    return all(
        part.value == run.content
        and part.font == _family(run)
        and part.face == run.face
        and run.color == text.color
        and run.alpha is None
        and run.size == run_size(size, part.ratio)
        and managed(run)
        for part, run in zip(pieces, text.runs, strict=True)
    )


def create(ctx: Projection, text: Text, style: Lettering, size: float, *, formula: bool) -> None:
    rows = [
        part.create(ctx, text, size)
        for span in style.spans
        for part in _encode(style, span, formula=formula)
    ]
    text.runs.create_many(rows)
    if not formula:
        lettering.remember(ctx, text, style)


def read(text: Text, ctx: Projection) -> tuple[Span, ...]:
    """Recover printable content independently of position or parent membership."""
    parts: list[Span] = []
    parent = text.parent
    local = not isinstance(parent, Node) and has_run_colors(text)
    for run, style in styles(text, parent if isinstance(parent, Node) else None):
        if not run.content:
            continue
        value = run.content
        family = _family(run)
        if family == "Symbol":
            value = value.translate(SYMBOL_CODEPOINTS)
        automatic = (family == "Arial" and not any(c in _SYMBOL_CODES for c in value)) or (
            family == "Symbol" and all(c in _SYMBOL_CODES for c in value)
        )
        face = FontFace(style.face)
        rise = face & FontFace.CHEMICAL
        script = {
            FontFace.SUB: Script.SUB,
            FontFace.SUPER: Script.SUPER,
            FontFace.CHEMICAL: Script.FORMULA,
        }.get(rise, Script.BASE)
        explicit = run.color is not None or local
        color = ctx.ink(run) if explicit and run.color != text.color else None
        parts.append(
            Span(
                value,
                script,
                bool(face & FontFace.ITALIC),
                color,
                bold=bool(face & FontFace.BOLD),
                font=None if automatic else family,
                underline=bool(face & FontFace.UNDERLINE),
                opacity=opacity(run.alpha),
            )
        )
    return tuple(parts)


def managed(run: TextRun) -> bool:
    """Only ordinary runs without external markup may be removed completely."""
    return not (run.face or 0) & ~int(
        FontFace.BOLD | FontFace.ITALIC | FontFace.CHEMICAL
    ) and not run.has_extra_data(
        TextRun.content.property_id,
        TextRun.size.property_id,
        TextRun.color.property_id,
        TextRun.font_id.property_id,
        TextRun.face.property_id,
    )


def _native(style: Lettering, span: Span, group: tuple[TextRun, ...]) -> Iterator[_Piece]:
    for run in group:
        yield _Piece(
            run.content, _family(run), _face(style, span), span.color, span.size_ratio, span.opacity
        )


def _revised(
    previous: Lettering, style: Lettering, groups: tuple[tuple[TextRun, ...], ...]
) -> Iterator[_Piece]:
    """Preserve the input encoding of unchanged spans and literal Unicode runs."""
    old = tuple(s.text for s in previous.spans)
    new = tuple(s.text for s in style.spans)
    for start, stop, first, last in align_spans(old, new):
        for i in range(first, last):
            span = style.spans[i]
            prior = start + i - first
            if prior < stop and old[prior] == span.text and previous.spans[prior].font == span.font:
                yield from _native(style, span, groups[prior])
                continue
            yield from _encode(style, span)


def _changed_face(
    ctx: Projection, text: Text, run: TextRun, mask: int, requested: int
) -> int | None:
    ctx.require_inputs(RUN_FACE)
    # A script uses two bits. Change them together, leaving other font flags alone.
    if mask & FontFace.CHEMICAL:
        mask |= int(FontFace.CHEMICAL)
    # Apply the delta to the inherited face too. An explicit zero cancels
    # a document or caption default without clearing unrelated bits.
    fallback = default_face(run, inherited_face(text.caption_face, ctx.doc.root.caption_face))
    face = run.face if run.face is not None else fallback
    target = (face & ~mask) | (requested & mask)
    inherited = ctx.inherited_face is not None and ctx.inherited_face(run)
    if inherited and target == fallback:
        return None
    return target


def _pieces(
    rows: tuple[TextRun, ...], previous: Lettering, style: Lettering
) -> tuple[tuple[_Piece, ...], tuple[_Piece, ...]]:
    groups = lettering.partition(rows, previous.spans)
    before = tuple(
        part
        for span, group in zip(previous.spans, groups, strict=True)
        for part in _native(previous, span, group)
    )
    after = tuple(_revised(previous, style, groups))
    return before, after


def retained(
    ctx: Projection, text: Text, previous: Lettering, style: Lettering
) -> FollowerTarget | None:
    """Bind a replacement only while every aligned run keeps its original owner."""
    rows = lettering.visible(text)
    frame = bounds.anchored(text, style.paragraph.margins)
    if frame is None or lettering.requires_marker(text, style, len(rows)):
        return None
    before, after = _pieces(rows, previous, style)
    if len(before) != len(after) or any(
        stop - start != last - first
        for start, stop, first, last in align_spans(
            tuple(p.decoded for p in before), tuple(p.decoded for p in after)
        )
    ):
        return None
    changes: list[tuple[TextRun, str]] = []
    parameters: list[Parameter] = []
    for run, old, new in zip(rows, before, after, strict=True):
        if old.font != new.font or old.opacity != new.opacity or old.color != new.color:
            return None
        if old.value != new.value:
            changes.append((run, new.value))
        if mask := old.face ^ new.face:
            target = _changed_face(ctx, text, run, mask, new.face)
            parameters.append(Parameter(run, TextRun.face.property_id, target))
    if not changes and not parameters:
        return None
    return frame._replace(relabel=RetainedRuns(text, tuple(changes)), parameters=tuple(parameters))


def _write(
    ctx: Projection, text: Text, run: TextRun, old: _Piece, new: _Piece, changed_ink: bool
) -> None:
    if old.value != new.value:
        run.content = new.value
    if old.font != new.font:
        run.font_id = ctx.font(new.font)
    if old.opacity != new.opacity:
        run.alpha = new.opacity
    if mask := old.face ^ new.face:
        run.face = _changed_face(ctx, text, run, mask, new.face)
    if old.color != new.color:
        run.color = text.color if new.color is None else ctx.color(new.color)
    elif changed_ink:
        if new.color is None and run.color is not None:
            run.color = text.color
        elif new.color is not None and run.color is None:
            run.color = ctx.color(new.color)


def update(ctx: Projection, text: Text, previous: Lettering, style: Lettering, size: float) -> None:
    """Patch matching runs in place. Keep neighbouring XML and extension attributes."""
    rows = lettering.visible(text)
    if style.spans == previous.spans and (style.bold, style.italic, style.color) == (
        previous.bold,
        previous.italic,
        previous.color,
    ):
        return
    before, after = _pieces(rows, previous, style)
    for start, stop, first, last in align_spans(
        tuple(p.decoded for p in before), tuple(p.decoded for p in after)
    ):
        count = min(stop - start, last - first)
        for i in range(count):
            _write(
                ctx,
                text,
                rows[start + i],
                before[start + i],
                after[first + i],
                style.color != previous.color,
            )
        for run in rows[start + count : stop]:
            if managed(run):
                text.runs.remove(run)
            else:
                # Retain opaque attributes. OM refuses to erase nested mixed content.
                run.content = ""
        if first + count < last:
            values = [p.create(ctx, text, size) for p in after[first + count : last]]
            if stop < len(rows):
                ctx.doc.__cdxml_insert_runs__(text, rows[stop], values)
            else:
                text.runs.create_many(values)
                ctx.relations.appended_runs(text)
    lettering.remember(ctx, text, style)
