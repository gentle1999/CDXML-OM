"""Locate an annotation's references in the affected molecular neighborhood."""

from __future__ import annotations

from cdxml_om._generated.models import Node, Text
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.structure.network import Network
from cdxml_om.geometry.structure.tags import TagOrigin as TagOrigin
from cdxml_om.geometry.structure.tags import atom_shift


def swing(node: Node, text: Text, old: Network, new: Network, box: BoundingBox) -> Vec:
    sides = old.incident[node]
    if [e.bond for e in sides] != [e.bond for e in new.incident[node]]:
        return Vec(0, 0)
    return atom_shift(
        old.points[node],
        box,
        text,
        new.coords,
        tuple(e.direction(node) for e in sides),
        tuple(e.direction(node) for e in new.incident[node]),
    )
