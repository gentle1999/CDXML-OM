"""Resolve the pen fields carried by an authored component scaling gesture."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from math import isfinite

from cdxml_om._generated.enums import LineType
from cdxml_om._generated.models import Arrow, Bond, Fragment, Graphic, Group
from cdxml_om.core.errors import MutationError
from cdxml_om.core.models import CDXMLElement

from ..coordinates.state import Parameter
from ..graphics.strokes import Drawing
from ..style import BondPen, ShapePen
from ..visibility import containers
from .authored import axes
from .changes import GeometryEdit
from .selection import Selection

PEN_FIELDS = frozenset(
    (
        Bond.line_width.property_id,
        Bond.bold_width.property_id,
        Bond.margin_width.property_id,
        Bond.hash_spacing.property_id,
        Arrow.line_width.property_id,
        Arrow.bold_width.property_id,
    )
)


@dataclass(frozen=True, slots=True)
class PenTarget:
    """Final dimensions carried by a pose, in the same units as the OM.

    Bond dimensions are a complete override set. A missing value restores
    inheritance. A shape only carries the widths used by its active line type.
    """

    owner: Bond | Graphic | Arrow
    line_width: float | None
    bold_width: float | None
    margin_width: float | None = None
    hash_spacing: float | None = None

    def assignments(self) -> Iterator[Parameter]:
        item = self.owner
        settings: tuple[tuple[str, float | None], ...]
        if isinstance(item, Bond):
            settings = (
                (Bond.line_width.property_id, self.line_width),
                (Bond.bold_width.property_id, self.bold_width),
                (Bond.margin_width.property_id, self.margin_width),
                (Bond.hash_spacing.property_id, self.hash_spacing),
            )
        else:
            settings = (
                (Arrow.line_width.property_id, self.line_width),
                (Arrow.bold_width.property_id, self.bold_width),
            )
        for key, value in settings:
            if value is None and not isinstance(item, Bond):
                continue
            if value is not None and not isfinite(value):
                raise MutationError("stroke width exceeds the finite range")
            yield Parameter(item, key, value)


def stroke_owners(
    items: tuple[CDXMLElement, ...], enabled: bool | None
) -> tuple[CDXMLElement, ...]:
    """Native components with stored local axes own their effective pen sizes."""
    if enabled is not None:
        return items if enabled else ()
    return tuple(item for item in items if isinstance(item, (Group, Fragment)) and axes(item))


def scaled_pens(
    selection: Selection, edit: GeometryEdit, owners: tuple[CDXMLElement, ...]
) -> Iterator[Parameter]:
    """Assign the affected widths in the same candidate as all transformed vertices."""
    roots = set(owners)
    for item, move in edit.transforms.items():
        if not isinstance(item, (Bond, Arrow, Graphic)) or move.factor == 1:
            continue
        if item not in roots and not any(parent in roots for parent in containers(item)):
            continue
        root = item.document.root
        if isinstance(item, Bond):
            target = PenTarget(item, *BondPen.scaled(root, move.factor, item))
        else:
            pair = False
            if item.line_type in (LineType.BOLD, LineType.DASHED_BOLD):
                shape = selection.page(item).resolve(item)
                pair = isinstance(shape, Drawing) and shape.equilibrium
            stroke = ShapePen.scaled(root, move.factor, item, equilibrium=pair)
            target = PenTarget(item, stroke.line, stroke.bold)
        yield from target.assignments()
