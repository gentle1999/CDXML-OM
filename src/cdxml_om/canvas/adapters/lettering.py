"""Keep span boundaries and style ownership when a native run is ambiguous.

Only the run partition and override flags need supplemental information.
All characters, script positions, colours and faces come from the native runs.
"""

from __future__ import annotations

import re
from dataclasses import replace

from cdxml_om._generated.creation import TextValues
from cdxml_om._generated.enums import CaptionJustification, Justification
from cdxml_om._generated.models import Text, TextRun
from cdxml_om.core.errors import MutationError
from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.values import CaptionLineHeight, LineHeightMode
from cdxml_om.geometry.coordinates import GeometryModel
from cdxml_om.geometry.coordinates.bindings import POSITION
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.style import DrawingStyle, opacity
from cdxml_om.geometry.text.metrics import box_baseline_offset, measure_text
from cdxml_om.geometry.text.runs import SYMBOL_CODEPOINTS
from cdxml_om.geometry.text.styles import styles

from ..coordinates import Point
from ..style import RGB, Align, Leading, Lettering, Paragraph, Span, TextFlow, TextStyle
from . import bounds
from .appearance import cm
from .context import CaptionAlignment, Projection, pt
from .roles import Hint, has_hint, hint

_PART = re.compile(r"([1-9][0-9]{0,8})(i?)(c?)(b?)(f?)")
_GREEK = frozenset(map(chr, SYMBOL_CODEPOINTS.values()))
_MODES = {
    (False, False): "plain",
    (False, True): "italic",
    (True, False): "bold",
    (True, True): "bold-italic",
}


def _height(raw: CaptionLineHeight | None) -> float | Leading:
    if isinstance(raw, (int, float)) and raw > 0:
        return cm(raw)
    return Leading.AUTO if raw is LineHeightMode.AUTO else Leading.VARIABLE


def _native_height(value: float | Leading, fractional: bool) -> CaptionLineHeight:
    if isinstance(value, Leading):
        return LineHeightMode(value.value)
    return pt(value) if fractional else max(1, round(pt(value)))


def paragraph(text: Text) -> Paragraph:
    """A saved frame can reserve extra space and determine the baseline pitch."""
    height = text.line_height or text.caption_line_height or text.document.root.caption_line_height
    padding = None
    if (box := text.bounding_box) and (ink := measure_text(text)):
        padding = bounds.margins(box, ink)
    default_flow = None
    if text.is_explicit(Text.caption_justification):
        default_flow = TextFlow[text.caption_justification.name]
    default_leading = text.caption_line_height
    return Paragraph(
        wraps=text.line_starts or (),
        leading=_height(height),
        fractional_leading=isinstance(height, float) or isinstance(default_leading, float),
        explicit_leading=text.is_explicit(Text.line_height),
        justified=text.justification is Justification.FULL,
        opacity=opacity(text.alpha),
        margins=padding,
        chemical=text.interpret_chemically if text.is_explicit(Text.interpret_chemically) else None,
        wrap_width_cm=cm(text.word_wrap_width) if text.word_wrap_width is not None else None,
        default_flow=default_flow,
        default_leading=_height(default_leading) if default_leading is not None else None,
        label_size_cm=cm(text.label_size) if text.label_size is not None else None,
        caption_size_cm=cm(text.caption_size) if text.caption_size is not None else None,
    )


def caption_fields(style: Lettering | TextStyle, inherited: CaptionLineHeight | None) -> TextValues:
    """Solve effective typography and paragraph fallbacks as independent inputs."""
    value = style.paragraph
    row = TextValues(justification=Justification[style.align.name])
    if value.justified and style.align is Align.LEFT:
        row["justification"] = Justification.FULL
    if value.label_size_cm is not None:
        row["label_size"] = pt(value.label_size_cm)
    if value.caption_size_cm is not None:
        row["caption_size"] = pt(value.caption_size_cm)
    if value.wraps:
        row["line_starts"] = value.wraps
    if value.default_flow is not None:
        row["caption_justification"] = CaptionJustification[value.default_flow.name]
    if value.default_leading is not None:
        row["caption_line_height"] = _native_height(value.default_leading, value.fractional_leading)
    if value.explicit_leading or value.leading != value.default_leading:
        height = _native_height(value.leading, value.fractional_leading)
        if height is not LineHeightMode.VARIABLE:
            row["line_height"] = height
        elif value.default_leading is not None or inherited not in (None, LineHeightMode.VARIABLE):
            row["caption_line_height"] = height
    if value.opacity != 1:
        row["alpha"] = value.opacity
    if value.chemical is not None:
        row["interpret_chemically"] = value.chemical
    if value.wrap_width_cm is not None:
        row["word_wrap_width"] = pt(value.wrap_width_cm)
    return row


