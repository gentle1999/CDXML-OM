"""Measure edited rich text at its own baseline before rotating the frame."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from itertools import groupby
from unicodedata import combining, east_asian_width

from cdxml_om._generated.enums import Justification, LabelJustification
from cdxml_om._generated.models import Node, Text, TextRun
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.values import LineHeightMode
from cdxml_om.geometry.primitives import Vec, anchor_frame, rotated, union
from cdxml_om.geometry.text.styles import RunStyle, alignment_of, arial_advance

from ..style import DrawingStyle
from .runs import Span, hydrogen_parts, lines


@dataclass(frozen=True, slots=True)
class TextLine:
    origin: Vec
    anchor: Justification
    spans: list[Span]
    stacked: bool = False

    @property
    def ink(self) -> BoundingBox:
        return line_ink(self.origin, self.anchor, self.spans)

    def right_index_x(self, center: Vec) -> float:
        """Scale a legacy one-digit index about its saved attachment glyph."""
        x = self.origin.x
        if self.anchor != Justification.RIGHT or len(self.spans) != 2:
            return x
        base, index = self.spans
        if (
            len(base.text) != 1
            or base.shift
            or len(index.text) != 1
            or not index.face & 32
            or not index.text.isdigit()
            or base.font != "Arial"
            or index.font != "Arial"
        ):
            return x
        full = arial_advance(index.text, index.size, bold=bool(index.face & 1))
        advance = arial_advance(index.text, index.em, bold=bool(index.face & 1))
        start = arial_advance(base.text, base.em, bold=bool(base.face & 1)) / 2
        if abs(x - center.x - full / 2) < 0.03:
            return center.x + advance / 2
        if abs(x - center.x - start - full) < 0.03:
            return center.x + start + advance
        return x


def anchor_fraction(anchor: Justification) -> float:
    return {Justification.LEFT: 0.0, Justification.CENTER: 0.5, Justification.RIGHT: 1.0}[anchor]


def line_ink(origin: Vec, anchor: Justification, spans: list[Span]) -> BoundingBox:
    width = sum(s.width for s in spans)
    left = origin.x - anchor_fraction(anchor) * width
    return BoundingBox(
        left,
        origin.y + min(s.shift - s.em * 0.72 for s in spans),
        left + width,
        origin.y + max(s.shift for s in spans),
    )


# Ascent + descent + line gap in 1/2048 em, measured from successive native
# baselines. A saved caption box can include extra space above and below.
_LINE_PITCH = {
    "Arial": 2355,
    "Times New Roman": 2355,
    "Georgia": 2327,
    "Symbol": 2048,
    "Arial Black": 2888,
    "Courier New": 2320,
}


def _auto_step(origin: Vec, content: list[list[Span]], size: float, box: BoundingBox) -> float:
    """Recover the fractional baseline pitch of a saved, uniformly spaced caption."""
    if (
        len(content) > 1
        # Blank paragraphs still occupy one line in a saved caption.
        and content[0]
        and content[-1]
        and all(max(s.size for s in row) == size for row in content if row)
        and box.left - 0.05 <= origin.x <= box.right + 0.05
        and 0.7 * size <= origin.y - box.top <= 1.2 * size
    ):
        # The saved frame includes one ascent and descent per line. Reject
        # stale frames, e.g. after a label is edited to add a hard break.
        pitch = (box.bottom - box.top) / len(content)
        if size <= pitch <= 1.6 * size and pitch > origin.y - box.top:
            # The saved extent of a caption with blank paragraphs may include
            # extra leading. ChemDraw lays out those rows using the font's
            # ascent, descent and line gap. Arial and Times New Roman share
            # the same total in their horizontal metrics tables.
            font_pitch = size * 2355 / 2048
            if (
                not all(content)
                and abs(font_pitch - pitch) < 0.035 * size
                and all(s.font in ("Arial", "Times New Roman") for row in content for s in row)
            ):
                return font_pitch
            return pitch
    return size * 1.3


def stack_starts(symbol: list[Span], suffix: list[Span], *, above: bool) -> tuple[int, int]:
    """Native offsets include separators that are absent from the displayed formula."""
    first, second = (suffix, symbol) if above else (symbol, suffix)
    split = sum(len(s.text) for s in first) + 1
    return split, split + sum(len(s.text) for s in second) + int(above)


def _stacked_formula(
    text: Text,
    node: Node,
    origin: Vec,
    content: list[list[Span]],
) -> tuple[TextLine, TextLine] | None:
    # ChemDraw counts a separator in LineStarts but omits it from the
    # runs. Require a complete matching formula and both native offsets.
    if (
        not text.line_starts
        or text.label_alignment not in (LabelJustification.ABOVE, LabelJustification.BELOW)
        # Keep literal breaks inside a hand-edited label. An older NH can
        # instead have both offsets at or beyond its last character: the
        # display-only separator still stacks H even without NeedsClean.
        or (not node.needs_clean and len(content) > 1)
        or node.isotope
        or not node.num_hydrogens
    ):
        return None
    spans = [span for row in content for span in row]
    parts = hydrogen_parts(node, spans)
    if not parts:
        return None
    symbol, suffix = parts
    above = text.label_alignment is LabelJustification.ABOVE
    first, second = (suffix, symbol) if above else (symbol, suffix)
    starts = tuple(text.line_starts)
    split, stop = stack_starts(symbol, suffix, above=above)
    # Older saved upper labels count only the separator between the rows.
    # Newer exports also count a trailing separator. Both delimit the same
    # two runs, with the element attached on the lower baseline.
    if len(text.plain_text) != sum(len(s.text) for s in spans) or (
        starts != (split, stop) and not (above and starts == (split, stop - 1))
    ):
        return None
    return (
        TextLine(origin, Justification.LEFT, first, stacked=True),
        TextLine(
            origin + Vec(0, stack_pitch(first, second)), Justification.LEFT, second, stacked=True
        ),
    )


def _break_after(left: str, right: str) -> bool:
    # Prefer gaps and punctuation over breaking an identifier. Separators
    # in numeric ranges stay inside the number, as do commas before digits.
    if left in " \t" or (left in ")]" and right in "(["):
        return True
    if left in "-/,." and not right.isdecimal():
        return True
    return east_asian_width(left) == "W" and east_asian_width(right) == "W"


def _wrap(row: list[Span], width: float) -> Iterator[list[Span]]:
    """Reflow one hard line, retaining style boundaries and very long words."""
    if not row:
        yield row
        return
    text = "".join(span.text for span in row)
    source = [span for span in row for _ in span.text]
    offsets = [0.0]
    for char, span in zip(text, source, strict=True):
        offsets.append(offsets[-1] + text_advance(char, span.em, span.font, span.face))
    start = 0
    while start < len(text):
        end = start + 1
        last = start
        while end < len(text):
            if _break_after(text[end - 1], text[end]):
                last = end
            if text[end] != " " and offsets[end + 1] - offsets[start] > width:
                end = last if last > start else end
                break
            end += 1
        yield [
            replace(span, text="".join(text[i] for i in indices))
            for span, indices in groupby(range(start, end), key=source.__getitem__)
        ]
        start = end


def _indentation(content: list[list[Span]], anchor: Justification) -> list[float]:
    """Align ink before trailing spaces without discarding the spaces themselves."""
    if anchor is Justification.LEFT or not any(
        row and row[-1].text.endswith(" ") for row in content
    ):
        return [0.0] * len(content)
    widths: list[float] = []
    spaces: list[float] = []
    for row in content:
        widths.append(sum(text_advance(s.text, s.em, s.font, s.face) for s in row))
        gap = 0.0
        for s in reversed(row):
            end = s.text.rstrip(" ")
            gap += text_advance(s.text[len(end) :], s.em, s.font, s.face)
            if end:
                break
        spaces.append(gap)
    if anchor is Justification.RIGHT:
        return spaces
    # When the widest line has a trailing space, native centered captions
    # also shift the common axis by a quarter of that extra advance.
    outer = max(w + s for w, s in zip(widths, spaces, strict=True))
    inner = max(w - s for w, s in zip(widths, spaces, strict=True))
    return [s / 2 + (outer - inner) / 8 for s in spaces]


def place_lines(
    text: Text,
    node: Node | None,
    origin: Vec,
    anchor: Justification,
    content: list[list[Span]],
    *,
    explicit: bool,
    saved_box: BoundingBox | None = None,
) -> tuple[TextLine, ...]:
    """Assign a baseline to every nonempty row, preserving blank-line offsets."""
    if node is not None and anchor is Justification.LEFT:
        if stacked := _stacked_formula(text, node, origin, content):
            return stacked
    if node is None and (width := text.word_wrap_width) and width > 0:
        content = [line for row in content for line in _wrap(row, width)]
    root = text.document.root
    size = max((s.size for row in content for s in row), default=10.0)
    local = text.label_line_height if node else text.caption_line_height
    height = (
        text.line_height or local or (root.label_line_height if node else root.caption_line_height)
    )
    if height is LineHeightMode.AUTO and isinstance(local, (int, float)):
        height = local
    step = height if isinstance(height, (int, float)) and height > 0 else size * 1.3
    if len(content) > 1 and height is LineHeightMode.AUTO and node is None and explicit:
        spans = [span for row in content for span in row]
        # With native row offsets, the saved frame includes space beyond
        # the first and last baselines. Keep the legacy pitch for a bare
        # frame without line offsets, even after materializing a default font.
        reflow = saved_box is None or text.line_starts or text.word_wrap_width
        if spans and reflow and all(s.font in _LINE_PITCH for s in spans):
            step = max(s.size * _LINE_PITCH[s.font] for s in spans) / 2048
            # Native captions can reserve extra vertical space for
            # scripts (e.g. ΔG with a subscript). Keep the recorded
            # pitch only if all the saved rows are still present.
            if (
                saved_box is not None
                and text.line_starts
                and len(text.line_starts) == len(content)
                and any(s.shift for s in spans)
                and (saved_box.bottom - saved_box.top) / len(content) > step + 0.1 * size
            ):
                step = _auto_step(origin, content, size, saved_box)
        elif saved_box is not None:
            step = _auto_step(origin, content, size, saved_box)
    indent = _indentation(content, anchor)
    return tuple(
        TextLine(origin + Vec(indent[i], i * step), anchor, row)
        for i, row in enumerate(content)
        if row
    )


# Advances in 1/2048 em for Times-compatible faces.
_ROMAN = {
    **dict.fromkeys(" .,", 512),
    **dict.fromkeys("ijlt/:;\\", 569),
    **dict.fromkeys("!frI()-[]", 682),
    **dict.fromkeys("+=<>", 1155),
    "@": 1886,
    "'": 369,
    '"': 836,
    "&": 1593,
    "%": 1706,
    "?": 909,
    "|": 410,
    **dict.fromkeys("s", 797),
    **dict.fromkeys("acez", 909),
    **dict.fromkeys("bdghknopquvxy0123456789", 1024),
    **dict.fromkeys("FS", 1139),
    **dict.fromkeys("ELTZ", 1251),
    **dict.fromkeys("BCR", 1366),
    **dict.fromkeys("J", 797),
    **dict.fromkeys("ADGHKNOQUVXYw", 1479),
    **dict.fromkeys("m", 1593),
    "P": 1139,
    "M": 1821,
    "W": 1933,
}


def text_advance(value: str, size: float, font: str, face: int) -> float:
    """Measure a run in the same units as its em size, without a document."""
    serif = font.startswith(("Times", "Liberation Serif"))
    bold = bool(face & 1)
    width = 0.0
    for char in value:
        if combining(char):
            continue
        if east_asian_width(char) in ("W", "F"):
            width += size
        elif serif:
            width += size * _ROMAN.get(char, 1024) / 2048
        else:
            width += arial_advance(char, size, bold=bold)
    return width


@dataclass(frozen=True, slots=True)
class _Metrics:
    width: float
    top: float
    bottom: float


def _measure(span: Span, label: bool, *, stacked: bool = False) -> _Metrics:
    value, size, face = span.text, span.size, span.face
    bold = bool(face & 1)
    serif = span.font.startswith(("Times", "Liberation Serif"))
    em, shift = span.em, span.shift
    if label:
        # Atom labels use a cap box, including overshoots on round glyphs.
        top = -em * (0.852 if any(c in "COGS" for c in value) else 0.834)
        bottom = em * (0.01 if any(c in "COGS035689" for c in value) else 0)
        # Saved NH2 and NH2+ stacks at 10, 12 and 14 pt pack to the
        # cap extents of the subscript and charge, not the font ascent.
        if stacked and face & 32 and value.isdecimal():
            shift = (0.213 if bold else 0.215) * size
        if stacked and face & 64 and value == "+":
            top = -(0.968 if bold else 0.942) * size - shift
    else:
        # Caption line metrics include accents and descenders, in twips.
        top = -round(em * (18.5 if bold else 17.9)) / 20
        bottom = round(em * (5.36 if serif else 4.91)) / 20
        if face & 32:
            # The subscript baseline lies 1/5 em below the caption baseline.
            shift = 0.2 * size
    return _Metrics(text_advance(value, em, span.font, face), top + shift, bottom + shift)


def stack_pitch(top: list[Span], bottom: list[Span]) -> float:
    """A chemical stack packs the cap boxes, including the subscript on the upper row."""
    return max(_measure(s, True, stacked=True).bottom for s in top) - min(
        _measure(s, True, stacked=True).top for s in bottom
    )


def baseline_offset(size: float) -> Vec:
    """Baseline displacement for a caption positioned by the top left of its box."""
    return Vec(0, size * 0.8)


def box_baseline_offset(runs: Iterable[tuple[TextRun, RunStyle]]) -> Vec:
    """Match layout_lines, where empty runs and line separators produce no glyphs."""
    size = max((style.size for run, style in runs if run.content.strip("\r\n")), default=0.0)
    return baseline_offset(size)


def _text_origin(
    style: DrawingStyle, text: Text, node: Node | None, size: float
) -> tuple[Vec, Justification] | None:
    """Resolve the baseline for both a fresh measurement and a displayed label."""
    if position := style.coords.anchor(text):
        return Vec.of(position), alignment_of(text, node)
    if node is not None and (center := style.coords.anchor(node)):
        return Vec.of(center) + Vec(0, size * 0.39), Justification.CENTER
    if box := style.coords.box(text):
        return Vec(box.left, box.top) + baseline_offset(size), Justification.LEFT
    return None


@dataclass(frozen=True, slots=True)
class TextLayout:
    """Shared baselines and orientation, before choosing frame or contact metrics."""

    origin: Vec
    anchor: Justification
    rows: tuple[TextLine, ...]
    size: float
    angle: float
    explicit: bool


def layout_lines(
    style: DrawingStyle,
    text: Text,
    node: Node | None,
    content: list[list[Span]],
    *,
    saved_pitch: bool = False,
) -> TextLayout | None:
    size = max((s.size for row in content for s in row), default=0.0)
    resolved = _text_origin(style, text, node, size)
    if not resolved:
        return None
    origin, anchor = resolved
    explicit = style.coords.anchor(text) is not None
    # Recover the native multiline pitch only for a retained placement.
    # A new estimate must not feed the previous width or height back into itself.
    angle = style.coords.rotation(text)
    box = style.coords.box(text) if explicit and saved_pitch and not angle else None
    rows = place_lines(text, node, origin, anchor, content, explicit=explicit, saved_box=box)
    if not rows:
        return None
    return TextLayout(origin, anchor, rows, size, angle, explicit)


def measure_frame(text: Text, *, style: DrawingStyle | None = None) -> BoundingBox | None:
    """Compute the frame before any native field rounding or coordinate transform."""
    style = style or DrawingStyle(text.document.root)
    node = text.parent if isinstance(text.parent, Node) else None
    block = layout_lines(style, text, node, lines(style, text, node))
    if block is None:
        return None
    box = measure_rows(block.rows, label=node is not None)
    if block.angle:
        box = rotated(box, block.origin, block.angle)
    return box


def measure_rows(rows: tuple[TextLine, ...], *, label: bool) -> BoundingBox:
    """Unrotated frame of a nonempty placement in the drawing plane."""
    boxes: list[BoundingBox] = []
    for line in rows:
        row = [_measure(span, label, stacked=line.stacked) for span in line.spans]
        width = sum(m.width for m in row)
        left = line.origin.x - width * anchor_fraction(line.anchor)
        y = line.origin.y
        boxes.append(
            BoundingBox(
                left, y + min(m.top for m in row), left + width, y + max(m.bottom for m in row)
            )
        )
    return union(boxes)


def measure_text(text: Text, *, style: DrawingStyle | None = None) -> BoundingBox | None:
    """Estimate a saved CDXML frame at the native editing precision."""
    style = style or DrawingStyle(text.document.root)
    box = measure_frame(text, style=style)
    return anchor_frame(box, style.coords.anchor(text)) if box is not None else None
