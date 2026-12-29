"""Editable atom graphs, including the native definitions behind condensed labels."""

from __future__ import annotations

from collections.abc import Iterator

from cdxml_om._generated.models import Bond, Fragment, Node
from cdxml_om.geometry.operations.context import FollowerTarget
from cdxml_om.geometry.operations.pens import PenTarget

from ...changes import Change, Control, additions
from ...chemistry import BondStyle
from ...structure import Atom, Condensed, Molecule
from ..context import Container, Delta, Projection
from ..protocol import place_members
from ..roles import Hint, Role, has_hint
from .atoms import AtomTarget, recolor
from .contacts import initialize_contacts
from .links import connection_values, moving_contacts, retire_attachment, scale_bond
from .specifications import fragment_values


def _extend(ctx: Projection, item: Molecule, graph: Fragment, change: Change | None) -> None:
    new_atoms = additions(change, Control.CHILDREN, item.added_atoms)
    new_edges = additions(change, Control.LINKS, item.added_bonds)
    targets = [AtomTarget.of(atom) for atom in new_atoms]
    rows = [target.values(ctx) for target in targets]
    # ChemDraw starts an uncapped nucleotide chain at the last stored node
    # and writes the nodes in paint order on Save As. Both orders must agree
    # or a second native cleanup reverses the diagram after reopening it.
    if item.spec and item.spec.reverse_sequence_nodes and not graph.nodes:
        targets.reverse()
        rows.reverse()
        for row, atom in zip(rows, new_atoms, strict=True):
            row["z"] = ctx.z(atom.layer)
    nodes = graph.nodes.create_many(rows)
    for target, node in zip(targets, nodes, strict=True):
        atom = target.atom
        ctx.bind(atom, node)
        if isinstance(atom, Condensed):
            if not atom.contents.atoms and atom.spec is None:
                raise ValueError("a condensed label needs an inner graph")
            molecule(atom.contents, ctx, node)
        target.complete(ctx, node)
    bonds = graph.bonds.create_many([connection_values(ctx, edge) for edge in new_edges])
    for edge, native in zip(new_edges, bonds, strict=True):
        ctx.bind(edge, native)
        if change:
            ctx.track(native.begin, native.end)
    if change and new_edges:
        # Connecting a previously isolated carbon can hide its automatic label.
        # Reconsider only the actual endpoints of the added bonds.
        for atom in dict.fromkeys(a for edge in new_edges for a in (edge.start, edge.end)):
            if atom.symbol == "C" and not isinstance(atom, Condensed):
                node = ctx.native(atom, Node)
                if not node.texts:
                    target = AtomTarget.of(atom)
                    if node.label_size is not None:
                        target.sync_size(ctx, node)
                    if target.cumulene:
                        target.complete(ctx, node)
    if not change:
        # A projected stereochemical view can put two distinct vertices
        # exactly on top of one another. Keep the edge, but it has no line
        # segment for the intersection index. A newly collapsed edge must
        # still be rejected, including an edit of a previously valid bond.
        initialize_contacts(
            ctx,
            [
                bond
                for edge, bond in zip(new_edges, bonds, strict=True)
                if edge.spec is None
                or edge.start.world.origin != edge.end.world.origin
                or edge.start.reference_world.origin != edge.end.reference_world.origin
            ],
        )


def molecule(item: Molecule, ctx: Projection, parent: Container | Node) -> None:
    graph = ctx.bind(item, parent.fragments.create(**fragment_values(item.spec)))
    ctx.relations.mark(graph, Role.MOLECULE)
    _extend(ctx, item, graph, None)
    place_members(item, ctx, graph)


def molecule_pens(item: Molecule, ctx: Projection) -> Iterator[PenTarget]:
    zoom = ctx.zoom(item)
    for edge in item.bonds:
        if edge in ctx.objects:
            yield scale_bond(ctx.native(edge, Bond), zoom, edge.pen)


def update_molecule(item: Molecule, ctx: Projection, delta: Delta) -> None:
    graph = ctx.native(item, Fragment)
    if (
        (delta.angle or delta.scale != 1 or Control.LINKS in delta.change)
        and not has_hint(graph, Hint.ROLE)
        and item.has_bold_bonds
    ):
        # Turning or connecting bold segments can make an imported molecule
        # indistinguishable from horizontal energy levels on the next read.
        ctx.relations.mark(graph, Role.MOLECULE)
    if delta.angle:
        ctx.track(*graph.nodes)
    if Control.CHILDREN in delta.change or Control.LINKS in delta.change:
        _extend(ctx, item, graph, delta.change)


def paint_atom(item: Atom, ctx: Projection, delta: Delta) -> None:
    recolor(ctx, ctx.native(item, Node), item)


def follow_atom(item: Atom, ctx: Projection, delta: Delta) -> FollowerTarget | None:
    previous = delta.change.before[Control.ELEMENT]
    assert isinstance(previous, str)
    target = AtomTarget.of(item).carried_label(ctx, ctx.native(item, Node), previous)
    if target is None:
        return None
    return target._replace(parameters=moving_contacts(ctx, item, previous))


def update_atom(item: Atom, ctx: Projection, delta: Delta) -> None:
    previous = delta.change.before[Control.ELEMENT]
    assert isinstance(previous, str)
    AtomTarget.of(item).revise(ctx, ctx.native(item, Node), previous)


def track_atom(item: Atom, ctx: Projection, delta: Delta) -> None:
    node = ctx.native(item, Node)
    if Control.ELEMENT in delta.change:
        previous = delta.change.before[Control.ELEMENT]
        assert isinstance(previous, str)
        retire_attachment(node, previous, item)
    ctx.track(node)
    if item.symbol == "C" and any(
        edge.style is BondStyle.BOLD for edge in item.molecule.incident(item)
    ):
        ctx.relations.mark(ctx.native(item.molecule, Fragment), Role.MOLECULE)
