"""Chemical label placement from a live baseline and the incident bond directions."""

from __future__ import annotations

from cdxml_om._generated.enums import Justification, NodeType
from cdxml_om._generated.models import Node, Text
from cdxml_om.core.elements import SYMBOLS, element_symbol

from ..coordinates import Coordinates
from ..primitives import Vec
from ..text.styles import alignment_of, arial_advance, styles


def element_offset(node: Node, text: Text, previous: str, coords: Coordinates) -> float:
    """Keep the contacting letter centred when the chemical symbol changes."""
    _, style = next(styles(text, node, coords))
    anchor = alignment_of(text, node)
    side = 1 if anchor is Justification.RIGHT else -1 if anchor is Justification.LEFT else 0
    index = -1 if side == 1 else 0
    bold = bool(style.face & 1)
    old = arial_advance(previous[index], style.size, bold=bold)
    new = arial_advance(element_symbol(node.element, node.isotope)[index], style.size, bold=bold)
    return round(side * (new - old) / 2, 2)


def terminal_offset(
    text: Text, node: Node, before: Vec | None, after: Vec | None, coords: Coordinates
) -> float:
    """Adjust a terminal hydrogen label when the bond crosses a diagonal."""
    if not node.needs_clean or not node.num_hydrogens or coords.rotation(text):
        return 0.0
    if before is None or after is None:
        return 0.0
    if node.node_type is not NodeType.ELEMENT or not 0 < node.element < len(SYMBOLS):
        return 0.0
    name = element_symbol(node.element, node.isotope)
    count = str(node.num_hydrogens) if node.num_hydrogens > 1 else ""
    rest = "H" + count
    if text.plain_text != name + rest or not text.runs:
        return 0.0

    def vertical(axis: Vec) -> bool:
        return abs(axis.y) > abs(axis.x) + 1e-8

    transition = int(vertical(after)) - int(vertical(before))
    if not transition:
        return 0.0
    alignment = alignment_of(text, node)
    sign = 1 if alignment is Justification.RIGHT else -1 if alignment is Justification.LEFT else 0
    _, style = next(styles(text, node, coords))
    return sign * transition * arial_advance(rest, style.size, bold=bool(style.face & 1)) / 2


def center_symbol(text: Text, node: Node, origin: Vec, coords: Coordinates) -> float:
    """Center chemical, single-letter labels marked for cleaning by ChemDraw."""
    if (
        not node.needs_clean
        or node.node_type is not NodeType.ELEMENT
        or not 0 < node.element < len(SYMBOLS)
        or coords.rotation(text)
        or len(text.runs) != 1
        or (box := coords.box(text)) is None
        or (position := coords.anchor(text)) is None
    ):
        return 0
    symbol = text.runs[0].content
    if len(symbol) != 1 or symbol != element_symbol(node.element, node.isotope):
        return 0
    _, style = next(styles(text, node, coords))
    if style.face & 96 != 96:
        return 0
    delta = origin.x - (box.left + box.right) / 2
    # Preserve manual callouts and ignore hundredth-point rounding noise.
    if abs(position.y - origin.y - 0.39 * style.size) > 0.05:
        return 0
    return delta if 0.011 < abs(delta) <= style.size * 0.5 else 0


def rotated_offset(
    text: Text, node: Node, before: Vec | None, after: Vec | None, coords: Coordinates
) -> float:
    """Move a terminal label to the outside of its bond without rotating the glyphs.

    Use the difference between two directional placements so the inverse turn
    does not depend on remembering a previous edit or rewriting the label text.
    """
    if not node.needs_clean or coords.rotation(text) or len(text.plain_text) < 2:
        return 0.0
    if before is None or after is None:
        return 0.0
    if not (box := coords.box(text)) or not text.runs:
        return 0.0
    _, style = next(styles(text, node, coords))
    first, last = text.plain_text[0], text.plain_text[-1]
    contact = arial_advance(first + last, style.size, bold=bool(style.face & 1)) / 2
    travel = max(0.0, box.right - box.left - contact)
    align = alignment_of(text, node)

    def side(value: Vec) -> int:
        axis = value.unit()
        if abs(axis.x) + 1e-8 >= abs(axis.y):
            return 1 if axis.x < 0 else -1
        if node.num_hydrogens:
            return 0
        return -1 if align is Justification.RIGHT else 1

    return (side(after) - side(before)) * travel / 2
