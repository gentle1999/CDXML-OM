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
from cdxml_om.core.values import LineHeightMode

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
    **dict.fromkeys("ftI !:;.,[]/\\", 569),
    **dict.fromkeys("ijl", 455),
    **dict.fromkeys("mM", 1706),
    **dict.fromkeys("r-()", 682),
    **dict.fromkeys("wCDHNRU", 1479),
    **dict.fromkeys("ABEKPSVXY&", 1366),
    **dict.fromkeys("FTZ", 1251),
    **dict.fromkeys("GOQ", 1593),
    **dict.fromkeys("+−=<>~", 1196),
    "'": 391,
    '"': 727,
    "%": 1821,
    "*": 797,
    "@": 2079,
    "|": 532,
    "°": 819,
    "·": 682,
    "W": 1933,
    "•": 717,
}
_BOLD = {
    **_REGULAR,
    **dict.fromkeys("ceksvxyJ", 1139),
    **dict.fromkeys("bdghnopquL", 1251),
    **dict.fromkeys("ft!:;[]", 682),
    **dict.fromkeys("ijl", 569),
    **dict.fromkeys("ABK&", 1479),
    "'": 487,
    '"': 971,
    "?": 1251,
    "@": 1997,
    "|": 573,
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


def default_face(run: TextRun, inherited: int | None) -> int:
    """An explicit font starts a complete style, with a plain face if omitted."""
    return 0 if run.font_id is not None else inherited or 0


def inherited_face(*values: int | None) -> int | None:
    """Mixed-style containers use 65535 as a sentinel. Zero is a real style."""
    return next((face for face in values if face is not None and face != 65535), None)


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
        face = inherited_face(text.label_face, node.label_face, root.label_face)
    else:
        font = first(text.caption_font, root.caption_font)
        size = text.caption_size or root.caption_size
        face = inherited_face(text.caption_face, root.caption_face)
    for run in text.runs:
        yield (
            run,
            RunStyle(
                first(run.font_id, font),
                coords.get(run, RUN_SIZE) or size or 10.0,
                run.face if run.face is not None else default_face(run, face),
            ),
        )


# Face 96 is an instruction to typeset a formula, even in a caption with
# step numbers, reaction conditions or hyphenated names. Only counts after
# a group and charges at a boundary move off the baseline.
_FORMULA = re.compile(
    r"""(?P<count>(?<=[a-zA-Z'"′″)\]}^−=#/º±_])[0-9]+(?:\.[0-9]+)*)"""
    r"|(?<=[^\s(\[])[+\-–—•]+[0-9]*"
)
_COUNTERION = re.compile(r"[A-Za-z]+\+")


def has_run_colors(text: Text) -> bool:
    """A multicolour caption can repeat its first run's colour in the header.

    Subsequent uncoloured runs use the sheet ink in that case.
    """
    return (
        text.color is not None
        and len(text.runs) > 1
        and text.runs[0].color == text.color
        and any(run.color is None for run in text.runs)
    )


def scripts(text: str) -> bytearray:
    """Classify the stored text before splitting at style changes and soft wraps."""
    result = bytearray(len(text))
    hyphenated = text.count("-") > 1
    for match in _FORMULA.finditer(text):
        start, end = match.span()
        if match.lastgroup == "count":
            role = 32
        else:
            token = match.group()
            if token.startswith("-") and hyphenated:
                continue
            if end < len(text) and text[end].isalpha() and not token[-1].isdecimal():
                # Hyphens between groups are bonds. A following counter-ion
                # can instead have its own positive charge, e.g. O-Na+.
                if token != "-" or not _COUNTERION.match(text, end):
                    continue
            role = 32 if re.fullmatch(r"-[0-9]+", token) and result[start - 1] == 32 else 64
        result[start:end] = bytes([role]) * (end - start)
    return result


def line_runs(
    text: Text, node: Node | None, coords: Coordinates
) -> Iterator[list[tuple[TextRun, RunStyle, str, int]]]:
    """Split hard breaks and saved soft wraps in document character offsets."""
    # Native auto captions store the terminal offset alongside a cache of
    # line breaks from an older layout. Reflow from the hard breaks, with
    # WordWrapWidth applied after styling. A standalone list of explicit
    # soft breaks and the split points in stacked atom labels remain live.
    starts = set(text.line_starts or ())
    if node is None and (
        (text.word_wrap_width or 0) > 0
        or (starts and text.line_height is LineHeightMode.AUTO and len(text.plain_text) in starts)
    ):
        starts.clear()
    line: list[tuple[TextRun, RunStyle, str, int]] = []
    offset = 0
    for run, style in styles(text, node, coords):
        content = run.content
        start = 0
        for pos, character in enumerate(content):
            hard = character in "\n\r"
            if hard or offset + pos in starts:
                if pos != start:
                    line.append((run, style, content[start:pos], offset + start))
                if hard or line:
                    yield line
                    line = []
                start = pos + int(hard)
        if start < len(content):
            line.append((run, style, content[start:], offset + start))
        offset += len(content)
    yield line
