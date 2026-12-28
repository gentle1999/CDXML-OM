"""Stereochemical properties and stable, nonprinting ligand-order annotations."""

from __future__ import annotations

from collections.abc import Iterator

from cdxml_om._generated.enums import NodeGeometry, NodeType
from cdxml_om._generated.models import Bond, Node

from ...chemistry import AtomSpec, BondKind, TetrahedralWinding
from ...coordination import CoordinationView, is_coordination_metal
from ...cumulene import terminals
from ...stereochemistry import AxialWinding, StereoCenter, StereoClass
from ...structure import Atom, Molecule
from ...structure import Bond as Connection
from ..context import Projection
from ..roles import Hint, has_hint, hint
from .values import explicit

_SHAPES = {
    StereoClass.SQUARE_PLANAR: NodeGeometry.SQUARE_PLANAR,
    StereoClass.TRIGONAL_BIPYRAMIDAL: NodeGeometry.TRIGONAL_BIPYRAMIDAL,
    StereoClass.OCTAHEDRAL: NodeGeometry.OCTAHEDRAL,
}


def shape(spec: AtomSpec) -> NodeGeometry | None:
    if spec.winding:
        return NodeGeometry.TETRAHEDRAL
    if spec.stereo_center and spec.shape is None:
        if spec.stereo_center.geometry is StereoClass.ALLENE and spec.stereo_center.permutation:
            return NodeGeometry.TETRAHEDRAL
        return _SHAPES.get(spec.stereo_center.geometry)
    return spec.shape


def read_center(node: Node) -> StereoCenter | None:
    if value := hint(node, Hint.STEREO_CENTER):
        try:
            name, permutation, degree = value.split()
            return StereoCenter(StereoClass(name), int(permutation), int(degree))
        except ValueError:
            pass
    return None


def projections(node: Node) -> tuple[StereoClass, ...]:
    """Limit inverse projection to unmarked elemental metal centres."""
    z = explicit(node, Node.element)
    if z is None or not is_coordination_metal(z):
        return ()
    if (
        node.node_type not in (NodeType.UNSPECIFIED, NodeType.ELEMENT)
        or node.is_explicit(Node.as_value)
        or node.is_explicit(Node.enhanced_stereo_type)
        or has_hint(node, Hint.STEREO_CENTER)
    ):
        return ()
    geometry = explicit(node, Node.node_geometry)
    if geometry is NodeGeometry.TETRAHEDRAL:
        # ChemDraw can add a local four-place row to a partially occupied
        # TB/OH drawing. Never treat that row as a non-tetrahedral permutation.
        order = explicit(node, Node.bond_ordering)
        if not order or len(order) != 4 or len(set(order)) != 4:
            return ()
        if any(edge is not None and node not in (edge.begin, edge.end) for edge in order):
            return ()
        return (StereoClass.TRIGONAL_BIPYRAMIDAL, StereoClass.OCTAHEDRAL)
    if geometry is None or geometry is NodeGeometry.UNKNOWN:
        return tuple(_SHAPES)
    return tuple(kind for kind, native in _SHAPES.items() if native is geometry)


def read_axis(bond: Bond) -> AxialWinding | None:
    if value := hint(bond, Hint.ATROPISOMER):
        try:
            return AxialWinding(value)
        except ValueError:
            pass
    return None


def read_order(bond: Bond) -> int | None:
    value = hint(bond, Hint.STEREO_ORDER)
    if value and len(value) <= 10 and value.isascii() and value.isdecimal() and int(value):
        return int(value)
    return None


def _tetrahedral_order(ctx: Projection, atom: Atom) -> list[Bond | None]:
    """ChemDraw orders four ligands clockwise, using a null slot for an implicit one."""
    order: list[Bond | None] = [ctx.native(b, Bond) for b in atom.molecule.incident(atom)]
    if len(order) == 3:
        order.append(None)
    if len(order) != 4:
        raise ValueError("a tetrahedral centre requires three or four incident bonds")
    return order


def _allene_order(ctx: Projection, atom: Atom) -> tuple[Bond | None, ...]:
    """ChemDraw uses terminal bonds, not the two bonds on the central carbon."""

    def contacts(vertex: Atom) -> Iterator[tuple[Connection, Atom, object]]:
        for edge in vertex.molecule.incident(vertex):
            yield edge, edge.end if edge.start is vertex else edge.start, edge.order

    (_, left), (_, right) = terminals(atom, contacts)
    return (
        ctx.native(left[0], Bond),
        ctx.native(left[1], Bond) if len(left) == 2 else None,
        ctx.native(right[0], Bond) if len(right) == 2 else None,
        ctx.native(right[-1], Bond),
    )


