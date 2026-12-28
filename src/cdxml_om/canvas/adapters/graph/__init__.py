"""Both directions and input rules for the two native-fragment representations."""

from itertools import pairwise

from cdxml_om._generated.models import Bond as NativeBond
from cdxml_om._generated.models import Fragment, Node, Text, TextRun
from cdxml_om.geometry.coordinates.bindings import BOX, POSITION, RUN_SIZE
from cdxml_om.geometry.effects import Effect

from ...changes import Control
from ...drawing import EnergyProfile, Level, Route, Surface
from ...structure import Atom, Bond, Condensed, Molecule
from .. import frames
from ..context import Projection
from ..dependencies import AXES, FONT_LOOKUP, MARKERS, SELF, Dependencies, Relation, ports
from ..inputs import ABBREVIATION, CARBON_DISPLAY, LABEL_METRICS, PEN_DEFAULTS
from ..program import Owned, derive, distribute
from ..protocol import Anchor, Motion, Priority, define, on, reads
from ..readers.molecules import read_molecule
from ..readers.profiles import read_profile
from . import captions, molecule, profile
from .links import CONTACTS, ENDPOINTS, project_contacts, reconnect
from .profile import stage_divider
from .specifications import scale_depth

__all__ = ["molecule", "profile", "project_contacts", "reconnect", "stage_divider"]


def read_energy(graph: Fragment, ctx: Projection, parent: Surface) -> EnergyProfile | None:
    return read_profile(ctx, parent, graph)


def verify_bonds(item: Molecule, ctx: Projection, start: int) -> None:
    for bond in item.added_bonds(start):
        edge = ctx.native(bond, NativeBond)
        if {edge.begin, edge.end} != {ctx.objects[bond.start], ctx.objects[bond.end]}:
            raise ValueError("a molecular bond needs both bound endpoints")


def verify_paths(item: EnergyProfile, ctx: Projection, start: int) -> None:
    for route in item.added_paths(start):
        for edge, (a, b) in zip(ctx.read_route(route), pairwise(route.levels), strict=True):
            if ctx.logical.get(edge) is not item or {edge.begin, edge.end} != {
                ctx.read_rail(a).end,
                ctx.read_rail(b).start,
            }:
                raise ValueError("a path must connect the bound ends of its adjacent levels")


_OWNED_BONDS = ENDPOINTS | ports(Relation.MEMBERS)
_STRUCTURAL = frozenset((Control.CHILDREN, Control.LINKS))
_BOND_PEN = ports(Relation.PEN) | PEN_DEFAULTS
_ATOM_INPUTS = LABEL_METRICS | CARBON_DISPLAY | ports(Node.color, members=(Text,))
_CHEMISTRY = ports(Node.node_type, Node.element, Node.isotope, Node.num_hydrogens)
_GLYPHS = ports(Relation.LABELS, Text.color, TextRun.content, POSITION, BOX, RUN_SIZE)
_ALIGNMENT = ports(
    Text.justification, Text.label_alignment, Text.label_justification, Text.line_starts
)
_SAVED_CAPTION = _ALIGNMENT | ports(Relation.LABELS, members=(Text,))
_FORMULA = Dependencies(_SAVED_CAPTION, _ALIGNMENT, Effect.ATOM_LABEL, prior=_SAVED_CAPTION)
_ADD_ATOMS = Dependencies(
    SELF
    | MARKERS
    | _ATOM_INPUTS
    | CONTACTS
    | _BOND_PEN
    | ports(Relation.MEMBERS, members=(Node, NativeBond)),
    MARKERS
    | _GLYPHS
    | ports(
        Relation.MEMBERS,
        Relation.LINKS,
        Relation.RESOURCES,
        Node.label_size,
        Node.z,
        members=(Node, NativeBond, Text, TextRun, Fragment),
    ),
    Effect.FRAME | Effect.TOPOLOGY,
    prior=MARKERS,
)
_SUBSTITUTE = Dependencies(
    _CHEMISTRY
    | MARKERS
    | _ATOM_INPUTS
    | CONTACTS
    | _GLYPHS
    | ABBREVIATION
    | ports(
        Node.charge,
        Node.generic_nickname,
        Node.element_list,
        Relation.PARENT,
        Relation.STRUCTURE,
    ),
    _CHEMISTRY
    | MARKERS
    | _GLYPHS
    | ports(
        Node.label_size,
        NativeBond.begin_attach,
        NativeBond.end_attach,
        Relation.PARENT,
        Relation.LINKS,
        Relation.RESOURCES,
        members=(Node, NativeBond, Text, TextRun, Fragment),
    ),
    Effect.FRAME | Effect.ENDPOINTS | Effect.ATOM_LABEL,
    prior=MARKERS | FONT_LOOKUP | CONTACTS | ports(Node.color, Text.color, Relation.PARENT),
)
_CONTACTS = Dependencies(
    MARKERS | CONTACTS | ports(Relation.PARENT, Relation.STRUCTURE),
    MARKERS
    | ports(Relation.LINKS, Relation.PARENT, NativeBond.begin_attach, NativeBond.end_attach),
    Effect.ENDPOINTS | Effect.ATOM_LABEL,
    prior=MARKERS,
)
_ATOM_INK = Dependencies(
    MARKERS
    | ports(
        Relation.LABELS,
        Relation.RESOURCES,
        Node.color,
        TextRun.content,
        RUN_SIZE,
        members=(Text, TextRun),
    ),
    MARKERS | ports(Node.color, Relation.RESOURCES),
    Effect.PAINT | Effect.GLYPH_COLOR,
    prior=MARKERS,
)
_ADD_LEVELS = Dependencies(
    SELF
    | MARKERS
    | CONTACTS
    | _BOND_PEN
    | FONT_LOOKUP
    | ports(
        Relation.MEMBERS,
        Relation.RAILS,
        Relation.PARENT,
        members=(Node, NativeBond),
    ),
    MARKERS
    | ports(
        Relation.MEMBERS,
        Relation.LINKS,
        Relation.RESOURCES,
        Node.z,
        members=(Node, NativeBond),
    ),
    Effect.FRAME | Effect.TOPOLOGY,
    prior=MARKERS,
)
_LEVEL_INK = Dependencies(
    ports(Relation.RAILS, Relation.RESOURCES),
    ports(Node.color, Relation.RESOURCES),
    Effect.PAINT,
)
_RAIL = Dependencies(
    MARKERS | ports(Relation.RAILS, Relation.PARENT),
    MARKERS | ports(Relation.LINKS),
    Effect.FRAME | Effect.ENDPOINTS,
    prior=MARKERS,
)
_RAIL_MEMBERS = Dependencies(
    MARKERS | CONTACTS | ports(Relation.RAILS, Relation.PARENT, Relation.MEMBERS, POSITION),
    MARKERS | ports(Relation.LINKS, Relation.MEMBERS),
    Effect.FRAME | Effect.ENDPOINTS,
    prior=MARKERS,
)