def alignment_input(style: TextStyle | Lettering, box: bool) -> CaptionAlignment:
    anchored = box and style.align is Align.LEFT and style.paragraph.margins is not None
    return (None, None) if anchored else (style.align, style.paragraph.default_flow)


def update_caption(
    ctx: Projection, text: Text, previous: TextStyle, style: Lettering, *, box: bool
) -> None:
    """Commit the affected subset of the same values used for a new caption."""
    before, after = previous.paragraph, style.paragraph
    inherited = text.document.root.caption_line_height
    new = caption_fields(style, inherited)
    # An imported caption can have only an inherited alignment. A new default
    # must not move the visible anchor recovered into the logical style.
    start = alignment_input(previous, box)
    end = alignment_input(style, box)
    if start != end or before.justified != after.justified:
        target = new.get("justification")
        if ctx.caption_origin and before.justified == after.justified:
            original, stored = ctx.caption_origin(text, start)
            if original == end:
                target = stored
            elif start[0] == end[0] and stored is not None:
                target = text.justification
        elif start[0] == end[0] and text.is_explicit(Text.justification):
            target = text.justification
        # The field accessor also returns the DTD default when the attribute
        # is absent. Only an explicit Left overrides a new paragraph default.
        current = text.justification if text.is_explicit(Text.justification) else None
        if current != target:
            text.justification = target
    if before.label_size_cm != after.label_size_cm:
        text.label_size = new.get("label_size")
    if before.caption_size_cm != after.caption_size_cm:
        text.caption_size = new.get("caption_size")
    if before.wraps != after.wraps:
        text.line_starts = new.get("line_starts")
    if before.default_flow != after.default_flow:
        text.caption_justification = new.get("caption_justification")
    if (
        before.leading != after.leading
        or before.default_leading != after.default_leading
        or before.fractional_leading != after.fractional_leading
        or before.explicit_leading != after.explicit_leading
    ):
        # Equal leading and default leading need only one field on creation. A
        # retained caption can still have an explicit override of the old default.
        if text.line_height != new.get("line_height"):
            text.line_height = new.get("line_height")
        if text.caption_line_height != new.get("caption_line_height"):
            text.caption_line_height = new.get("caption_line_height")
    if before.opacity != after.opacity:
        text.alpha = new.get("alpha")
    if before.chemical != after.chemical:
        text.interpret_chemically = new.get("interpret_chemically")
    if before.wrap_width_cm != after.wrap_width_cm:
        text.word_wrap_width = new.get("word_wrap_width")


def frame(
    text: Text,
    value: Paragraph,
    *,
    baseline: Point | None = None,
    at: Point | None = None,
) -> BoundingBox | None:
    """Resolve the signed margins once against the final text metrics."""
    style = None
    if baseline is not None:
        # A placement box supplies the origin separately. Measure its extent
        # in local axes so translated edges cannot alter a glyph's advance.
        at = (0.0, 0.0)
    if at is not None:
        placement = GeometryModel()
        placement.set(text, POSITION, Point2D(*at))
        style = DrawingStyle(text.document.root, coords=placement)
    if value.margins is None or (measured := measure_text(text, style=style)) is None:
        return None
    box = bounds.expand(measured, value.margins)
    if baseline is None:
        return box
    # A placement box owns the baseline independently of its measured extent.
    offset = box_baseline_offset(styles(text, None))
    start = Vec(*baseline).displaced(offset * -1)
    end = start.displaced(Vec(box.right - box.left, box.bottom - box.top))
    return BoundingBox(start.x, start.y, end.x, end.y)


