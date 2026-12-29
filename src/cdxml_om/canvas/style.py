"""Logical strokes, colours and typography, independent of file-format indices."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from enum import IntFlag, StrEnum
from typing import NamedTuple, TypeAlias

from .bounds import EdgeMargins
from .changes import Control, edit
from .coordinates import Painted, Unit, Units, positive


class FontFace(IntFlag):
    REGULAR = 0
    BOLD = 1
    ITALIC = 2
    UNDERLINE = 4
    SUB = 32
    SUPER = 64
    CHEMICAL = SUB | SUPER


class RGB(NamedTuple):
    red: int
    green: int
    blue: int


_PALETTE = {
    "black": "000000",
    "white": "ffffff",
    "red": "ff0000",
    "green": "008000",
    "blue": "0000ff",
    "gray": "808080",
    "magenta": "ff00ff",
    "cyan": "00ffff",
    "yellow": "ffff00",
}


def rgb(color: str | RGB) -> RGB:
    if isinstance(color, RGB):
        if any(type(v) is not int or not 0 <= v <= 255 for v in color):
            raise ValueError("RGB components must be integers between 0 and 255")
        return color
    value = _PALETTE.get(color.lower(), color.removeprefix("#"))
    if len(value) != 6 or any(ch not in "0123456789abcdefABCDEF" for ch in value):
        raise ValueError(f"expected a named colour or #rrggbb, got {color!r}")
    return RGB(int(value[:2], 16), int(value[2:4], 16), int(value[4:], 16))


class Colored(Painted):
    _color: RGB = RGB(0, 0, 0)

    @property
    def color(self) -> RGB:
        return self._color

    @color.setter
    @edit
    def color(self, value: str | RGB) -> None:
        self._set_color(rgb(value))

    def _set_color(self, color: RGB) -> None:
        self._record(Control.COLOR, self._color, color)
        self._color = color


class Align(StrEnum):
    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


class Script(StrEnum):
    BASE = "base"
    SUPER = "super"
    SUB = "sub"
    FORMULA = "formula"


@dataclass(frozen=True, slots=True, init=False)
class Span:
    """One Unicode text run. Styles stay independent of font and colour tables."""

    text: str
    script: Script
    bold: bool
    italic: bool
    underline: bool
    font: str | None
    opacity: float
    color: RGB | None
    size_ratio: float

    def __init__(
        self,
        text: str,
        script: Script = Script.BASE,
        italic: bool = False,
        color: str | None = None,
        *,
        bold: bool = False,
        underline: bool = False,
        font: str | None = None,
        opacity: float = 1,
        size_ratio: float = 1,
    ) -> None:
        if not text or type(text) is not str:
            raise ValueError("expected nonempty text")
        if font is not None and (type(font) is not str or not font.strip()):
            raise ValueError("a font family needs a nonempty name")
        if not 0 <= opacity <= 1:
            raise ValueError("opacity must be between 0 and 1")
        object.__setattr__(self, "text", text)
        object.__setattr__(self, "font", font)
        object.__setattr__(self, "underline", underline)
        object.__setattr__(self, "opacity", opacity)
        object.__setattr__(self, "size_ratio", positive(size_ratio))
        object.__setattr__(self, "script", Script(script))
        object.__setattr__(self, "bold", bold)
        object.__setattr__(self, "italic", italic)
        object.__setattr__(self, "color", rgb(color) if color is not None else None)


def sup(text: str, *, italic: bool = False, color: str | None = None) -> Span:
    return Span(text, Script.SUPER, italic, color)


def sub(text: str, *, color: str | None = None) -> Span:
    return Span(text, Script.SUB, color=color)


Content: TypeAlias = str | Span


def runs(content: tuple[Content, ...]) -> tuple[Span, ...]:
    if not content:
        raise ValueError("a label needs text")
    return tuple(Span(part) if isinstance(part, str) else part for part in content)


def align_spans(
    before: tuple[str, ...], after: tuple[str, ...]
) -> Iterator[tuple[int, int, int, int]]:
    """Prefer matching the unchanged prefix and suffix over replacing by offset."""
    prefix = 0
    left, right = len(before), len(after)
    while prefix < min(left, right) and before[prefix] == after[prefix]:
        prefix += 1
    if prefix:
        yield 0, prefix, 0, prefix
    while left > prefix and right > prefix and before[left - 1] == after[right - 1]:
        left -= 1
        right -= 1
    if left > prefix or right > prefix:
        edits = SequenceMatcher(None, before[prefix:left], after[prefix:right], autojunk=False)
        for _, start, stop, first, last in edits.get_opcodes():
            yield prefix + start, prefix + stop, prefix + first, prefix + last
    if left < len(before):
        yield left, len(before), right, len(after)


class Leading(StrEnum):
    AUTO = "auto"
    VARIABLE = "variable"


class TextFlow(StrEnum):
    """Paragraph alignment used when no per-caption alignment overrides it."""

    AUTO = "auto"
    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"
    FULL = "full"


AUTO_MARGINS = EdgeMargins()


@dataclass(frozen=True, slots=True)
class Paragraph:
    """Soft breaks, baseline spacing, and extra room around measured glyphs.

    A numeric leading is a fixed physical spacing in centimetres. Each signed
    margin is relative to its measured edge. An unframed caption uses None.
    """

    wraps: tuple[int, ...] = ()
    leading: float | Leading = Leading.VARIABLE
    opacity: float = 1
    margins: EdgeMargins | None = AUTO_MARGINS
    chemical: bool | None = None
    wrap_width_cm: float | None = None
    default_flow: TextFlow | None = None
    default_leading: float | Leading | None = None
    # ChemDraw also writes fractional point pitches and explicit overrides
    # that happen to equal the current default.
    fractional_leading: bool = False
    explicit_leading: bool = False
    justified: bool = False
    # Local defaults apply to future labels and captions. A gesture changes
    # the visible runs, preserving these explicit fallback sizes.
    label_size_cm: float | None = None
    caption_size_cm: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "wraps", tuple(self.wraps))
        if not 0 <= self.opacity <= 1:
            raise ValueError("opacity must be between 0 and 1")
        for height in (self.leading, self.default_leading):
            if height is not None and not isinstance(height, Leading):
                positive(height)
        if self.wrap_width_cm is not None and self.wrap_width_cm < 0:
            raise ValueError("a text wrapping width must be nonnegative")
        if self.default_flow is not None:
            object.__setattr__(self, "default_flow", TextFlow(self.default_flow))


DEFAULT_PARAGRAPH = Paragraph()
# A new caption is literal text. Interpreting a reaction separator such as "+"
# as a formula can clear charges and radicals elsewhere on the ChemDraw page.
_CAPTION_PARAGRAPH = Paragraph(chemical=False)


class TextSize(NamedTuple):
    """Base size plus any nonuniform run ratios, as one logical control."""

    base_cm: float
    ratios: tuple[float, ...] = ()


class TextStyle(NamedTuple):
    """Typography independent of the caption's size control."""

    spans: tuple[Span, ...]
    color: RGB
    align: Align
    bold: bool
    italic: bool
    paragraph: Paragraph = DEFAULT_PARAGRAPH

    def at(self, size_cm: float) -> Lettering:
        return Lettering(
            self.spans, self.color, self.align, size_cm, self.bold, self.italic, self.paragraph
        )


