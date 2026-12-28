"""Maintain only intersections and text attachment points incident to edited controls."""

from __future__ import annotations

from collections.abc import Mapping
from functools import partial

from cdxml_om._generated.creation import BondValues
from cdxml_om._generated.enums import BondDisplay, BondOrder
from cdxml_om._generated.models import Bond, Fragment, Group, Node, Page
from cdxml_om.geometry.coordinates.state import Parameter
from cdxml_om.geometry.operations.gestures import MotionBatch
from cdxml_om.geometry.operations.pens import PenTarget
from cdxml_om.geometry.structure.crossings import crossing_updates, ordered_crossings
from cdxml_om.geometry.structure.network import Network
from cdxml_om.geometry.visibility import bond_display, sheet

from ...changes import Control
from ...chemistry import BondKind, BondStyle
from ...coordinates import Space
from ...drawing import Page as LogicalPage
from ...drawing import Surface
from ...pens import DEFAULT_PEN, BondPen
from ...structure import Atom, Condensed, Molecule
from ...structure import Bond as Connection
from ...style import RGB, Align, rgb
from ..context import Delta, Projection
from ..dependencies import NONE, Relation, ports
from ..inputs import PEN_DEFAULTS
from ..readers import optional
from .atoms import Approach, approach, refresh_prefix, two_glyph_element
from .contacts import crossing_directions, crossing_peers, crossing_slots, restore_contacts
from .specifications import detail_bond, read_bond
from .topology import apply_references
from .values import pen_values, read_pen

ENDPOINTS = ports(Relation.LINKS, Bond.begin, Bond.end)
CONTACTS = ENDPOINTS | ports(Bond.begin_attach, Bond.end_attach)

_DISPLAY = {
    BondStyle.SOLID: BondDisplay.SOLID,
    BondStyle.BOLD: BondDisplay.BOLD,
    BondStyle.DASHED: BondDisplay.DASH,
    BondStyle.WEDGE: BondDisplay.WEDGE_BEGIN,
    BondStyle.HASHED_WEDGE: BondDisplay.WEDGED_HASH_BEGIN,
    BondStyle.HOLLOW_WEDGE: BondDisplay.HOLLOW_WEDGE_BEGIN,
    BondStyle.WAVY_WEDGE: BondDisplay.WAVY_WEDGE_BEGIN,
    BondStyle.WAVY: BondDisplay.WAVY,
    BondStyle.HASH: BondDisplay.HASH,
    BondStyle.DOT: BondDisplay.DOT,
    BondStyle.DASH_DOT: BondDisplay.DASH_DOT,
    BondStyle.DOTTED_HYDROGEN: BondDisplay.DOTTED_HYDROGEN,
}
_ORDER: dict[int | BondKind, BondOrder] = {
    1: BondOrder.SINGLE,
    2: BondOrder.DOUBLE,
    3: BondOrder.TRIPLE,
    BondKind.DATIVE: BondOrder.DATIVE,
}
_STYLES = {value: style for style, value in _DISPLAY.items()}
_ORDERS = {value: order for order, value in _ORDER.items()}
_REVERSE = {
    BondDisplay.WEDGE_END: BondDisplay.WEDGE_BEGIN,
    BondDisplay.WEDGED_HASH_END: BondDisplay.WEDGED_HASH_BEGIN,
    BondDisplay.HOLLOW_WEDGE_END: BondDisplay.HOLLOW_WEDGE_BEGIN,
    BondDisplay.WAVY_WEDGE_END: BondDisplay.WAVY_WEDGE_BEGIN,
}


