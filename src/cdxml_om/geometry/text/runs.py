"""Resolve CDXML run styles into measured text spans."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import groupby
from types import MappingProxyType

from cdxml_om._generated.models import Node, Text
from cdxml_om.core.elements import SYMBOLS
from cdxml_om.geometry.text.styles import has_run_colors, line_runs, scripts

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
_ARIAL_FACES = {"Arial Bold": 1, "Arial Italic": 2, "Arial Bold Italic": 3}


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

    def parts(self, roles: bytearray | None) -> Iterator[Span]:
        text = self.text
        if self.font == "Symbol":
            text = text.translate(SYMBOL_CODEPOINTS)
        if roles is None and not (self.face & 1 and "·" in text):
            yield replace(self, text=text)
            return

        def style(i: int) -> tuple[int, bool]:
            face = (self.face & ~96) | roles[i] if roles is not None else self.face
            return face, bool(face & 1 and text[i] == "·")

        for (face, _), indices in groupby(range(len(text)), key=style):
            yield replace(self, text="".join(text[i] for i in indices), face=face)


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
    elif has_run_colors(text):
        color = None
    else:
        color = first(text.color, text.caption_color, root.caption_color)
    result: list[list[Span]] = []
    roles = None
    for row in line_runs(text, node, drawing.coords):
        line: list[Span] = []
        for run, style, content, start in row:
            font = drawing.font(text, style.font_id)
            traits = _ARIAL_FACES.get(font, 0)
            span = Span(
                content,
                "Arial" if traits else font,
                style.size,
                style.face | traits,
                drawing.color(text, first(run.color, color)),
                opacity(run.alpha),
            )
            script = None
            if style.face & 96 == 96:
                if roles is None:
                    roles = scripts(text.plain_text)
                script = roles[start : start + len(content)]
            line.extend(span.parts(script))
        result.append(line)
    return result


# Condensed labels are stored attachment-first. Keep an element or shorthand
# together with primes and counts, including a count after a closing bracket.
_UNIT = re.compile(
    r"""(?:C6H5|[ntsi](?:Bu|Pr)|[A-Z](?:[a-z](?![BP][ur]))*|\))['"′″0-9]*|[(=+#−–-]"""
)


def right_aligned_group(row: list[Span]) -> list[Span]:
    """Display CO2Me as MeO2C, carrying the original style of each glyph."""
    text = "".join(span.text for span in row)
    groups: list[list[list[int]]] = [[]]
    start = 0
    for match in _UNIT.finditer(text):
        if match.start() != start:
            return row
        indices = list(range(start, match.end()))
        if text[start] == "(":
            groups.append([indices])
        elif text[start] == ")":
            if len(groups) == 1:
                return row
            opening, *body = groups.pop()
            groups[-1].append(opening + [i for unit in reversed(body) for i in unit] + indices)
        else:
            groups[-1].append(indices)
        start = match.end()
    if start != len(text) or len(groups) != 1:
        return row
    source = [span for span in row for _ in span.text]
    order = (i for unit in reversed(groups[0]) for i in unit)
    return [
        replace(span, text="".join(text[i] for i in group))
        for span, group in groupby(order, key=source.__getitem__)
    ]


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