define(
    Molecule,
    on(
        molecule.update_molecule,
        Control.CHILDREN,
        Control.LINKS,
        motion=Motion.BOTH,
        depends=_ADD_ATOMS,
        barrier_inputs=_STRUCTURAL,
    ),
    frame=frames.axes,
    create=molecule.molecule,
    create_reads=_ADD_ATOMS.reads | ABBREVIATION,
    follows=lambda item: item.followers,
    pens=molecule.molecule_pens,
    pen_reads=PEN_DEFAULTS | ports(Relation.MEMBERS),
    sources=(reads(Fragment, read_molecule),),
    values=(Owned(Bond, Control.LINKS, verify_bonds, _OWNED_BONDS),),
)
define(
    Atom,
    derive(scale_depth, Control.DEPTH, writes=(Node.xyz,), motion=Motion.SCALE),
    on(molecule.update_atom, Control.ELEMENT, depends=_SUBSTITUTE, follow=molecule.follow_atom),
    on(captions.align_formula, Control.LABEL_LAYOUT, depends=_FORMULA),
    # Attachment cleanup inspects the accepted label and both final endpoints.
    # A structural substitution above still closes the preceding batch.
    on(
        molecule.track_atom,
        Control.POSE,
        Control.ELEMENT,
        Control.LABEL_LAYOUT,
        depends=_CONTACTS,
        barrier_inputs=frozenset(),
    ),
    on(molecule.paint_atom, Control.COLOR, depends=_ATOM_INK),
    frame=frames.pose,
    follows=lambda item: item.markers,
    owner=Molecule,
    primary=(Node,),
)
define(
    Condensed,
    on(molecule.track_atom, Control.POSE, depends=_CONTACTS, barrier_inputs=frozenset()),
    on(molecule.paint_atom, Control.COLOR, depends=_ATOM_INK),
    frame=frames.pose,
    follows=lambda item: item.markers,
    owner=Molecule,
    primary=(Node,),
)
define(
    EnergyProfile,
    on(
        profile.update_profile,
        Control.CHILDREN,
        Control.LINKS,
        motion=Motion.BOTH,
        depends=_ADD_LEVELS,
        barrier_inputs=_STRUCTURAL,
    ),
    frame=frames.axes,
    anchor=Anchor(
        profile.preserve_profile,
        AXES.reads | ports(Relation.MEMBERS, Relation.RAILS, members=(Node,)),
    ),
    create=profile.energy,
    create_reads=_ADD_LEVELS.reads,
    sources=(reads(Fragment, read_energy, priority=Priority.COMPOSITE),),
    moves=profile.profile,
    driver_reads=ports(Relation.MEMBERS),
    pens=profile.route_pens,
    pen_reads=PEN_DEFAULTS | ports(Relation.LINKS),
    follows=lambda item: item.levels,
    values=(Owned(Route, Control.LINKS, verify_paths, _OWNED_BONDS | ports(Relation.RAILS)),),
)
define(
    Level,
    distribute(
        profile.endpoints,
        Control.LENGTH,
        writes=POSITION,
        reads=ports(Relation.RAILS),
        effects=Effect.FRAME | Effect.ENDPOINTS,
        in_motion=lambda item, delta: (
            item.spec is None or all(vertex.spec.spatial is None for vertex in item.spec.points)
        ),
    ),
    on(profile.update_level, Control.POSE, Control.LENGTH, depends=_RAIL),
    on(profile.extend_level, Control.CHILDREN, depends=_RAIL_MEMBERS),
    on(profile.paint_level, Control.COLOR, depends=_LEVEL_INK),
    moves=profile.rails,
    driver_reads=ports(Relation.RAILS, Relation.MEMBERS),
    pens=profile.level_pens,
    pen_reads=PEN_DEFAULTS | ports(Relation.RAILS),
    frame=frames.scale,
    owner=EnergyProfile,
    primary=(Node,),
)
