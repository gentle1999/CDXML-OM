"""Geometry shared by structural layout and the drawing backend."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, MutableMapping
from dataclasses import dataclass
from math import radians, sin
from statistics import median

from cdxml_om._generated.enums import BondDisplay as Display
from cdxml_om._generated.enums import (
    BondOrder,
    DoublePosition,
    ExternalConnectionType,
    LabelJustification,
)
from cdxml_om._generated.models import Bond, ColoredMolecularArea, Fragment, Node, Text
from cdxml_om.core.errors import CodecError, ReferenceResolutionError
from cdxml_om.core.revisions import RevisionMap

from ..cache import CacheHistory, Patch, commit, fork
from ..coordinates import STORED, Coordinates
from ..effects import Effect
from ..primitives import Vec
from ..style import DrawingStyle, fixed_bond_spacing
from ..text.ink import LabelInk
from ..text.placement import implicit_name
from ..visibility import (
    above_crossing,
    bond_stroke_order,
    label_charge,
    label_doublet,
    sheet,
    visible,
)
from .connectivity import Connectivity
from .spatial import BondIndex


@dataclass(frozen=True, slots=True)
class Edge:
    bond: Bond
    begin: Node
    end: Node
    a: Vec
    b: Vec

    @property
    def vector(self) -> Vec:
        return self.b - self.a

    def opposite(self, node: Node) -> Node:
        return self.end if node is self.begin else self.begin

    def direction(self, node: Node) -> Vec:
        """The unit vector pointing away from this endpoint."""
        return self.vector.unit(tolerance=0) * (1 if node is self.begin else -1)

    @property
    def crossed(self) -> bool:
        """The Wavy code switches tracks only on a double bond."""
        return self.stroke_order == BondOrder.DOUBLE and self.bond.display == Display.WAVY

    @property
    def stroke_order(self) -> BondOrder:
        """Select the paint style without changing the chemical order in CDXML."""
        return bond_stroke_order(self.bond)

    @property
    def single_track(self) -> bool:
        """Special chemical bonds use one pen and keep independent end faces."""
        return self.stroke_order in (
            BondOrder.SINGLE,
            BondOrder.IONIC,
            BondOrder.HYDROGEN,
            BondOrder.THREE_CENTER,
        )


@dataclass(slots=True)
class Neighborhood:
    """Coordinates, contact geometry and remote ink depending on an edit."""

    nodes: set[Node]
    edges: set[Bond]
    marks: set[Bond | ColoredMolecularArea]


@dataclass(slots=True)
class ContactChanges:
    """A join contributes to a vertex's extent without changing its label."""

    marks: set[Node | Bond]
    joints: set[Node]