def recover_depth_frame(atom: Atom) -> None:
    """Scale the depths of an all-dative projection around its metal."""
    edges = atom.molecule.incident(atom)
    if not edges or not all(b.order is BondKind.DATIVE and b.end is atom for b in edges):
        return
    view = CoordinationView.from_atom(atom, spatial_frame=True)
    if not view or not view.has_spatial_frame():
        return
    # A bridging donor cannot have an independent depth origin at each metal.
    if any(
        b is not edge and b.order is BondKind.DATIVE and b.start is edge.start
        for edge in edges
        for b in atom.molecule.incident(edge.start)
    ):
        return
    origin = atom.spec.spatial.depth_cm if atom.spec and atom.spec.spatial else 0.0
    for edge in edges:
        ligand = edge.start
        if ligand.spec and ligand.spec.spatial:
            ligand.__cdxml_restore_depth_origin__(origin)


def recover_center(ctx: Projection, atom: Atom) -> None:
    """Read native tetrahedral and allene winding after resolving bond references."""
    if not atom.spec or atom.spec.shape is not NodeGeometry.TETRAHEDRAL or atom.spec.stereo_center:
        return
    if (view := CoordinationView.from_atom(atom)) and view.has_projected_depths():
        return
    order = ctx.native(atom, Node).bond_ordering
    if not order or len(order) != 4:
        return
    incident = atom.molecule.incident(atom)
    if len(incident) in (3, 4):
        local = _tetrahedral_order(ctx, atom)
        # An atropisomer can also have a four-entry ordering, but its
        # references include the opposite end of the restricted axis.
        if set(order) == set(local):
            indices = tuple(local.index(edge) for edge in order)
            atom.__cdxml_restore_center__(TetrahedralWinding.CLOCKWISE.reordered(indices))
        return
    if len(incident) != 2 or any(edge.order != 2 for edge in incident):
        return
    try:
        natural = _allene_order(ctx, atom)
    except ValueError:
        return
    left, right = natural[:2], natural[2:]
    # Interchanging both ends is an even permutation. Flipping only one
    # pair reverses the sense. Two null H slots must stay on their own ends.
    for permutation in (2, 1):
        if order in (
            left + right,
            right + left,
            left[::-1] + right[::-1],
            right[::-1] + left[::-1],
        ):
            atom.__cdxml_restore_center__(StereoCenter(StereoClass.ALLENE, permutation, 2))
            return
        right = right[::-1]


def write_stereo(ctx: Projection, item: Molecule) -> None:
    """Wait for live bond handles before projecting stereochemistry.

    ChemDraw drops non-tetrahedral Geometry/BondOrdering on resave. A four-entry
    BondOrdering can also make RDKit read a square plane as a tetrahedron. Keep
    the source permutation and local ranks separate from native object IDs.
    """
    for atom in item.atoms:
        # The relation model owns imported four-entry BondOrdering rows.
        # ChemDraw can also add one to an incomplete TB/OH centre. Preserve
        # the native row independently of the full coordination permutation.
        native_order = atom.spec is not None and atom.spec.shape is NodeGeometry.TETRAHEDRAL
        if atom.spec and atom.spec.winding and not native_order:
            local = _tetrahedral_order(ctx, atom)
            if atom.spec.winding is TetrahedralWinding.COUNTERCLOCKWISE:
                local[-2], local[-1] = local[-1], local[-2]
            ctx.native(atom, Node).bond_ordering = tuple(local)
        # An inferred centre must stay a function of its drawing, including
        # across a rebuild. Only write back explicitly supplied configurations.
        if atom.spec and (center := atom.spec.stereo_center):
            node = ctx.native(atom, Node)
            if center.geometry is StereoClass.ALLENE and center.permutation:
                if native_order:
                    continue
                order = _allene_order(ctx, atom)
                node.bond_ordering = (
                    order if center.permutation == 2 else (*order[:2], *order[2:][::-1])
                )
            elif not has_hint(node, Hint.STEREO_CENTER):
                value = f"{center.geometry} {center.permutation} {center.degree}"
                ctx.relations.remember(node, Hint.STEREO_CENTER, value)
    for edge in item.bonds:
        if not edge.spec or not (edge.spec.stereo_order or edge.atropisomer):
            continue
        bond = ctx.native(edge, Bond)
        if edge.spec.stereo_order and not has_hint(bond, Hint.STEREO_ORDER):
            ctx.relations.remember(bond, Hint.STEREO_ORDER, str(edge.spec.stereo_order))
        if edge.atropisomer and not has_hint(bond, Hint.ATROPISOMER):
            ctx.relations.remember(bond, Hint.ATROPISOMER, edge.atropisomer)
