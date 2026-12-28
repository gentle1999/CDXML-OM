"""Resolve CDXML run styles into measured text spans."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from types import MappingProxyType

from cdxml_om._generated.models import Node, Text
from cdxml_om.core.elements import SYMBOLS
from cdxml_om.geometry.text.styles import line_runs, scripts

from ..style import DrawingStyle, opacity
from .styles import ElementLabel, elemental_text, first

# Legacy Symbol runs contain Latin character codes even in UTF-8 CDXML.
SYMBOL_CODEPOINTS = MappingProxyType(
    str.maketrans(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "ΑΒΧΔΕΦΓΗΙϑΚΛΜΝΟΠΘΡΣΤΥςΩΞΨΖαβχδεφγηιϕκλμνοπθρστυϖωξψζ",
    )
)

# Approximate advance of common Greek symbols in the legacy Symbol encoding.
# Unicode substitutes in serif fonts have noticeably different widths.
_SYMBOL_WIDTH = {"Δ": 0.612, "α": 0.631, "β": 0.549, "γ": 0.412}


@dataclass(frozen=True, slots=True)
class Span:
    text: str
    font: str
    size: float
    face: int
    color: str
    alpha: float = 1.0

    @property
    def em(self) -> float:
        return self.size * 0.75 if self.face & 96 else self.size

    @property
    def shift(self) -> float:
        if self.face & 64:
            return (-0.39 if self.text == "•" or self.font == "Symbol" else -0.375) * self.size
        if self.face & 32:
            return 0.225 * self.size
        return 0.0

    @property
    def width(self) -> float:
        # Only needed for missing bounds and placement of generated labels.
        return (
            self.fixed_width or self.em * sum(_advance(ch) for ch in self.text)
        ) + self.symbol_stroke * len(self.text)

    @property
    def symbol_stroke(self) -> float:
        # Legacy Symbol has one face. A bold run adds 0.02 em per glyph to
        # its advance in ChemDraw EPS. Embolden the outline of the regular
        # Unicode substitute while keeping the letter and its counters.
        if self.font == "Symbol" and self.face & 1 and self.fixed_width:
            return self.em * 0.02
        return 0.0

    @property
    def symbol_bearing(self) -> float:
        # The Unicode serif alpha starts further inside its advance than
        # the regular legacy Symbol glyph. Keep the next run in place.
        if self.font == "Symbol" and self.text == "α" and not self.face:
            return -0.015 * self.em
        return 0.0

    @property
    def fixed_width(self) -> float | None:
        if self.font == "Symbol" and all(c in _SYMBOL_WIDTH for c in self.text):
            return self.em * sum(_SYMBOL_WIDTH[c] for c in self.text)
        if self.font == "Times New Roman TUR" and self.text == "‡":
            return self.em * 0.67
        return None

    def parts(self, text: str) -> Iterator[Span]:
        if self.font == "Symbol":
            text = text.translate(SYMBOL_CODEPOINTS)
        if self.face & 1 and "·" in text:
            for token in re.findall("·+|[^·]+", text):
                yield from self._format(token)
            return
        yield from self._format(text)

    def _format(self, text: str) -> Iterator[Span]:
        for token, face in scripts(text, self.face):
            yield replace(self, text=token, face=face)


def _advance(ch: str) -> float:
    if ch in "ilI.,:; 't()":
        return 0.28
    if ch in "MWm@":
        return 0.86
    if ch in "CNHDGOQ":
        return 0.73
    if ch in "frj":
        return 0.32
    if ch in "·•":
        return 0.33
    if ch.isascii():
        return 0.65 if ch.isupper() else 0.556
    return 1.0


def lines(drawing: DrawingStyle, text: Text, node: Node | None) -> list[list[Span]]:
    root = drawing.root
    if node is not None:
        color = first(text.color, node.color, text.label_color, root.label_color)
    else:
        color = first(text.color, text.caption_color, root.caption_color)
    result: list[list[Span]] = []
    for row in line_runs(text, node, drawing.coords):
        line: list[Span] = []
        for run, style, content in row:
            span = Span(
                content,
                drawing.font(text, style.font_id),
                style.size,
                style.face,
                drawing.color(text, first(run.color, color)),
                opacity(run.alpha),
            )
            line.extend(span.parts(content))
        result.append(line)
    return result


def charge_text(charge: int) -> str:
    count = str(abs(charge)) if abs(charge) > 1 else ""
    return count + ("+" if charge > 0 else "-")


def hydrogen_parts(
    node: Node | ElementLabel, row: list[Span]
) -> tuple[list[Span], list[Span]] | None:
    """Keep a matching isotope prefix attached to its element when the H moves."""
    if not row or not (node.num_hydrogens or node.isotope):
        return None
    formula = elemental_text(node)
    if not formula:
        return None
    prefix = ""
    if node.isotope and row[0].text == str(node.isotope) and row[0].face & 64:
        prefix = row[0].text
    content = "".join(s.text for s in row)
    if prefix and content == prefix + SYMBOLS[node.element]:
        return row, []
    if not node.num_hydrogens:
        return None
    if content != prefix + formula:
        # A charged hydrogen-bearing formula still attaches at its element.
        # Never change the order of an unmatched literal or a custom label.
        if not node.charge or content.replace("−", "-") != prefix + formula + charge_text(
            node.charge
        ):
            return None
    remaining = len(prefix) + len(SYMBOLS[node.element])
    atom: list[Span] = []
    hydrogens: list[Span] = []
    for span in row:
        cut = min(remaining, len(span.text))
        if cut:
            atom.append(replace(span, text=span.text[:cut]))
        if cut < len(span.text):
            hydrogens.append(replace(span, text=span.text[cut:]))
        remaining -= cut
    return atom, hydrogens