class Network:
    """Positions and visible bonds before text exclusion or pen selection."""

    def __init__(self, coords: Coordinates = STORED) -> None:
        self.coords = coords
        self.labels: MutableMapping[Node, LabelInk] = RevisionMap()
        self.coincident: set[Node] = set()
        self.points: MutableMapping[Node, Vec] = {}
        self.edges: MutableMapping[Bond, Edge] = {}
        self.incident: MutableMapping[Node, list[Edge]] = {}
        self._topology = Connectivity()
        self._replacement: Connectivity | None = None
        self._spatial = BondIndex()
        # Ink adjacency excludes hidden strokes. Their endpoint contacts
        # still belong to the drawing and must survive a save while hidden.
        self._segment_order: dict[Bond, int] | None = None
        self._unpainted: dict[Node, list[Bond]] = {}
        self._segments: MutableMapping[Bond, tuple[Vec, Vec]] = {}
        # An indexed attachment may start using a glyph after a label is
        # added or retyped. Keep its dependency even when the label is absent.
        self._attachments: MutableMapping[Node, frozenset[Bond]] = {}
        self._label_changes: dict[Node, bool] = {}
        self._residue_pitches: MutableMapping[Fragment, tuple[float, tuple[Bond, ...]]] = (
            RevisionMap()
        )
        self._closures: MutableMapping[Fragment, frozenset[Bond]] = RevisionMap()

    def closure_points(self, edge: Edge) -> Iterator[Vec]:
        """A sequence return has to clear even distant branches of this fragment."""
        owner = edge.bond.parent
        if isinstance(owner, Fragment):
            registered = self._closures.get(owner, frozenset())
            if edge.bond not in registered:
                self._closures[owner] = registered | {edge.bond}
            for node in owner.nodes:
                if node in self.points:
                    yield self.points[node]

    def residue_pitch(self, edge: Edge, default: float) -> float:
        """Generic chains use their own median span for wrap detection and turns."""
        owner = edge.bond.parent
        if (
            not isinstance(owner, Fragment)
            or edge.begin.external_connection_type is not ExternalConnectionType.RESIDUE
        ):
            return default
        if owner not in self._residue_pitches:
            lengths: list[float] = []
            sloped: list[Bond] = []
            for bond in owner.bonds:
                if link := self.edges.get(bond):
                    span = self.points[link.end] - self.points[link.begin]
                    lengths.append(span.length)
                    if span.y:
                        sloped.append(bond)
            self._residue_pitches[owner] = median(lengths), tuple(sloped)
        return self._residue_pitches[owner][0]

    def ordered(self, bonds: Iterable[Bond]) -> list[Bond]:
        order = self._segment_order or self._topology.bonds
        return sorted(bonds, key=order.__getitem__)

    def index_unpainted(self, bonds: list[Bond]) -> None:
        """Include suppressed shafts in the spatial index only, never in ring or label ink."""
        if len(bonds) == len(self.edges):
            return
        self._segment_order = {bond: i for i, bond in enumerate(bonds)}
        for bond in bonds:
            if bond in self.edges:
                continue
            try:
                first, last = bond.begin, bond.end
            except (CodecError, ReferenceResolutionError):
                continue
            if not (sheet(first) is sheet(last) is sheet(bond)):
                continue
            for node in (first, last):
                self._unpainted.setdefault(node, []).append(bond)
            self._segment(bond)

    def _segment(self, bond: Bond) -> None:
        if old := self._segments.pop(bond, None):
            self._spatial.remove(bond, *old)
        try:
            first, last = self.coords.anchor(bond.begin), self.coords.anchor(bond.end)
        except (CodecError, ReferenceResolutionError):
            # An unrelated malformed, hidden shaft cannot supply a segment.
            return
        if first is not None and last is not None:
            line = self._segments[bond] = Vec.of(first), Vec.of(last)
            self._spatial.add(bond, *line)

    def has_segment(self, bond: Bond) -> bool:
        return bond in self.edges or bond in self._segments

    def segment(self, bond: Bond) -> tuple[Vec, Vec]:
        """Structural endpoints, independent of visible glyph attachment offsets."""
        if edge := self.edges.get(bond):
            return self.points[edge.begin], self.points[edge.end]
        return self._segments[bond]

    def incident_segments(self, node: Node) -> Iterator[Bond]:
        for edge in self.incident.get(node, ()):
            yield edge.bond
        for bond in self._unpainted.get(node, ()):
            if bond in self._segments:
                yield bond

    def component(self, bond: Bond) -> tuple[Bond, ...]:
        """Collect even dashed links, which can join distinct ring systems."""
        if bond not in self.edges:
            return ()
        active = [self.edges[bond].begin]
        nodes = set(active)
        bonds: set[Bond] = set()
        while active:
            node = active.pop()
            for edge in self.incident[node]:
                bonds.add(edge.bond)
                if (neighbor := edge.opposite(node)) not in nodes:
                    nodes.add(neighbor)
                    active.append(neighbor)
        return tuple(self.ordered(bonds))

    def ring_inputs(self, bonds: Iterable[Bond]) -> Iterator[Bond]:
        """These ink owners can change side when a neighboring order changes."""
        return (bond for bond in bonds if self._topology.multiple(bond))

    def restyle(self, component: tuple[Bond, ...]) -> set[Bond]:
        """A change in conjugation can redirect a remote double bond's alternate path."""
        if not any(self._topology.changed(bond) for bond in component):
            return set()
        replacement = self._replacement = Connectivity()
        for bond in component:
            edge = self.edges[bond]
            for node in (edge.begin, edge.end):
                replacement.nodes[node] = self._topology.nodes[node]
            replacement.add_bond(bond, edge.begin, edge.end)
        return {bond for bond in component if replacement.cycle(bond) != self._topology.cycle(bond)}

    def candidates(self, bond: Bond) -> set[Bond]:
        """Possible contacts by point extent. The exact test still uses the live graph."""
        return self._spatial.candidates(*self.segment(bond), self._segment_order or self.edges)

    def labeled(self, fragment: Fragment) -> Iterable[Node]:
        for node in self._topology.labeled.get(fragment, ()):
            if self._label_changes.get(node, True):
                yield node
        for node, added in self._label_changes.items():
            if added and node.parent is fragment:
                yield node

    def neighborhood(self, seeds: Iterable[Node | Bond]) -> Neighborhood:
        """A change to an edge also affects joins, both labels and ring orientation."""
        nodes: set[Node] = set()
        edges: set[Bond] = set()
        marks: set[Bond | ColoredMolecularArea] = set()
        for vertex in seeds:
            if isinstance(vertex, Node):
                nodes.add(vertex)
            else:
                marks.add(vertex)
                if edge := self.edges.get(vertex):
                    nodes.update((edge.begin, edge.end))
        if nodes:
            marks.update(self._topology.dependents(nodes))
            # A changed pitch can turn even a distant diagonal into a return.
            if self._residue_pitches or self._closures:
                for owner in {node.parent for node in nodes}:
                    if isinstance(owner, Fragment):
                        marks.update(self._closures.get(owner, ()))
                        if owner in self._residue_pitches:
                            marks.update(self._residue_pitches[owner][1])
        for node in tuple(nodes):
            for edge in self.incident.get(node, ()):
                edges.add(edge.bond)
                nodes.add(edge.opposite(node))
        # A branch across an unsaturated junction selects the alternate
        # stroke. Both implicit and automatically placed saved symbols
        # at the far end can follow its new midline.
        for node in tuple(nodes):
            if len(arms := self.incident.get(node, ())) in (2, 3):
                for arm in arms:
                    if self._topology.multiple(arm.bond):
                        tip = arm.opposite(node)
                        if self.degree(tip) == 1 and len(tip.texts) <= 1:
                            nodes.add(tip)
        for node in nodes:
            marks.update(e.bond for e in self.incident.get(node, ()))
        # Crossings and colored areas can live outside the chemical component.
        for item in (*nodes, *marks):
            for link in item.document.references_to(item):
                if isinstance(link.source, (ColoredMolecularArea, Bond)):
                    marks.add(link.source)
        return Neighborhood(nodes, edges, marks)

    def trial(self, style: DrawingStyle) -> Network:
        """Isolate mutable caches even when only a label's ink will change."""
        result = Network(style.coords)
        result._topology = self._topology
        result._spatial = self._spatial.trial()
        result._segment_order = self._segment_order
        result._unpainted = self._unpainted
        if self._unpainted:
            result._segments = Patch(self._segments)
        self.labels, result.labels = fork(self.labels)
        self._closures, result._closures = fork(self._closures)
        self._residue_pitches, result._residue_pitches = fork(self._residue_pitches)
        result.incident = Patch(self.incident)
        result._attachments = Patch(self._attachments)
        result.points = Patch(self.points)
        result.edges = Patch(self.edges)
        return result

    def rebuild(
        self,
        region: Neighborhood,
        moved: set[Node],
        style: DrawingStyle,
        *,
        restored: set[Node | Bond] | None = None,
    ) -> Network:
        """Reproject a movement over the previous graph in document order."""
        result = self.trial(style)
        result.reproject(region, moved, style, restored=restored)
        return result

    def reproject(
        self,
        region: Neighborhood,
        moved: set[Node],
        style: DrawingStyle,
        *,
        restored: set[Node | Bond] | None = None,
    ) -> None:
        """Only drivers need coordinates. Neighbors retain their points but lose their ink."""
        if self._residue_pitches:
            for node in moved:
                if isinstance(owner := node.parent, Fragment):
                    self._residue_pitches.pop(owner, None)
        if self._unpainted:
            for bond in {b for node in moved for b in self._unpainted.get(node, ())}:
                self._segment(bond)
        for bond in region.edges:
            if old := self.edges.get(bond):
                self._spatial.remove(bond, self.points[old.begin], self.points[old.end])
        touched = {n for n in region.nodes if n in self.points}
        for node in touched:
            self.labels.pop(node, None)
        for node in sorted(touched & moved, key=self._topology.nodes.__getitem__):
            with style.reading(node):
                self.add_node(node, style)
        glyphs: dict[Node, Vec] = {}
        for bond in self.ordered(region.edges):
            with style.reading(bond):
                if restored is None:
                    self.connect(bond, style)
                else:
                    self._restore_contacts(self.edges[bond], moved, restored, glyphs, style)
        for node in touched:
            self.incident[node] = [
                self.edges[e.bond] for e in self.incident[node] if e.bond in self.edges
            ]

    def _restore_contacts(
        self,
        old: Edge,
        moved: set[Node],
        restored: set[Node | Bond],
        glyphs: dict[Node, Vec],
        style: DrawingStyle,
    ) -> None:
        """Put solved input points back on an existing shaft for a preview amendment.

        The inverse restores controls, never topology. A stationary endpoint
        may still belong to another active draft. Retain its exact contact and
        only refresh the glyphs whose own controls changed, once per node.
        """
        bond, begin, end = old.bond, old.begin, old.end
        if bond in restored:
            self._index(begin, bond, bond.begin_attach)
            self._index(end, bond, bond.end_attach)
        ends = [old.a, old.b]
        for i, node in enumerate((begin, end)):
            if node not in moved and node not in restored and bond not in restored:
                continue
            if bond in self._attachments.get(node, ()):
                if node not in glyphs:
                    glyphs[node] = self._attachment(node)
                ends[i] = glyphs[node]
            else:
                ends[i] = self.points[node]
        a, b = ends
        if a == b:
            style.issue(bond, "coincident endpoints")
            return
        if a != old.a or b != old.b:
            self.edges[bond] = Edge(bond, begin, end, a, b)
        self._spatial.add(bond, self.points[begin], self.points[end])

    def contacts(
        self, vertices: Iterable[Node | Bond], effect: Effect | None = None
    ) -> ContactChanges | None:
        """Refresh label cutouts and joins without reprojecting atom positions.

        A glyph attachment can move a shaft even when neither atom moved.
        Only a collapsed shaft changes connectivity and requires a new graph.
        """
        dirty: set[Node | Bond] = set()
        joints: set[Node] = set()
        shafts: set[Bond] = set()
        cutouts: set[Bond] = set()
        retarget: set[Bond] = set()
        for vertex in vertices:
            if isinstance(vertex, Node):
                self.labels.pop(vertex, None)
                dirty.add(vertex)
                for side in self.incident.get(vertex, ()):
                    dirty.add(side.bond)
                    # Trimming a diagonal at a label changes the angle of the
                    # exclusion strip along its full length, including remote cuts.
                    try:
                        if side.crossed:
                            cutouts.add(side.bond)
                    except CodecError:
                        pass  # Let the renderer report the invalid stroke.
                if self._attachments.get(vertex) and (
                    not vertex.texts or self.attachment_changed(vertex.texts[0])
                ):
                    retarget.update(self._attachments[vertex])
                parent = vertex.parent
                if isinstance(parent, Fragment) and vertex in self.points:
                    present = bool(vertex.texts)
                    if present != (vertex in self._topology.labeled.get(parent, ())):
                        self._label_changes[vertex] = present
                    else:
                        self._label_changes.pop(vertex, None)
            elif vertex in self.edges:
                shafts.add(vertex)
                if effect is Effect.ATTACHMENT:
                    retarget.add(vertex)
        for bond in retarget:
            old = self.edges[bond]
            edge = self._edge(bond, old.begin, old.end)
            if old == edge:
                continue
            if edge.a == edge.b:
                return None
            self.edges[bond] = edge
            for endpoint in (edge.begin, edge.end):
                self.incident[endpoint] = [
                    edge if e.bond is bond else e for e in self.incident[endpoint]
                ]
            shafts.add(bond)
        for bond in shafts:
            edge = self.edges[bond]
            if effect is Effect.LAYER:
                dirty.add(bond)
            else:
                for endpoint in (edge.begin, edge.end):
                    joints.add(endpoint)
                    dirty.update(e.bond for e in self.incident[endpoint])
                    if (
                        self.degree(endpoint) == 1
                        and len(endpoint.texts) <= 1
                        and (self._topology.multiple(bond) or effect is Effect.TOPOLOGY)
                    ):
                        dirty.add(endpoint)
                        self.labels.pop(endpoint, None)
        for bond in cutouts | shafts:
            for link in bond.document.references_to(bond):
                if not isinstance(source := link.source, Bond) or source not in self.edges:
                    continue
                # Changing the order can also *remove* a gap from the old
                # background stroke. A pen change only affects lower strokes.
                try:
                    if effect is not Effect.LAYER and not above_crossing(source, bond):
                        continue
                except CodecError:
                    pass  # Preserve the renderer's diagnostics for an unreadable Z.
                dirty.add(source)
        return ContactChanges(dirty, joints)

    def preserve(self, history: CacheHistory) -> None:
        """Retain both sides of any endpoint, contact or ring being replaced."""
        history.watch(self.labels)
        history.watch(self._closures)
        history.watch(self._residue_pitches)
        history.patch(self._segments)
        history.patch(self.points)
        history.patch(self.edges)
        history.patch(self.incident)
        history.patch(self._attachments)
        self._spatial.preserve(history)
        if self._replacement is not None:
            self._topology.preserve(history, self._replacement)
        for node in self._label_changes:
            if isinstance(parent := node.parent, Fragment):
                if parent in self._topology.labeled:
                    history.members(self._topology.labeled[parent], (node,))
                else:
                    history.rows(self._topology.labeled, (parent,))

    def publish(self, coords: Coordinates) -> None:
        self.coords = coords
        if self._replacement is not None:
            self._topology.replace(self._replacement)
            self._replacement = None
        for node, added in self._label_changes.items():
            if isinstance(parent := node.parent, Fragment):
                if added:
                    self._topology.labeled[parent].add(node)
                else:
                    self._topology.labeled[parent].discard(node)
        self._label_changes.clear()
        self._spatial.publish()
        self._segments = commit(self._segments)
        self.points = commit(self.points)
        self.edges = commit(self.edges)
        self.incident = commit(self.incident)
        self.labels = commit(self.labels)
        self._closures = commit(self._closures)
        self._residue_pitches = commit(self._residue_pitches)
        self._attachments = commit(self._attachments)

    def add_node(self, node: Node, style: DrawingStyle | None = None) -> None:
        if node not in self._topology.nodes:
            self.incident[node] = []
        point = self.coords.anchor(node)
        if point is None:
            if style:
                style.issue(node, "no 2D position")
            return
        self.points[node] = Vec.of(point)
        if node not in self._topology.nodes:
            self._topology.add_node(node)

    def connect(self, bond: Bond, style: DrawingStyle | None = None) -> None:
        begin, end = bond.begin, bond.end
        if begin not in self.points or end not in self.points:
            if style:
                style.issue(bond, "endpoint outside the visible page or missing coordinates")
            return
        if not self.link(bond, begin, end):
            if style:
                style.issue(bond, "coincident endpoints")

            self.coincident.update((begin, end))

    def degree(self, node: Node) -> int:
        """Coincident visible atoms have a chemical neighbor even without a shaft."""
        return len(self.incident.get(node, ())) or int(node in self.coincident)

    def neighbor(self, node: Node) -> Vec | None:
        """An isolated inspection may ask about a suppressed atom's explicit label.

        A hidden or superseded atom has no direction supplied by visible bonds.
        Use the label's own alignment without adding a vertex to the page graph.
        """
        edges = self.incident.get(node, ())
        return self.points[edges[0].opposite(node)] if len(edges) == 1 else None

    def _advance(self, label: Text) -> float:
        box = self.coords.box(label)
        return (box.right - box.left) / 2 if box else 0.0

    def attachment_changed(self, label: Text) -> bool:
        """Check the exact projected endpoint, including any width rounding."""
        if not isinstance(node := label.parent, Node) or not self._attachments.get(node):
            return False
        point = self._attachment(node)
        for bond in self._attachments[node]:
            if edge := self.edges.get(bond):
                if point != (edge.a if edge.begin is node else edge.b):
                    return True
        return False

    def _index(self, node: Node, bond: Bond, index: int | None) -> None:
        """An attachment can target the second glyph of a two-letter element."""
        attached = self._attachments.get(node, frozenset())
        if index == 1 and bond not in attached:
            self._attachments[node] = attached | {bond}
        elif index != 1 and bond in attached:
            self._attachments[node] = attached - {bond}

    def _endpoint(self, node: Node, bond: Bond, index: int | None) -> Vec:
        self._index(node, bond, index)
        return self._attachment(node) if index == 1 else self.points[node]

    @staticmethod
    def attachment_label(node: Node) -> Text | None:
        """Only a visible left-aligned pair can move an indexed endpoint."""
        if not node.texts:
            return None
        label = node.texts[0]
        if not visible(label) or len(label.plain_text) != 2:
            return None
        return label if label.label_alignment == LabelJustification.LEFT else None

    def _attachment(self, node: Node) -> Vec:
        p = self.points[node]
        # For a left aligned label, p is the centre of the first glyph.
        # The distance between adjacent glyph centres is half their total width.
        if label := self.attachment_label(node):
            return Vec(p.x + self._advance(label), p.y)
        return p

    def _edge(self, bond: Bond, begin: Node, end: Node) -> Edge:
        return Edge(
            bond,
            begin,
            end,
            self._endpoint(begin, bond, bond.begin_attach),
            self._endpoint(end, bond, bond.end_attach),
        )

    def link(self, bond: Bond, begin: Node, end: Node) -> bool:
        """Connect positioned endpoints, skipping coincident points."""
        edge = self._edge(bond, begin, end)
        if edge.a == edge.b:
            return False
        self.edges[bond] = edge
        self._spatial.add(bond, self.points[begin], self.points[end])
        if bond not in self._topology.bonds:
            self._topology.add_bond(bond, begin, end)
            self.incident[begin].append(edge)
            self.incident[end].append(edge)
        return True

    def foreground(self, edge: Edge) -> Iterator[Edge]:
        """Higher strokes can interrupt this bond only across disjoint endpoints."""
        for bond in edge.bond.crossing_bonds:
            if not isinstance(bond, Bond) or not (other := self.edges.get(bond)):
                continue
            if edge.begin in (other.begin, other.end) or edge.end in (other.begin, other.end):
                continue
            if above_crossing(edge.bond, bond):
                yield other

    def neighbors(self, node: Node) -> Iterator[Node]:
        for edge in self.incident.get(node, ()):
            yield edge.opposite(node)

    def ring(self, bond: Bond) -> list[Node]:
        """Intermediate atoms on the alternate path around this drawn double bond."""
        topology = self._topology
        if self._replacement is not None and bond in self._replacement.bonds:
            topology = self._replacement
        return topology.cycle(bond)

    def _has_symbol(self, node: Node) -> bool:
        # Terminal symbols themselves depend on the midline. Consulting the
        # partially built contact map here would make node order significant.
        if node.texts:
            return any(visible(t) and t.plain_text for t in node.texts)
        return bool(implicit_name(node, self.degree(node), label_charge(node), label_doublet(node)))

    def side(self, edge: Edge) -> int:
        """Sign of the offset in screen coordinates. Zero centers both strokes."""
        override = edge.bond.double_position
        if override is not None:
            return double_side(edge.vector, override=override)
        terminal = min(len(self.incident[n]) for n in (edge.begin, edge.end)) < 2
        # Rings have their own inside track even between two labeled atoms.
        ring = [] if terminal else self.ring(edge.bond)
        if not ring and edge.stroke_order == BondOrder.DOUBLE:
            if self._has_symbol(edge.begin) and self._has_symbol(edge.end):
                return 0
        if terminal:
            if edge.stroke_order == BondOrder.DOUBLE:
                for node in (edge.begin, edge.end):
                    if len(arms := self.incident[node]) in (2, 3):
                        branches = (
                            self.points[arm.opposite(node)] - self.points[node]
                            for arm in arms
                            if arm.bond is not edge.bond
                        )
                        return double_side(edge.vector, branches)
            return 0
        # A shorter path through a coordinated metal can share an edge
        # with the conjugated ring on the opposite side.
        if not ring:
            # Adjacent, almost collinear double bonds share a continuous
            # midline through the central atom of a cumulene.
            for n in (edge.begin, edge.end):
                for arm in self.incident[n]:
                    if arm.bond is edge.bond or arm.stroke_order != BondOrder.DOUBLE:
                        continue
                    u, v = edge.direction(n), arm.direction(n)
                    if u.dot(v) < 0 and abs(u.cross(v)) <= sin(radians(10)):
                        return 0
            # An acyclic double bond can have substituents on only one side.
            signs = [
                edge.vector.cross(self.points[v] - edge.a)
                for n in (edge.begin, edge.end)
                for v in self.neighbors(n)
                if v is not edge.begin and v is not edge.end
            ]
            balance = sum(1 if s > 1e-6 else -1 if s < -1e-6 else 0 for s in signs)
            if not balance and len(signs) in (2, 4) and all(abs(s) > 1e-6 for s in signs):
                # A balanced chain still has a full stroke on the axis.
                # Put the shorter track above shallow bonds or to the left
                # of steep ones, independently of endpoint or branch order.
                axis = edge.vector
                if abs(axis.x) >= abs(axis.y):
                    return -1 if axis.x > 0 else 1
                return 1 if axis.y > 0 else -1
            return (balance > 0) - (balance < 0)
        area = sum(edge.vector.cross(self.points[n] - edge.a) for n in ring)
        # The two lobes of a folded ring can cancel to within the
        # coordinate precision. Use the adjacent branch at the leftmost
        # endpoint (topmost on a vertical) to break this tie. Reversing
        # the bond or rounding a remote point must not flip the stroke.
        if abs(area) <= 0.01 * edge.vector.dot(edge.vector) * len(ring):
            near = edge.vector.cross(self.points[ring[-1]] - edge.a)
            far = edge.vector.cross(self.points[ring[0]] - edge.b)
            if near * far < 0:
                area = near if (edge.a.x, edge.a.y) < (edge.b.x, edge.b.y) else far
        return 1 if area > 0 else -1

    def inset(self, node: Node, along: Vec, normal: Vec, distance: float) -> float:
        """Join an offset stroke to the bisector of the inner ring angle."""
        p = self.points[node]
        ratios: list[float] = []
        for other in self.neighbors(node):
            u = (self.points[other] - p).unit()
            sine = u.dot(normal)
            if sine > 1e-5:
                ratios.append((1 + u.dot(along)) / sine)
        return distance * min(max(ratios, default=0.0), 2.0)