def visible(text: Text) -> tuple[TextRun, ...]:
    """Empty runs retain their XML identity but occupy no logical character."""
    return tuple(row for row in text.runs if row.content)


def partition(
    rows: tuple[TextRun, ...], spans: tuple[Span, ...]
) -> tuple[tuple[TextRun, ...], ...]:
    """Match native runs to spans. Symbol substitutions are one character each."""
    groups: list[tuple[TextRun, ...]] = []
    stop = 0
    for span in spans:
        start = stop
        length = len(span.text)
        while length > 0 and stop < len(rows):
            length -= len(rows[stop].content)
            stop += 1
        if length:
            raise MutationError("text changed across an existing span boundary")
        groups.append(rows[start:stop])
    if stop != len(rows):
        raise MutationError("unmatched native text runs")
    return tuple(groups)


def requires_marker(text: Text, style: Lettering, count: int) -> bool:
    """Whole-caption flags and per-span overrides may need a grouping record."""
    spans = style.spans
    return not (
        len(spans) == count
        and not any(s.font in ("Arial", "Symbol") for s in spans)
        and not any(s.color == style.color for s in spans)
        and not (style.italic and any(s.italic for s in spans))
        and not all(s.italic for s in spans)
        and not (style.bold and any(s.bold for s in spans))
        and not all(s.bold for s in spans)
        and not has_hint(text, Hint.LETTERING)
    )


def remember(ctx: Projection, text: Text, style: Lettering) -> None:
    spans = style.spans
    rows = visible(text)
    if not requires_marker(text, style, len(rows)):
        return
    tokens = [_MODES[style.bold, style.italic]]
    for span, group in zip(spans, partition(rows, spans), strict=True):
        italic = "i" if span.italic else ""
        color = "c" if span.color is not None else ""
        bold = "b" if span.bold else ""
        font = "f" if span.font is not None else ""
        tokens.append(f"{len(group)}{italic}{color}{bold}{font}")
    ctx.relations.set_value(text, Hint.LETTERING, " ".join(tokens))


def _group(
    marker: str, parts: tuple[Span, ...], ink: RGB
) -> tuple[tuple[Span, ...], bool, bool] | None:
    mode, _, groups = marker.partition(" ")
    if mode not in _MODES.values():
        return None
    global_italic = mode in ("italic", "bold-italic")
    global_bold = mode in ("bold", "bold-italic")
    spans: list[Span] = []
    index = 0
    for field in groups.split():
        match = _PART.fullmatch(field)
        if not match:
            return None
        stop = index + int(match[1])
        if stop > len(parts):
            return None
        chunk = parts[index:stop]
        head = chunk[0]
        italic, color = bool(match[2]), bool(match[3])
        bold = bool(match[4])
        font = head.font
        if match[5] and font is None:
            # The native family equals the automatic substitution. Preserve
            # an explicitly selected family for later edits of the content.
            font = "Symbol" if head.text[0] in _GREEK else "Arial"
        # Ignore stale hints after native editing. Never merge runs whose
        # effective style would be altered by the proposed partition.
        if (
            head.italic != (global_italic or italic)
            or head.bold != (global_bold or bold)
            or (not color and head.color is not None)
            or any(replace(p, text=head.text) != head for p in chunk[1:])
        ):
            return None
        spans.append(
            replace(
                head,
                text="".join(p.text for p in chunk),
                italic=italic,
                bold=bold,
                font=font,
                color=(head.color or ink) if color else None,
            )
        )
        index = stop
    return (tuple(spans), global_bold, global_italic) if index == len(parts) else None


def restore(
    text: Text, parts: tuple[Span, ...], ink: RGB, *, caption: bool
) -> tuple[tuple[Span, ...], bool, bool]:
    if marker := hint(text, Hint.LETTERING):
        if grouped := _group(marker, parts, ink):
            return grouped
    bold = caption and bool(parts) and all(s.bold for s in parts)
    italic = caption and bool(parts) and all(s.italic for s in parts)
    if bold or italic:
        parts = tuple(
            replace(s, bold=s.bold and not bold, italic=s.italic and not italic) for s in parts
        )
    return parts, bold, italic