@dataclass(frozen=True, slots=True)
class Lettering:
    spans: tuple[Span, ...]
    color: RGB
    align: Align
    size_cm: float
    bold: bool
    italic: bool
    paragraph: Paragraph = DEFAULT_PARAGRAPH

    def __post_init__(self) -> None:
        object.__setattr__(self, "spans", tuple(self.spans))
        # The first visible character supplies the reference size, even when
        # deleting a prefix promotes a different span to that position.
        if self.spans and (ratio := self.spans[0].size_ratio) != 1:
            object.__setattr__(self, "size_cm", positive(self.size_cm * ratio))
            normalized = tuple(replace(s, size_ratio=s.size_ratio / ratio) for s in self.spans)
            object.__setattr__(self, "spans", normalized)

    @property
    def size_input(self) -> TextSize:
        ratios = tuple(span.size_ratio for span in self.spans)
        return TextSize(self.size_cm, ratios if any(r != 1 for r in ratios) else ())

    def uniform(self, size_cm: float) -> Lettering:
        spans = tuple(replace(s, size_ratio=1) if s.size_ratio != 1 else s for s in self.spans)
        return replace(self, spans=spans, size_cm=size_cm)

    @property
    def style(self) -> TextStyle:
        return TextStyle(self.spans, self.color, self.align, self.bold, self.italic, self.paragraph)

    def with_spans(self, spans: tuple[Span, ...]) -> Lettering:
        """Keep the typography of unchanged runs when inserting or deleting text."""
        previous = tuple(span.text for span in self.spans)
        current = tuple(span.text for span in spans)
        restored = list(spans)
        for start, stop, first, last in align_spans(previous, current):
            if previous[start:stop] != current[first:last]:
                continue
            for offset, original in enumerate(self.spans[start:stop], first):
                span = spans[offset]
                restored[offset] = replace(
                    span,
                    font=span.font or original.font,
                    underline=span.underline or original.underline,
                    opacity=span.opacity if span.opacity != 1 else original.opacity,
                )
        return replace(self, spans=tuple(restored))

    def with_text(self, value: str) -> Lettering:
        """Preserve the style of unchanged runs and of the start of the replacement."""
        if not value or type(value) is not str:
            raise ValueError("expected nonempty text")
        old = "".join(s.text for s in self.spans)
        if value == old:
            return self
        prefix = 0
        limit = min(len(value), len(old))
        while prefix < limit and old[prefix] == value[prefix]:
            prefix += 1
        suffix = 0
        while suffix < limit - prefix and old[-1 - suffix] == value[-1 - suffix]:
            suffix += 1
        result: list[Span] = []
        start = 0
        for span in self.spans:
            end = start + len(span.text)
            left = span.text[: max(0, prefix - start)]
            right = span.text[max(0, len(old) - suffix - start) :]
            middle = ""
            if start <= min(prefix, len(old) - 1) < end:
                middle = value[prefix : len(value) - suffix]
            if text := left + middle + right:
                result.append(replace(span, text=text))
            start = end
        return replace(self, spans=tuple(result))

    @classmethod
    def make(
        cls,
        units: Units,
        content: tuple[Content, ...],
        color: str | None,
        align: str,
        size: float | None,
        bold: bool | None,
        italic: bool | None,
    ) -> Lettering:
        sheet = units.stylesheet
        height = (
            Unit.PT.convert(sheet.caption_size, Unit.CM)
            if size is None
            else units.length(positive(size))
        )
        face = sheet.caption_face or 0
        return cls(
            styled_spans(runs(content), sheet.caption_font, face),
            sheet.caption_ink if color is None else rgb(color),
            Align(align),
            height,
            bool(face & FontFace.BOLD) if bold is None else bold,
            bool(face & FontFace.ITALIC) if italic is None else italic,
            _CAPTION_PARAGRAPH,
        )


def styled_spans(spans: tuple[Span, ...], family: str, face: int) -> tuple[Span, ...]:
    """Apply document lettering and keep explicit run choices and script."""
    if family == "Arial" and not (face & FontFace.UNDERLINE):
        return spans
    return tuple(
        replace(
            span,
            font=span.font or family,
            underline=span.underline or bool(face & FontFace.UNDERLINE),
        )
        for span in spans
    )