def double_side(
    axis: Vec, branches: Iterable[Vec] = (), override: DoublePosition | None = None
) -> int:
    """Offset a terminal double only when the branches agree on a side."""
    if override is not None:
        # In the page's downward y axis, a B-to-E bond pointing up has
        # its Right track at the smaller x (e.g. the acetaldehyde C=O).
        return {DoublePosition.LEFT: 1, DoublePosition.RIGHT: -1, DoublePosition.CENTER: 0}[
            override
        ]
    # Both branches can be on one side, e.g. where a long sequence
    # closure meets a carbonyl. A shallow bend is still drawn centered.
    side = 0
    for branch in branches:
        cross = axis.cross(branch)
        if abs(cross) <= sin(radians(12)) * axis.length * branch.length or cross * side < 0:
            return 0
        side = 1 if cross > 0 else -1
    return side


def track_gap(
    length: float, width: float, gap: float | None, percent: float | None, extra: float = 0.0
) -> float:
    """Parallel stroke separation, in the units of the input lengths."""
    if gap:
        return gap + extra
    return max(length * (percent or 18) / 100 + extra, 2.5 * width)


def spacing(edge: Edge) -> float:
    """Separation between parallel strokes, in document points."""
    bond = edge.bond
    root = bond.document.root
    absolute, percent = bond.bond_spacing_abs, bond.bond_spacing
    if absolute is None and percent is None:
        absolute, percent = root.bond_spacing_abs, root.bond_spacing
    gap = fixed_bond_spacing(absolute, percent)
    width = bond.line_width or root.line_width or 0.6
    bold = (bond.bold_width or root.bold_width or 2.0) if bond.display == Display.BOLD else width
    extra = (bold - width) / 2
    return track_gap(edge.vector.length, width, gap, percent, extra)


def tracks(graph: Network, edge: Edge) -> Iterator[tuple[float, Display]]:
    """Positions of the tracks of a double, aromatic or triple bond."""
    bond = edge.bond
    order = edge.stroke_order
    gap = spacing(edge)
    if order in (BondOrder.DOUBLE, BondOrder.AROMATIC):
        side = graph.side(edge)
        yield (0.0 if side else -gap * 0.5), bond.display
        yield (gap * side if side else gap * 0.5), bond.display2
    else:
        yield 0.0, bond.display
        yield -gap, bond.display2
        yield gap, bond.display2