def connection(
    ctx: Projection, link: Bond, atoms: Mapping[Node, Atom], *, zoom: float | None = None
) -> Connection | None:
    """Normalize the directed style while keeping unsupported native values intact."""
    left, right = atoms.get(link.begin), atoms.get(link.end)
    if left is None or right is None:
        return None
    display = bond_display(link)
    reverse = display in _REVERSE
    if reverse:
        left, right = right, left
        display = _REVERSE[display]
    factor = ctx.zoom(left.molecule) if zoom is None else zoom
    spec = read_bond(ctx, link, factor, reversed=reverse)
    if 1 in (spec.begin_attach, spec.end_attach):
        left.retain_frame()
        right.retain_frame()
    return Connection(
        left,
        right,
        _ORDERS.get(link.order),
        _STYLES.get(display),
        rgb(ctx.ink(link)),
        read_pen(link, factor),
        spec,
    )


def restore_connection(ctx: Projection, target: Surface | Molecule, native: Bond) -> None:
    """Resolve forward links after every fragment on this page is bound."""
    if native in ctx.logical:
        return

    def resolve() -> tuple[Surface, Connection] | None:
        owner = sheet(native)
        atoms = {
            node: atom
            for node in (native.begin, native.end)
            if sheet(node) is owner and isinstance(atom := ctx.logical.get(node), Atom)
        }
        if native.begin not in atoms or native.end not in atoms:
            return None
        frame = target if isinstance(target, Surface) else Surface.common(*atoms.values())
        edge = connection(ctx, native, atoms, zoom=ctx.zoom(frame))
        return (frame, edge) if edge is not None else None

    if pair := optional(resolve):
        surface, bond = pair
        surface.retain_bond(bond, storage=target)
        ctx.bind(bond, native)


def bond_values(
    ctx: Projection,
    a: Node,
    b: Node,
    color: RGB | None,
    *,
    layer: int,
    order: int | BondKind = 1,
    style: BondStyle = BondStyle.SOLID,
    scale: float = 1,
    pen: BondPen = DEFAULT_PEN,
) -> BondValues:
    ctx.require_inputs(PEN_DEFAULTS)
    dimensions = pen_values(ctx.doc.root, scale, pen)
    values = BondValues(
        begin=a,
        end=b,
        color=ctx.color(color) if color is not None else None,
        z=ctx.z(layer),
        line_width=dimensions.line_width,
        bold_width=dimensions.bold_width,
        margin_width=dimensions.margin_width,
        hash_spacing=dimensions.hash_spacing,
    )
    if order != 1:
        values["order"] = _ORDER[order]
    if style is not BondStyle.SOLID:
        values["display"] = _DISPLAY[style]
    return values


def scale_bond(bond: Bond, zoom: float, pen: BondPen) -> PenTarget:
    """Resolve this edge against its owning graph's final scale."""
    return PenTarget(bond, *pen_values(bond.document.root, zoom, pen))


def connection_values(
    ctx: Projection, edge: Connection, owner: Surface | None = None
) -> BondValues:
    if edge.spec is None and (edge.style is None or edge.order is None):
        raise ValueError("a new bond needs a supported order and style")
    graph = owner or edge.start.molecule
    row = bond_values(
        ctx,
        ctx.native(edge.start, Node),
        ctx.native(edge.end, Node),
        None if edge.spec and edge.color == edge.spec.inherited_color else edge.color,
        layer=graph.layer_of(edge),
        order=edge.order or 1,
        style=edge.style or BondStyle.SOLID,
        scale=ctx.zoom(graph),
        pen=edge.pen,
    )
    row["begin_attach"] = attachment(ctx, edge.start, edge.end)
    row["end_attach"] = attachment(ctx, edge.end, edge.start)
    if edge.spec is not None:
        detail_bond(ctx, row, edge.spec, ctx.zoom(graph))
        if 1 in (edge.spec.begin_attach, edge.spec.end_attach):
            for atom in (edge.start, edge.end):
                if atom.substituted or atom.reference_world != atom.world:
                    ctx.track(ctx.native(atom, Node))
    return row


