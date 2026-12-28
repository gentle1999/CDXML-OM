"""Stress default viewports by moving exposed atoms on unmodified B documents."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from cdxml_om import CDXMLDocument, Fragment, Group, Node, Page, Point2D

from .replay import trials
from .samples import BASELINE
from .viewports import Viewports as Viewports
from .viewports import capture_viewports, checked_digests

MOVEMENT_BASELINE = BASELINE.with_name("movements.json")
_DIRECTIONS = (("left", -1, 0), ("top", 0, -1), ("right", 1, 0), ("bottom", 0, 1))
_DISTANCES = (1, 10, 20, 40)


def _on_page(node: Node) -> bool:
    if not node.visible or node.position is None or node.superseded_by is not None:
        return False
    if not isinstance(parent := node.parent, Fragment):
        return False
    owner = parent.parent
    while isinstance(owner, Group):
        owner = owner.parent
    return isinstance(owner, Page)


@dataclass(frozen=True, slots=True)
class Movement:
    source: Path
    atom: int
    direction: str
    distance: int
    destination: Point2D

    @property
    def name(self) -> str:
        return f"{self.source.stem}/{self.atom}/{self.direction}/{self.distance}"

    def edit(self) -> CDXMLDocument:
        doc = CDXMLDocument.from_file(self.source)
        node = doc.get(Node, self.atom)
        if node is None or not _on_page(node):
            raise ValueError(f"{self.name}: expected a displayed atom")
        node.position = self.destination
        return doc


def movements() -> Iterator[Movement]:
    """Choose the first outermost visible atom in document order for each direction."""
    for trial in trials():
        if trial.mode != "node-x" or trial.source == trial.original:
            continue
        doc = CDXMLDocument.from_file(trial.source)
        points = [
            (node.id, p)
            for node in doc.find(Node)
            if _on_page(node) and (p := node.position) is not None
        ]
        for direction, dx, dy in _DIRECTIONS:
            atom, p = max(points, key=lambda pair: pair[1].x * dx + pair[1].y * dy)
            if atom is None:
                raise ValueError(f"{trial.name}: outer atom has no ID")
            for distance in _DISTANCES:
                target = Point2D(round(p.x + dx * distance, 6), round(p.y + dy * distance, 6))
                yield Movement(trial.source, atom, direction, distance, target)


def capture_movements() -> dict[str, object]:
    return capture_viewports(movements())


def check_movements(raw: object) -> str:
    cases = list(movements())
    digests = checked_digests(raw, cases)
    for case in cases:
        document = case.edit()
        view = Viewports.render(document)
        if view.fingerprint(case, document) != digests[case.name]:
            raise ValueError(f"{case.name}: stale movement output")
    return f"Viewport {len(cases)} outward edits, no clipped foreground"
