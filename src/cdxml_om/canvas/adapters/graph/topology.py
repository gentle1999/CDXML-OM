"""Resolve ordered molecular references after every endpoint has a logical handle."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from functools import partial
from typing import TypeAlias

from cdxml_om._generated.creation import BondValues
from cdxml_om._generated.models import Bond, Fragment, Node, Page

from ...chemistry import ChemicalSite, MolecularRelations, SiteBond
from ...drawing import Surface
from ...parts import Member
from ...structure import Atom, Molecule
from ..context import Projection
from ..readers import optional
from .atoms import read_label
from .labels import write_labels
from .specifications import atom_values, detail_bond, read_atom, read_bond, read_fragment
from .stereo import recover_center, recover_depth_frame, write_stereo
from .values import Scale, explicit, pen_values, read_pen

_Sites: TypeAlias = dict[Node, ChemicalSite]
_Links: TypeAlias = dict[Bond, SiteBond]


class _Recovery:
    """Use temporary keys for sites which have chemistry but no drawing point."""

    def __init__(self, ctx: Projection) -> None:
        self.ctx = ctx
        self.sites: _Sites = {}
        self.links: _Links = {}
        self.vertices: dict[Molecule, list[Node]] = defaultdict(list)
        self.bonds: dict[Molecule, list[Bond]] = defaultdict(list)

    def read_sites(self, owner: Molecule) -> None:
        graph = self.ctx.native(owner, Fragment)
        if len(graph.nodes) == len(owner.atoms):
            return
        origin = self.ctx.point(owner, owner.world.origin)
        scale = Scale(self.ctx, self.ctx.zoom(owner))
        for node in graph.nodes:
            # Invalid coordinates remain subject to native diagnostics. Do not
            # turn an invalid position into a deliberately unplaced atom.
            if node.is_explicit(Node.position) or node.is_explicit(Node.xyz):
                continue
            spec = optional(partial(read_atom, self.ctx, node, origin, scale.zoom, 0))
            if spec is not None:
                self.sites[node] = ChemicalSite(spec, scale.color(explicit(node, Node.color)))
                self.vertices[owner].append(node)

    def resolve(self, value: Node) -> Atom | ChemicalSite | None:
        if value in self.sites:
            return self.sites[value]
        item = self.ctx.logical.get(value)
        return item if isinstance(item, Atom) else None

    def read_site_bonds(self, owner: Molecule) -> None:
        """Only inspect links that actually reference an unplaced atom."""
        for node in self.vertices[owner]:
            for ref in node.document.references_to(node):
                native = ref.source
                if not isinstance(native, Bond) or native in self.links:
                    continue
                first, last = explicit(native, Bond.begin), explicit(native, Bond.end)
                if first is not node and last is not node:
                    continue
                if first is None or last is None or native.parent is None:
                    continue
                start, end = self.resolve(first), self.resolve(last)
                host = self.ctx.logical.get(native.parent)
                if (
                    start is None
                    or end is None
                    or not isinstance(host, (Molecule, Surface))
                    or host.sheet is not owner.sheet
                ):
                    continue
                scale = Scale(self.ctx, self.ctx.zoom(host))
                spec = read_bond(self.ctx, native, scale.zoom, reversed=False)
                pen = read_pen(native, scale.zoom)
                color = scale.color(explicit(native, Bond.color))
                self.links[native] = SiteBond(host, start, end, spec, pen, color)
                self.bonds[owner].append(native)

    def restore(self, item: Molecule) -> None:
        graph = self.ctx.native(item, Fragment)
        for atom in item.atoms:
            if atom.spec and (atom.spec.coordination_projections or atom.spec.stereo_center):
                recover_depth_frame(atom)
            if atom.spec and atom.spec.shape:
                optional(partial(recover_center, self.ctx, atom))
            if atom.spec is None or atom.spec.automatic:
                if label := optional(partial(read_label, self.ctx, atom)):
                    atom.__cdxml_restore_label__(label)
            # A missing directional row matters even when the strokes intersect.
            spatial = atom.spec.spatial if atom.spec else None
            if item.incident(atom) or (spatial is not None and not spatial.planar):
                atom.retain_frame()
        vertices = self.vertices.get(item, ())
        edges = self.bonds.get(item, ())
        self.ctx.bind_members(item, Member.VERTEX, *vertices)
        self.ctx.bind_members(item, Member.EDGE, *edges)
        for node in vertices:
            self.ctx.alias(item, *node.texts)
        # A motion in a reaction can also recenter a caption in another
        # participant. Keep those dependencies even in a detached projection.
        followers = self.ctx.doc.__cdxml_label_cleanup__(graph)
        cleanup = tuple(
            dependent
            for node in followers
            if isinstance(dependent := self.ctx.logical.get(node), Atom)
        )
        # Automatic captions and source rows without an explicit baseline
        # still need the native follower. Other rows have one logical owner.
        delegated = frozenset(
            native
            for target in cleanup
            if (spec := target.spec)
            and spec.letters
            and all(row.offset_cm is not None for row in spec.letters)
            and len((native := self.ctx.native(target, Node)).texts) == len(spec.letters)
        )
        if delegated:
            self.ctx.doc.__cdxml_delegate_labels__(graph, followers, delegated)
        if cleanup:
            for driver in item.atoms:
                driver.retain_frame()
            for target in cleanup:
                for bond in target.molecule.incident(target):
                    bond.start.retain_frame()
                    bond.end.retain_frame()
        relations = MolecularRelations(
            tuple(self.sites[node] for node in vertices),
            tuple(self.links[bond] for bond in edges),
            cleanup,
        )
        item.restore(read_fragment(graph), relations)


def restore_references(ctx: Projection, pages: Iterable[Surface]) -> None:
    """Bind all molecular sites before resolving ordered, possibly cross-page rows."""
    recovery = _Recovery(ctx)
    molecules = tuple(item for page in pages for item in page.find(Molecule))
    for item in molecules:
        recovery.read_sites(item)
    for owner in recovery.vertices:
        recovery.read_site_bonds(owner)
    for item in molecules:
        recovery.restore(item)


class _Placement:
    def __init__(self, ctx: Projection) -> None:
        self.ctx = ctx
        self.sites: dict[ChemicalSite, Node] = {}

    def vertex(self, value: Atom | ChemicalSite) -> Node:
        if isinstance(value, ChemicalSite):
            return self.sites[value]
        return self.ctx.native(value, Node)

    def place_site(self, item: Molecule, site: ChemicalSite, index: int) -> None:
        graph = self.ctx.native(item, Fragment)
        row = atom_values(self.ctx, item, site.spec)
        if site.color is not None:
            row["color"] = self.ctx.color(site.color)
        node = self.sites[site] = graph.nodes.create(**row)
        self.ctx.bind_members(item, Member.VERTEX, node, start=index)
        write_labels(self.ctx, item, node, site.spec)

    def place_link(self, item: Molecule, link: SiteBond, index: int) -> None:
        owner = link.owner
        host = (
            self.ctx.native(owner, Fragment)
            if isinstance(owner, Molecule)
            else self.ctx.container(owner)
        )
        if isinstance(host, Page):
            host = host.groups.create()
        scale = Scale(self.ctx, self.ctx.zoom(owner))
        pen = pen_values(self.ctx.doc.root, scale.zoom, link.pen)
        row = BondValues(
            begin=self.vertex(link.start),
            end=self.vertex(link.end),
            line_width=pen.line_width,
            bold_width=pen.bold_width,
            margin_width=pen.margin_width,
            hash_spacing=pen.hash_spacing,
            color=scale.index(link.color),
        )
        detail_bond(self.ctx, row, link.spec, scale.zoom)
        bond = host.bonds.create(**row)
        self.ctx.bind_members(item, Member.EDGE, bond, start=index)


def apply_references(ctx: Projection, items: tuple[Molecule, ...]) -> None:
    """Place the undrawn sites and edges before resolving their ordered rows."""
    placement = _Placement(ctx)
    for item in items:
        for index, site in enumerate(item.relations.sites):
            placement.place_site(item, site, index)
    for item in items:
        for index, edge in enumerate(item.relations.edges):
            placement.place_link(item, edge, index)
        write_stereo(ctx, item)