def _pair(atom: Atom) -> bool:
    if isinstance(atom, Condensed) or not two_glyph_element(atom.symbol):
        return False
    spec = atom.spec
    if not spec:
        return True
    if atom.substituted:
        return not spec.charge
    # A charged or explicitly expanded formula does not have just two glyphs.
    return not spec.charge and (
        not spec.letters
        or (
            len(spec.letters) == 1
            and "".join(part.text for part in spec.letters[0].glyphs) == atom.symbol
        )
    )


def attachment(ctx: Projection, atom: Atom, other: Atom) -> int | None:
    """Approach a two-letter element from the right at its second glyph."""
    if atom.align is Align.LEFT and _pair(atom) and approach(ctx, atom, other) is Approach.RIGHT:
        return 1
    return None


def _contact(ctx: Projection, bond: Bond, atom: Atom, other: Atom) -> Parameter | None:
    # Imported end wedges can have the opposite direction in logical space.
    # Only the physical endpoint owned by this atom may change its index.
    node = ctx.native(atom, Node)
    if bond.begin is node:
        key, old = Bond.begin_attach, bond.begin_attach
    elif bond.end is node:
        key, old = Bond.end_attach, bond.end_attach
    else:
        raise ValueError("an attachment must belong to an incident bond")
    if old in (None, 1) and old != (index := attachment(ctx, atom, other)):
        return Parameter(bond, key.property_id, index)
    return None


def moving_contacts(ctx: Projection, atom: Atom, previous: str) -> tuple[Parameter, ...]:
    """An edited atom owns only the glyph index on its own end of each bond."""
    if not two_glyph_element(previous) and not _pair(atom):
        return ()
    changes: list[Parameter] = []
    for edge in ctx.contacts(atom):
        if edge not in ctx.objects:
            # New connections obtain the same index during materialization.
            continue
        other = edge.end if edge.start is atom else edge.start
        if change := _contact(ctx, ctx.native(edge, Bond), atom, other):
            changes.append(change)
    return tuple(changes)


def project_contacts(
    ctx: Projection,
    pending: Mapping[Space, Delta],
    motions: Mapping[tuple[Space, Space | None], MotionBatch],
) -> set[Bond]:
    """Resolve each moving bond's glyphs from the final logical direction.

    A translated group leaves all internal directions unchanged. A turn can
    change every label in a fragment, and moving just one node can change the
    contact on a stationary neighbour. Structural edits settle during reconnect.
    """
    edges: dict[Connection, None] = {}
    for item, delta in pending.items():
        if isinstance(item, Molecule) and delta.angle:
            for atom in item.atoms:
                if _pair(atom):
                    edges.update(dict.fromkeys(ctx.contacts(atom)))
        if not delta.displacement:
            continue
        if isinstance(item, Atom):
            edges.update(dict.fromkeys(ctx.contacts(item)))
        if isinstance(page := item.sheet, Surface):
            edges.update(dict.fromkeys(page.boundary_bonds(item)))

    projected: set[Bond] = set()
    for edge in edges:
        left, right = edge.start, edge.end
        batch = motions.get((left.sheet, left.definition))
        if batch is None or edge not in ctx.objects or not edge.visible:
            continue
        bond = ctx.native(edge, Bond)
        for atom, other in ((left, right), (right, left)):
            if not _pair(atom):
                continue
            if (change := pending.get(atom)) and Control.ELEMENT in change.change:
                # Its own follower publishes the attachment with the new label.
                if not change.followed:
                    break
                continue
            with ctx.projecting(NONE, item=atom, reads=CONTACTS):
                if parameter := _contact(ctx, bond, atom, other):
                    batch.parameters.append(parameter)
        else:
            projected.add(bond)
    return projected


def retire_attachment(node: Node, previous: str, atom: Atom) -> None:
    """Drop the old second glyph on incident edges, including imported edges."""
    if not two_glyph_element(previous) or _pair(atom):
        return
    for ref in node.document.references_to(node):
        bond = ref.source
        if not isinstance(bond, Bond):
            continue
        if ref.property_id == Bond.begin.property_id and bond.begin_attach == 1:
            bond.begin_attach = None
        if ref.property_id == Bond.end.property_id and bond.end_attach == 1:
            bond.end_attach = None


