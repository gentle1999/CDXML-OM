"""Hydrate existing fragments without regenerating implicit or expanded chemistry."""

from __future__ import annotations

from functools import partial

from cdxml_om._generated.enums import NodeType
from cdxml_om._generated.models import Fragment, Node
from cdxml_om.core.errors import CodecError, ReferenceResolutionError

from ...chemistry import DefinitionSource, LabelSource
from ...coordinates import ORIGIN
from ...drawing import Surface
from ...structure import ABBREVIATIONS, Atom, Condensed, Molecule
from ...style import Align, Span
from ..context import Projection
from ..graph.abbreviations import definition_source
from ..graph.atoms import AtomTarget
from ..graph.labels import label_source
from ..graph.links import connection
from ..graph.sequences import reverse_nucleotides
from ..graph.specifications import read_atom
from ..roles import (
    label_alignment,
    local_axes,
    magnification,
    orientation,
    restore,
)
from ..text import alignment, read_spans
from . import optional


def _molecule(ctx: Projection, item: Molecule, graph: Fragment) -> None:
    if pose := local_axes(graph, item.parent):
        restore(item, pose)
    ctx.bind(item, graph)
    atoms: dict[Node, Atom] = {}
    nodes = tuple(reversed(graph.nodes)) if reverse_nucleotides(graph) else graph.nodes
    for node in nodes:
        try:
            p = node.position or (node.geometry.position if node.xyz else None)
            symbol = AtomTarget.read_symbol(node)
            color = ctx.atom_ink(node)
            authored = label_alignment(node)
            align = alignment(node.texts[0]) if node.texts else authored or Align.LEFT
            abbreviation = (
                authored is not None
                and node.node_type is NodeType.NICKNAME
                and symbol in ABBREVIATIONS
                and len(node.fragments) == 1
            )
            spans: tuple[Span, ...] = ()
            if node.fragments and not abbreviation and node.texts:
                spans = read_spans(node.texts[0], ctx)
        except (CodecError, ReferenceResolutionError):
            # Keep this atom and dependent links in the retained graph.
            continue
        if p is None:
            # A multiattachment point may be defined entirely by other atoms.
            continue
        origin = p.x, p.y
        at = ctx.local(item, origin)
        zoom, turn = magnification(node), orientation(node)
        scale = ctx.zoom(item) * zoom
        angle = ctx.angle(item) + turn
        definition = None
        if abbreviation:
            definition = (
                optional(partial(definition_source, node.fragments[0], symbol))
                or DefinitionSource.CUSTOM
            )
        captions = optional(partial(label_source, ctx, node, symbol, authored, scale, definition))
        spec = optional(
            partial(
                read_atom,
                ctx,
                node,
                origin,
                scale,
                angle,
                label_source=captions or LabelSource.EXPLICIT,
                definition=definition,
            )
        )
        if node.fragments and not abbreviation:
            atom: Atom = Condensed(item, at, spans or (Span(symbol),), color, align, spec=spec)
        else:
            atom = Atom(item, at, symbol, color, align, spec=spec)
        atom.rotate(turn)
        atom.scale(zoom)
        item.add_atom(atom)
        if isinstance(atom, Condensed):
            _molecule(ctx, atom.contents, node.fragments[0])
        ctx.bind(atom, node)
        atoms[node] = atom
        ctx.alias(atom, *node.texts)
    for link in graph.bonds:
        try:
            bond = connection(ctx, link, atoms)
        except (CodecError, ReferenceResolutionError):
            # Keep diagnostic links in the source, never attach to a guessed atom.
            continue
        if bond is not None:
            item.connect(bond, existing=True)
            ctx.bind(bond, link)


def read_molecule(graph: Fragment, ctx: Projection, parent: Surface) -> Molecule:
    """Hydrate a graph after resolving its explicit role and specialized shapes."""
    item = Molecule(parent, ORIGIN)
    _molecule(ctx, item, graph)
    return item
