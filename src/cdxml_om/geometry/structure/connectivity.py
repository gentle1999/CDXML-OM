"""Coordinate-independent chemical adjacency and reverse ring dependencies."""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Iterable, Iterator

from cdxml_om._generated.enums import BondDisplay as Display
from cdxml_om._generated.enums import BondOrder
from cdxml_om._generated.models import Bond, Fragment, Node

from ..cache import CacheHistory
from ..visibility import bond_stroke_order


class Connectivity:
    """Position-independent indices, shared by every clean view of this sheet."""

    def __init__(self) -> None:
        self.nodes: dict[Node, int] = {}
        self.labeled: dict[Fragment, set[Node]] = defaultdict(set)
        self.bonds: dict[Bond, int] = {}
        self.neighbors: dict[Node, list[Node]] = defaultdict(list)
        self._dashed: set[Bond] = set()
        self.unsaturated: set[Node] = set()
        self._pending: dict[Bond, tuple[Node, Node]] = {}
        self.rings: dict[Bond, list[Node]] = {}
        self.users: dict[Node, set[Bond]] = defaultdict(set)

    def add_node(self, node: Node) -> None:
        self.nodes[node] = len(self.nodes)
        if isinstance(node.parent, Fragment) and node.texts:
            self.labeled[node.parent].add(node)

    def add_bond(self, bond: Bond, begin: Node, end: Node) -> None:
        self.bonds[bond] = len(self.bonds)
        if bond_stroke_order(bond) in (BondOrder.DOUBLE, BondOrder.AROMATIC):
            self.unsaturated.update((begin, end))
            self._pending[bond] = begin, end
        if bond.display == Display.DASH:
            self._dashed.add(bond)
        else:
            self.neighbors[begin].append(end)
            self.neighbors[end].append(begin)

    def multiple(self, bond: Bond) -> bool:
        return bond in self._pending or bond in self.rings

    def changed(self, bond: Bond) -> bool:
        """Only two style transitions can affect alternate paths through the graph."""
        return (bond in self._dashed) != (bond.display == Display.DASH) or self.multiple(bond) != (
            bond_stroke_order(bond) in (BondOrder.DOUBLE, BondOrder.AROMATIC)
        )

    def replace(self, component: Connectivity) -> None:
        """Install one accepted component without touching global document order."""
        for node in component.nodes:
            self.neighbors[node] = component.neighbors[node]
            self.users[node] = component.users[node]
        self.unsaturated.difference_update(component.nodes)
        self.unsaturated.update(component.unsaturated)
        self._dashed.difference_update(component.bonds)
        self._dashed.update(component._dashed)
        for bond in component.bonds:
            self._pending.pop(bond, None)
            self.rings.pop(bond, None)
        self._pending.update(component._pending)
        self.rings.update(component.rings)

    def preserve(self, history: CacheHistory, component: Connectivity) -> None:
        """A pending bond-order edit replaces only this chemical component."""
        history.rows(self.neighbors, component.nodes)
        history.rows(self.users, component.nodes)
        history.members(self.unsaturated, component.nodes)
        history.members(self._dashed, component.bonds)
        history.rows(self._pending, component.bonds)
        history.rows(self.rings, component.bonds)

    def _ring(self, start: Node, target: Node, *, conjugated: bool = False) -> list[Node]:
        """Shortest alternate path, ignoring the double bond itself."""
        pending = deque([start])
        parent = {start: start}
        while pending:
            node = pending.popleft()
            for other in self.neighbors.get(node, ()):
                if conjugated and other not in self.unsaturated:
                    continue
                if other in parent or (node is start and other is target):
                    continue
                if other is target:
                    path: list[Node] = []
                    while node is not start:
                        path.append(node)
                        node = parent[node]
                    return path
                parent[other] = node
                pending.append(other)
        return []

    def cycle(self, bond: Bond) -> list[Node]:
        """Cache the alternate path that determines the side of a double bond."""
        if endpoints := self._pending.pop(bond, None):
            ring: list[Node] = []
            # A dashed bond does not itself enter the search adjacency list.
            required = 1 if bond in self._dashed else 2
            if all(len(self.neighbors.get(n, ())) >= required for n in endpoints):
                ring = self._ring(*endpoints, conjugated=True) or self._ring(*endpoints)
            self.rings[bond] = ring
            for node in ring:
                self.users[node].add(bond)
        return self.rings.get(bond, [])

    def dependents(self, nodes: Iterable[Node]) -> Iterator[Bond]:
        # A partially measured drawing can have a ring spanning several fragments.
        # Complete the topology once, without projecting any additional edges.
        for bond in tuple(self._pending):
            self.cycle(bond)
        for node in nodes:
            yield from self.users.get(node, ())