def _glyphs(ctx: Projection, bond: Bond) -> None:
    left, right = ctx.logical.get(bond.begin), ctx.logical.get(bond.end)
    if not isinstance(left, Atom) or not isinstance(right, Atom):
        return
    # Only ordinary two-glyph element labels have a derived second attachment.
    # Authored multi-atom abbreviations and special attachment indices are retained.
    if _pair(left) and bond.begin_attach in (None, 1):
        if bond.begin_attach != (index := attachment(ctx, left, right)):
            bond.begin_attach = index
    if _pair(right) and bond.end_attach in (None, 1):
        if bond.end_attach != (index := attachment(ctx, right, left)):
            bond.end_attach = index


def _place_connections(ctx: Projection, additions: tuple[Space, ...]) -> None:
    """Project forward links only after both endpoints are available."""
    for item in additions:
        if not isinstance(item, Surface):
            continue
        wrapper: Group | None = None
        for edge in item.bonds:
            if edge in ctx.objects:
                continue
            owner = item.storage_of(edge)
            host = (
                ctx.native(owner, Fragment) if isinstance(owner, Molecule) else ctx.container(owner)
            )
            if isinstance(host, Page):
                # Pages can expose legacy links on import. In new drawings
                # a set of page-local links is stored in a neutral group.
                if wrapper is None:
                    wrapper = host.groups.create()
                host = wrapper
            link = ctx.bind(edge, host.bonds.create(**connection_values(ctx, edge, item)))
            ctx.track(link.begin, link.end)


def _crossings(ctx: Projection, graph: Network, dirty: set[Bond]) -> None:
    """Resolve all affected pairs before publishing any ordered row."""
    changes = tuple(
        crossing_updates(
            graph,
            dirty,
            authored=partial(crossing_directions, ctx),
            peers=partial(crossing_peers, ctx),
        )
    )
    for native, targets in changes:
        native.crossing_bonds = ordered_crossings(targets, crossing_slots(ctx, native))


def reconnect(
    ctx: Projection,
    pending: Mapping[Space, Delta],
    additions: tuple[Space, ...],
    projected: set[Bond],
) -> None:
    if additions:
        _place_connections(ctx, additions)
        apply_references(ctx, tuple(item for item in additions if isinstance(item, Molecule)))
        for item in additions:
            if isinstance(item, LogicalPage):
                restore_contacts(ctx, item)
    affected: dict[Network, set[Bond]] = {}
    for fragment, nodes in ctx.moved.items():
        graph = ctx.doc.__cdxml_drawing__(fragment).page(fragment).graph
        if graph.coincident.intersection(nodes):
            raise ValueError("a bond needs non-coincident endpoints")
        affected.setdefault(graph, set()).update(
            bond for node in nodes for bond in graph.incident_segments(node)
        )
    # A rigid motion preserves internal distances. Only edges crossing a moved
    # boundary need checking, without traversing all members of that frame.
    for item, delta in pending.items():
        if delta.displacement is None or not isinstance(page := item.sheet, Surface):
            continue
        for edge in page.boundary_bonds(item):
            link = ctx.native(edge, Bond)
            graph = ctx.doc.__cdxml_drawing__(link).page(link).graph
            if link.begin in graph.coincident or link.end in graph.coincident:
                raise ValueError("a bond needs non-coincident endpoints")
            if graph.has_segment(link):
                affected.setdefault(graph, set()).add(link)
    for graph, dirty in affected.items():
        if dirty:
            _crossings(ctx, graph, dirty)
            for node in {end for link in dirty for end in (link.begin, link.end)}:
                refresh_prefix(ctx, node)
            for link in dirty - projected:
                _glyphs(ctx, link)
    ctx.moved.clear()
