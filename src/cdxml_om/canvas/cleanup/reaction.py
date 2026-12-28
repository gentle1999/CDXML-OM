"""Reflow a straight one-step reaction on its existing page or group."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from math import inf
from typing import TYPE_CHECKING, cast

from ..coordinates import Placed, Unit, positive
from ..reactions import Reaction
from ..structure import Molecule
from ..style import Align

if TYPE_CHECKING:
    from ..drawing import Page, Surface, Text


@dataclass(frozen=True, slots=True)
class _Box:
    """Width and clearances in centimetres. Moves use the left edge and baseline."""

    width: float
    above: float
    below: float
    moves: tuple[tuple[Placed, float, float], ...]
    caption: bool = False
    clearance: float = 0.0

    def at(self, x: float, y: float) -> Iterator[tuple[Placed, float, float]]:
        for item, dx, dy in self.moves:
            yield item, x + dx, y + dy


def _caption(label: Text) -> _Box:
    size = label.lettering.size_cm * label.local.zoom
    lines = label.value.splitlines() or [""]
    sheet = label.units.stylesheet
    width = max(
        label.units.measure.text_advance(
            line or " ", size, sheet.caption_font, int(label.lettering.bold)
        )
        for line in lines
    )
    x = {Align.LEFT: 0.0, Align.RIGHT: width, Align.CENTER: width / 2}[label.lettering.align]
    # A sign occupies only the centre of the cap height. The text baseline
    # sits below the optical centre even on a single line.
    sign = label.value.strip() == "+"
    height = size * ((0.686 if sign else 0.85) + 1.2 * (len(lines) - 1))
    baseline = (0.686 if sign else 0.835) * size - height / 2
    return _Box(width, height / 2, height / 2, ((label, x, baseline),), True, 0.425 * size)


def _participant(group: Surface, molecule: Molecule) -> _Box:
    """Measure the participant in its drawing plane, with or without a wrapper."""
    owner = molecule if molecule.parent is group else molecule.parent
    if not isinstance(owner, Placed) or owner.parent is not group or not molecule.atoms:
        raise ValueError("expected a nonempty participant on the reaction surface")
    pose = molecule.local if owner is molecule else owner.local.compose(molecule.local)
    left, top, right, bottom = group.units.measure.molecule_bounds(molecule, pose)
    ox, oy = owner.local.origin
    return _Box(
        right - left,
        (bottom - top) / 2,
        (bottom - top) / 2,
        ((owner, ox - left, oy - (top + bottom) / 2),),
        not molecule.bonds,
    )


def _row(items: list[_Box], gap: float) -> _Box:
    x = above = below = 0.0
    moves: list[tuple[Placed, float, float]] = []
    for i, box in enumerate(items):
        if i:
            x += gap
        moves.extend(box.at(x, 0))
        x += box.width
        above = max(above, box.above)
        below = max(below, box.below)
    return _Box(x, above, below, tuple(moves))


def _rows(items: list[_Box], limit: float, gap: float) -> list[_Box]:
    """Never split a label, a participant or its leading separator across rows."""
    rows: list[_Box] = []
    current: list[_Box] = []
    width = 0.0
    for box in items:
        if current and width + gap + box.width > limit + 1e-10:
            rows.append(_row(current, gap))
            current, width = [], 0.0
        width += box.width + (gap if current else 0.0)
        current.append(box)
    if current:
        rows.append(_row(current, gap))
    return rows


def _shaft(
    step: Reaction,
    upper: list[_Box],
    lower: list[_Box],
    gap: float,
    room: float,
) -> _Box:
    def lines(items: list[_Box], direction: int) -> list[_Box]:
        if not items:
            return []
        combined = _row(items, gap / 2)
        if all(item.caption for item in items) or combined.width + 2 * gap > room:
            return items
        # Align adjacent molecular conditions at the edge facing the shaft.
        x = 0.0
        aligned: list[tuple[Placed, float, float]] = []
        for item in items:
            y = item.above - combined.above if direction > 0 else combined.below - item.below
            aligned.extend(item.at(x, y))
            x += item.width + gap / 2
        return [_Box(combined.width, combined.above, combined.below, tuple(aligned))]

    high, low = lines(upper, -1), lines(lower, 1)
    width = 2 * gap + max((row.width for row in (*high, *low)), default=0.0)
    moves: list[tuple[Placed, float, float]] = [(step.arrow, 0.0, 0.0)]

    def place(lines: list[_Box], direction: int) -> float:
        distance = 0.0
        for row in lines:
            distance += max(row.clearance, gap / (4 if row.caption else 3))
            y = direction * (distance + (row.above if direction > 0 else row.below))
            moves.extend(row.at((width - row.width) / 2, y))
            distance += row.above + row.below
        return max(distance, gap / 2)

    above = place(high[::-1], -1)
    below = place(low, 1)
    return _Box(width, above, below, tuple(moves))


def arrange(
    step: Reaction,
    *,
    max_width: float | None = None,
    bond_length: float | None = None,
    wrap: bool = True,
) -> None:
    """Align roles without inferring them from coordinates or atom identifiers."""
    group = step.group
    units = group.units
    sheet = units.stylesheet
    if step.arrow.sweep:
        raise ValueError("reaction cleanup needs a straight arrow")
    if not step.reactants or not step.products:
        raise ValueError("reaction cleanup needs both reactants and products")
    length = (
        sheet.bond_length_in(Unit.CM)
        if bond_length is None
        else units.length(positive(bond_length))
    )
    # A fixed-length drawing and a large '+' caption each impose a lower bound.
    gap = max(Unit.PT.convert(1.5 * sheet.caption_size, Unit.CM), length) + Unit.PT.convert(
        0.1, Unit.CM
    )
    page = cast("Page", group.sheet)
    limit = inf
    if max_width is not None:
        limit = units.length(positive(max_width))
    elif wrap:
        limit = max(length, page.size_cm[0] / group.world.zoom - gap)
    if limit < 10 * gap:
        gap = max(3 * units.stroke_cm, min(gap, limit / 15))

    sides = (step.reactants, step.products, step.above, step.below)
    required = len(step.reactants) + len(step.products) - 2
    allowed = required + sum(
        max(0, sum(isinstance(x, Molecule) for x in side) - 1) for side in sides[2:]
    )
    if len(step.pluses) > allowed or any(sign.value.strip() != "+" for sign in step.pluses):
        raise ValueError("cannot unambiguously assign reaction separators")
    if missing := step.missing_pluses:
        group.__cdxml_add_separators__(missing)
    signs = iter(step.pluses)

    def band(items: tuple[Molecule | Text, ...]) -> list[_Box]:
        result: list[_Box] = []
        first = True
        for item in items:
            if not isinstance(item, Molecule):
                result.append(_caption(item))
            else:
                box = _participant(group, item)
                if not first and (sign := next(signs, None)) is not None:
                    box = _row([_caption(sign), box], gap)
                result.append(box)
                first = False
        return result

    left, right, above, below = (band(items) for items in sides)
    room = limit - _row(left, gap).width - _row(right, gap).width - 2 * gap
    arrow = _shaft(step, above, below, gap, room)
    # Keep the arrow with its products if they fit on a line together.
    result = _row([arrow, *right], gap)
    tail = [result] if result.width <= limit else [arrow, *right]
    rows = _rows([*left, *tail], limit, gap)
    baseline = 0.0
    moves: list[tuple[Placed, float, float]] = []
    for i, line in enumerate(rows):
        if i:
            baseline += rows[i - 1].below + max(2 * gap, length) + line.above
        moves.extend(line.at(-line.width / 2, baseline))
    dx = dy = 0.0
    if group is page:
        # A page has no dedicated reaction origin. Reflow about the existing
        # shaft midpoint so repeated edits never drift toward the page origin.
        x0, y0 = step.arrow.local.origin
        x1, y1 = units.point(step.arrow.end)
        ax, ay = next((x, y) for t, x, y in moves if t is step.arrow)
        dx, dy = (x0 + x1 - arrow.width) / 2 - ax, (y0 + y1) / 2 - ay
    for target, x, y in moves:
        target.move_to(units.read((x + dx, y + dy)))
        if target is step.arrow:
            step.arrow.end = units.read((x + dx + arrow.width, y + dy))
