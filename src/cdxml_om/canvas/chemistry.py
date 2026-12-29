"""Molecular controls beyond an element name and a simple bond.

All references are logical identities. Dimensions and offsets are local centimetres.
Enumerated chemistry values are shared immutable values, independent of any document.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, StrEnum, auto
from typing import TYPE_CHECKING

from cdxml_om.core.elements import HYDROGEN_ISOTOPES, element_symbol

from .coordinates import Point
from .stereochemistry import AxialWinding, StereoCenter, StereoClass
from .style import RGB

# RDKit's map number is a signed int. Zero denotes an unmapped atom.
MAX_ATOM_MAP = (1 << 31) - 1

if TYPE_CHECKING:
    from cdxml_om._generated.enums import (
        BondDisplay,
        BondOrder,
        CaptionJustification,
        Connectivity,
        DoublePosition,
        ExternalConnectionType,
        IsotopicAbundance,
        Justification,
        LabelJustification,
        NodeGeometry,
        NodeType,
        RingBondCount,
        RxnParticipation,
        RxnStereo,
        SequenceType,
        Topology,
        Translation,
        UnsaturatedBonds,
    )
    from cdxml_om.core.values import (
        CaptionLineHeight,
        ElementList,
        EnhancedStereoType,
        GenericList,
        LineHeight,
    )

    from .drawing import Surface
    from .parts import Angle
    from .pens import BondPen
    from .structure import Atom, Molecule


class BondKind(StrEnum):
    """Non-numeric bond orders. A dative bond points from donor to acceptor."""

    DATIVE = "dative"


class BondStyle(StrEnum):
    SOLID = "solid"
    BOLD = "bold"
    DASHED = "dashed"
    WEDGE = "wedge"
    HASHED_WEDGE = "hashed-wedge"
    HOLLOW_WEDGE = "hollow-wedge"
    WAVY_WEDGE = "wavy-wedge"
    WAVY = "wavy"
    HASH = "hash"
    DOT = "dot"
    DASH_DOT = "dash-dot"
    DOTTED_HYDROGEN = "dotted-hydrogen"


class RadicalState(StrEnum):
    NONE = "None"
    SINGLET = "Singlet"
    DOUBLET = "Doublet"
    TRIPLET = "Triplet"


class TetrahedralWinding(Enum):
    """Local handedness in incident-bond order, with any implicit ligand last."""

    CLOCKWISE = auto()
    COUNTERCLOCKWISE = auto()

    def reordered(self, indices: tuple[int, ...]) -> TetrahedralWinding:
        """An odd ligand permutation inverts the local winding, including a lone pair."""
        inversions = sum(a > b for i, a in enumerate(indices) for b in indices[i + 1 :])
        if inversions % 2:
            return self.COUNTERCLOCKWISE if self is self.CLOCKWISE else self.CLOCKWISE
        return self


class AtomConfiguration(StrEnum):
    UNKNOWN = "U"
    NONE = "N"
    R = "R"
    S = "S"
    PSEUDO_R = "r"
    PSEUDO_S = "s"
    PSEUDO_UNKNOWN = "u"
    M = "M"
    P = "P"
    A = "a"
    PLUS = "+"
    MINUS = "-"
    UNSPECIFIED = "?"


class BondConfiguration(StrEnum):
    UNKNOWN = "U"
    NONE = "N"
    E = "E"
    Z = "Z"


@dataclass(frozen=True, slots=True)
class Spatial:
    """Spatial and planar drawing points may deliberately have different origins."""

    offset_cm: Point
    depth_cm: float
    planar: bool
    # An ordinary native Z is absolute. In a projected coordination sphere
    # a donor's depth instead scales about the metal with the whole molecule.
    depth_origin_cm: float | None = None

    def depth_at(self, zoom: float) -> float:
        if self.depth_origin_cm is None or zoom == 1:
            return self.depth_cm
        return self.depth_origin_cm + (self.depth_cm - self.depth_origin_cm) * zoom


@dataclass(frozen=True, slots=True)
class TypeStyle:
    font: str | None = None
    size_cm: float | None = None
    face: int | None = None
    color: RGB | None = None


@dataclass(frozen=True, slots=True)
class Glyph:
    text: str
    style: TypeStyle
    alpha: float | None = None
    inherited_size: bool = False
    atom_color: bool = False


class DefinitionSource(Enum):
    """An abbreviation may require a private graph independent of its displayed name."""

    TEMPLATE = auto()
    CUSTOM = auto()
    REFERENCED = auto()


class LabelSource(Enum):
    """Which parts of a molecular label can be regenerated from its symbol."""

    EXPLICIT = auto()
    # Explicit cleanup has already resolved the formula against its bonds.
    POSITIONED = auto()
    AUTOMATIC = auto()
    OVERRIDE = auto()


@dataclass(frozen=True, slots=True, kw_only=True)
class AtomText:
    """Explicit, upright text. The measured frame is relative to the baseline."""

    glyphs: tuple[Glyph, ...]
    manual: bool = False
    layer: int | None = None
    atom_color: bool = False
    offset_cm: Point | None = None
    frame_cm: tuple[Point, Point] | None = None
    color: RGB | None = None
    alpha: float | None = None
    visible: bool | None = None
    rotation: Angle | None = None
    line_height: LineHeight | None = None
    line_starts: tuple[int, ...] | None = None
    wrap_cm: float | None = None
    alignment: LabelJustification | None = None
    justification: Justification | None = None
    label: TypeStyle = TypeStyle()
    label_justification: LabelJustification | None = None
    label_line_height: LineHeight | None = None
    caption: TypeStyle = TypeStyle()
    caption_justification: CaptionJustification | None = None
    caption_line_height: CaptionLineHeight | None = None
    interpret_chemically: bool | None = None
    ignore_warnings: bool | None = None
    warning: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AtomSpec:
    """The chemistry, visibility and lettering of a molecular vertex."""

    kind: NodeType | None = None
    element: int | None = None
    hydrogens: int | None = None
    isotope: int | None = None
    charge: int | None = None
    radical: RadicalState | None = None
    nickname: str | None = None
    elements: ElementList | None = None
    alternatives: GenericList | None = None
    atom_id: int | None = None
    residue_id: int | None = None
    show_residue_id: bool | None = None
    show_termini: bool | None = None
    length_cm: float | None = None
    bold_cm: float | None = None
    atom_map: int | None = None
    number: str | None = None
    formula: str | None = None
    shape: NodeGeometry | None = None
    stereochemistry: AtomConfiguration | None = None
    winding: TetrahedralWinding | None = None
    stereo_center: StereoCenter | None = None
    # Shapes an unmarked drawing permits. Their orientations depend on the live bonds.
    coordination_projections: tuple[StereoClass, ...] = ()
    enhanced_stereo_type: EnhancedStereoType | None = None
    stereo_group: int | None = None
    external_connection: int | None = None
    connection_type: ExternalConnectionType | None = None
    free_sites: int | None = None
    abnormal_valence: bool | None = None
    rxn_change: bool | None = None
    rxn_stereo: RxnStereo | None = None
    isotopic_abundance: IsotopicAbundance | None = None
    unsaturated_bonds: UnsaturatedBonds | None = None
    ring_bond_count: RingBondCount | None = None
    substituents_exactly: int | None = None
    substituents_up_to: int | None = None
    link_count_low: int | None = None
    link_count_high: int | None = None
    implicit_hydrogens: bool | None = None
    hide_implicit_hydrogens: bool | None = None
    h_dot: bool | None = None
    h_dash: bool | None = None
    translation: Translation | None = None
    needs_clean: bool | None = None
    show_query: bool | None = None
    show_number: bool | None = None
    show_id: bool | None = None
    show_stereo: bool | None = None
    show_enhanced_stereo: bool | None = None
    show_terminal: bool | None = None
    show_non_terminal: bool | None = None
    letters: tuple[AtomText, ...] = ()
    label: TypeStyle = TypeStyle()
    display: LabelJustification | None = None
    spatial: Spatial | None = None
    line_cm: float | None = None
    margin_cm: float | None = None
    background: RGB | None = None
    highlight: RGB | None = None
    perspective: bool | None = None
    alpha: float | None = None
    visible: bool | None = None
    ignore_warnings: bool | None = None
    warning: str | None = None
    inherited_color: RGB | None = None
    inherited_zoom: float = 1
    label_source: LabelSource = LabelSource.EXPLICIT
    definition: DefinitionSource | None = None

    @property
    def symbol(self) -> str:
        """A drawing symbol for an elemental vertex, including D and T."""
        return element_symbol(self.element if self.element is not None else 6, self.isotope)

    @staticmethod
    def hydrogen_mass(symbol: str) -> int | None:
        return HYDROGEN_ISOTOPES.get(symbol)

    @property
    def explicit_definition(self) -> bool:
        return self.definition in (DefinitionSource.CUSTOM, DefinitionSource.REFERENCED)

    @property
    def automatic(self) -> bool:
        return self.label_source is LabelSource.AUTOMATIC


@dataclass(frozen=True, slots=True, kw_only=True)
class BondSpec:
    """Additional choices for a directional, compound or non-integral bond."""

    inherited_color: RGB | None = None
    order: BondOrder | float | None = None
    display: BondDisplay | int | None = None
    secondary: BondDisplay | int | None = None
    reversed: bool = False
    begin_attach: int | None = None
    end_attach: int | None = None
    begin_number: str | None = None
    end_number: str | None = None
    side: DoublePosition | None = None
    stereochemistry: BondConfiguration | None = None
    atropisomer: AxialWinding | None = None
    stereo_order: int | None = None
    topology: Topology | None = None
    connectivity: Connectivity | None = None
    participation: RxnParticipation | None = None
    show_query: bool | None = None
    show_reaction: bool | None = None
    show_stereo: bool | None = None
    spacing: float | None = None
    spacing_cm: float | None = None
    length_cm: float | None = None
    label: TypeStyle = TypeStyle()
    background: RGB | None = None
    highlight: RGB | None = None
    perspective: bool | None = None
    alpha: float | None = None
    visible: bool | None = None
    replaced: bool = False
    ignore_warnings: bool | None = None
    warning: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class MoleculeSpec:
    absolute: bool | None = None
    relative: bool | None = None
    racemic: bool | None = None
    sequence: SequenceType | None = None
    formula: str | None = None
    weight: float | None = None
    sequence_inferred: bool = False
    reverse_sequence_nodes: bool = False
    number_blocks: bool | None = None


@dataclass(frozen=True, slots=True)
class SequenceDrawing:
    """A contracted chain. Each vertex is one displayed residue label."""

    fragment: MoleculeSpec
    residues: tuple[AtomSpec, ...]
    link: BondSpec


@dataclass(frozen=True, slots=True, eq=False)
class ChemicalSite:
    """An unplaced query site has chemistry but no independently movable point."""

    spec: AtomSpec
    color: RGB | None


@dataclass(frozen=True, slots=True, eq=False)
class SiteBond:
    """A chemical connection without two independently drawn endpoints."""

    owner: Surface | Molecule
    start: Atom | ChemicalSite
    end: Atom | ChemicalSite
    spec: BondSpec
    pen: BondPen
    color: RGB | None


@dataclass(frozen=True, slots=True)
class MolecularRelations:
    """Unplaced members and reaction links independent of the ordered drawing rows."""

    sites: tuple[ChemicalSite, ...] = ()
    edges: tuple[SiteBond, ...] = ()
    cleanup: tuple[Atom, ...] = ()


@dataclass(frozen=True, slots=True)
class RailPoint:
    """A level control's order and chemistry apart from its solved point."""

    rank: int
    z: int | None
    spec: AtomSpec


@dataclass(frozen=True, slots=True)
class ProfileStroke:
    """The order and direction of a level arm or a connection between levels."""

    rank: int
    z: int | None
    spec: BondSpec


@dataclass(frozen=True, slots=True)
class RailSpec:
    points: tuple[RailPoint, RailPoint, RailPoint]
    arms: tuple[ProfileStroke, ProfileStroke]


@dataclass(frozen=True, slots=True)
class DividerSpec:
    fragment: MoleculeSpec
    points: tuple[RailPoint, RailPoint]
    colors: tuple[RGB | None, RGB | None]
    stroke: ProfileStroke
