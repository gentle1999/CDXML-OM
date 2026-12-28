"""Resolve chemical typography and text anchors in document units."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from cdxml_om._generated.enums import (
    CaptionJustification,
    Justification,
    LabelJustification,
    NodeType,
)
from cdxml_om._generated.models import Node, Text, TextRun
from cdxml_om.core.elements import SYMBOLS, element_symbol

from ..coordinates import STORED, Coordinates
from ..coordinates.bindings import LABEL_SIZE, RUN_SIZE


@dataclass(frozen=True, slots=True)
class ElementLabel:
    """Chemical label inputs available before a new drawing has OM nodes."""

    element: int
    isotope: int | None
    num_hydrogens: int
    charge: int
    node_type = NodeType.ELEMENT


def elemental_text(node: Node | ElementLabel) -> str | None:
    """An elemental formula in logical order using only stored atom properties."""
    if node.node_type is not NodeType.ELEMENT or not 0 < node.element < len(SYMBOLS):
        return None
    count = node.num_hydrogens or 0
    if count < 0:
        return None
    suffix = "H" + (str(count) if count > 1 else "") if count else ""
    return element_symbol(node.element, node.isotope) + suffix


# Measured Arial advances in 1/2048 em.
# A title can be wider than a spectrum and determine the whole native crop.
_REGULAR = {
    **dict.fromkeys("abdeghnopquL0123456789", 1139),
    **dict.fromkeys("cksvxyzJ", 1024),
    **dict.fromkeys("ftI !:;.,[]/", 569),
    **dict.fromkeys("ijl", 455),
    **dict.fromkeys("mM", 1706),
    **dict.fromkeys("r-()", 682),
    **dict.fromkeys("wCDHNRU", 1479),
    **dict.fromkeys("ABEKPSVXY", 1366),
    **dict.fromkeys("FTZ", 1251),
    **dict.fromkeys("GOQ", 1593),
    **dict.fromkeys("+−=", 1196),
    "W": 1933,
    "•": 717,
}
_BOLD = {
    **_REGULAR,
    **dict.fromkeys("ceksvxyJ", 1139),
    **dict.fromkeys("bdghnopquL", 1251),
    **dict.fromkeys("ft!:;", 682),
    **dict.fromkeys("ijl", 569),
    **dict.fromkeys("ABK", 1479),
    "m": 1821,
    "r": 797,
    "w": 1593,
    "•": 956,
}


def right_aligned(delta_x_pt: float) -> bool:
    """A terminal formula switches sides beyond half a page point, even on long bonds."""
    return delta_x_pt > 0.5 + 1e-11


def arial_advance(text: str, size: float, *, bold: bool = False) -> float:
    widths = _BOLD if bold else _REGULAR
    return size * sum(widths.get(c, 1139) for c in text) / 2048


def first(*values: int | None) -> int | None:
    """A zero index explicitly selects black or the plain face."""
    return next((v for v in values if v is not None), None)


def alignment_of(text: Text, node: Node | None) -> Justification:
    """Resolve the baseline anchor, including inherited document defaults."""
    alignment: Justification | LabelJustification | CaptionJustification
    if text.is_explicit(Text.justification):
        alignment = text.justification
    elif node is not None:
        source = text if text.is_explicit(Text.label_justification) else text.document.root
        alignment = source.label_justification
    else:
        source = text if text.is_explicit(Text.caption_justification) else text.document.root
        alignment = source.caption_justification
    if alignment in (Justification.RIGHT, LabelJustification.RIGHT, CaptionJustification.RIGHT):
        return Justification.RIGHT
    if alignment in (Justification.CENTER, LabelJustification.CENTER, CaptionJustification.CENTER):
        return Justification.CENTER
    return Justification.LEFT


@dataclass(frozen=True, slots=True)
class RunStyle:
    font_id: int | None
    size: float
    face: int


def styles(
    text: Text, node: Node | None, coords: Coordinates = STORED
) -> Iterator[tuple[TextRun, RunStyle]]:
    root = text.document.root
    if node is not None:
        font = first(text.label_font, node.label_font, root.label_font)
        size = (
            coords.get(text, LABEL_SIZE)
            or coords.get(node, LABEL_SIZE)
            or coords.get(root, LABEL_SIZE)
        )
        face = first(text.label_face, node.label_face, root.label_face)
    else:
        font = first(text.caption_font, root.caption_font)
        size = text.caption_size or root.caption_size
        face = first(text.caption_face, root.caption_face)
    for run in text.runs:
        yield (
            run,
            RunStyle(
                first(run.font_id, font),
                coords.get(run, RUN_SIZE) or size or 10.0,
                first(run.face, face) or 0,
            ),
        )


_FORMULA = re.compile(r"[0-9]+|[+\-−•]+|[^0-9+\-−•]+")


def scripts(text: str, face: int) -> Iterator[tuple[str, int]]:
    """The combined subscript and superscript bits select chemical formatting."""
    if face & 96 != 96:
        yield text, face
        return
    for token in _FORMULA.findall(text):
        script = 32 if token.isdecimal() else 64 if token[0] in "+-−•" else 0
        yield token, (face & ~96) | script


def line_runs(
    text: Text, node: Node | None, coords: Coordinates
) -> Iterator[list[tuple[TextRun, RunStyle, str]]]:
    """Split hard breaks and saved soft wraps in document character offsets."""
    starts = set(text.line_starts or ())
    line: list[tuple[TextRun, RunStyle, str]] = []
    offset = 0
    for run, style in styles(text, node, coords):
        content = run.content
        start = 0
        for pos, character in enumerate(content):
            hard = character in "\n\r"
            if hard or offset + pos in starts:
                if pos != start:
                    line.append((run, style, content[start:pos]))
                if hard or line:
                    yield line
                    line = []
                start = pos + int(hard)
        if start < len(content):
            line.append((run, style, content[start:]))
        offset += len(content)
    yield line
