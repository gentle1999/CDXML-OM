"""A molecule is a graph of local atom positions. Edges refer to live atoms."""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import isclose
from typing import TYPE_CHECKING

from .changes import Control, LinkedHandle, edit
from .chemistry import (
    AtomSpec,
    AtomText,
    BondKind,
    BondSpec,
    BondStyle,
    LabelSource,
    MolecularRelations,
    MoleculeSpec,
    TetrahedralWinding,
)
from .coordinates import ORIGIN, Placed, Point, Space, Unit, number, positive
from .coordination import CoordinationView
from .pens import BondPen
from .stereochemistry import AxialWinding, StereoCenter, StereoClass
from .style import RGB, Align, Colored, Content, Span, rgb, runs, sup

if TYPE_CHECKING:
    from .drawing import Item
    from .importers._rdkit import Molecule as RDKitMolecule

PREFIXED = ("iPr", "tBu")
ABBREVIATIONS = ("Ph", *PREFIXED)


def symbol_spans(symbol: str) -> tuple[Span, ...]:
    if symbol in PREFIXED:
        return sup(symbol[0], italic=True), Span(symbol[1:])
    return (Span(symbol),)


@dataclass(frozen=True, slots=True)
class AtomLabel:
    """Authored baselines stay upright when the molecule turns."""

    offset_cm: Point | None
    sizes_cm: tuple[float, ...]

    def __post_init__(self) -> None:
        if self.offset_cm is not None:
            object.__setattr__(self, "offset_cm", tuple(self.offset_cm))
        object.__setattr__(self, "sizes_cm", tuple(self.sizes_cm))


class Atom(Colored):
    def __init__(
        self,
        parent: Molecule,
        at: Point,
        symbol: str,
        color: str | RGB | None,
        align: str,
        *,
        label: AtomLabel | None = None,
        spec: AtomSpec | None = None,
    ) -> None:
        super().__init__(parent, at)
        self._symbol = symbol
        self._label_symbol = symbol
        self.color = self.units.stylesheet.atom_ink if color is None else color
        self._align = Align(align)
        self._label = label
        self._spec = spec
        self._markers: list[Item] = []
        self._cleanup_sources: tuple[Molecule, ...] = ()

    @property
    def markers(self) -> tuple[Item, ...]:
        """Annotations whose logical origin follows this atom."""
        return tuple(self._markers)

    @property
    def cleanup_sources(self) -> tuple[Molecule, ...]:
        """Owners, including other reaction participants, that can realign this label."""
        return self._cleanup_sources

    def follow_cleanup(self, source: Molecule) -> None:
        self.units.__cdxml_require_import__()
        self._cleanup_sources += (source,)

    def retain_marker(self, marker: Item) -> None:
        self.units.__cdxml_require_import__()
        if marker.parent is not self:
            raise ValueError("a marker must belong to this atom")
        self.units.__cdxml_changes__.append(self._markers, marker)

    @property
    def spec(self) -> AtomSpec | None:
        """Optional extended chemistry, including query and stereo constraints."""
        return self._spec

    @property
    def isotope(self) -> int | None:
        """Absolute mass number of the current element. None means natural abundance."""
        if self._spec is not None and not self.substituted:
            return self._spec.isotope or None
        return AtomSpec.hydrogen_mass(self._symbol)

    @property
    def atom_map(self) -> int | None:
        """Original input map number, independent of native atom and document IDs."""
        return self._spec.atom_map if self._spec is not None else None

    @property
    def stereo_center(self) -> StereoCenter | None:
        """An explicit configuration or the only one consistent with the drawing."""
        if self._spec and self._spec.stereo_center:
            return self._spec.stereo_center
        matches = self.coordination_candidates
        return matches[0] if len(matches) == 1 else None

    @property
    def coordination_candidates(self) -> tuple[StereoCenter, ...]:
        """Possible SP/TB/OH centres, in local bond order for an unmarked drawing."""
        if not self._spec:
            return ()
        if center := self._spec.stereo_center:
            return () if center.geometry is StereoClass.ALLENE else (center,)
        if not self._spec.coordination_projections:
            return ()
        with self.units.__cdxml_changes__.reading():
            view = CoordinationView.from_atom(self)
            return view.candidates() if view else ()

    @property
    def coordination_sites(self) -> tuple[Atom | None, ...]:
        """Ligands in geometrical site order. Empty slots and bracket H have no atom handle."""
        center = self.stereo_center
        if not center or not center.ligand_order:
            return ()
        edges = self.molecule.incident(self)
        if len(edges) != center.degree:
            raise ValueError(f"changed or incomplete ligand order at {center.tag}")
        if self._spec and self._spec.stereo_center:
            ranked = {b.spec.stereo_order: b for b in edges if b.spec and b.spec.stereo_order}
            if len(ranked) != center.degree:
                raise ValueError(f"changed or incomplete ligand order at {center.tag}")
            edges = tuple(ranked[j] for j in sorted(ranked))
        ligands = [edge.end if edge.start is self else edge.start for edge in edges]
        return tuple(ligands[j] if j is not None else None for j in center.ligand_order)

    @property
    def coordination_hydrogen_sites(self) -> tuple[int, ...]:
        """Zero-based positions of bracket H among coordination_sites, excluding vacancies."""
        center = self.stereo_center
        if not center or not self.spec or self.substituted:
            return ()
        hydrogens = range(center.degree, center.degree + (self.spec.hydrogens or 0))
        return tuple(site for site, index in enumerate(center.site_order) if index in hydrogens)

    @property
    def substituted(self) -> bool:
        return self._symbol != self._label_symbol

    def __cdxml_restore_label__(self, label: AtomLabel) -> None:
        """Complete the import once, before publishing the molecule and its contacts."""
        self.units.__cdxml_require_import__()
        if self.molecule.spec is not None or self._label is not None:
            raise ValueError("the atom label is already bound")
        self._label = label

    def __cdxml_restore_center__(self, center: StereoCenter | TetrahedralWinding) -> None:
        """Bind a configuration whose references could only be resolved after the bonds."""
        self.units.__cdxml_require_import__()
        if (
            self.molecule.spec is not None
            or not self._spec
            or self._spec.stereo_center
            or self._spec.winding
        ):
            raise ValueError("the stereocentre is already bound")
        if isinstance(center, TetrahedralWinding):
            self._spec = replace(self._spec, winding=center)
        else:
            self._spec = replace(self._spec, stereo_center=center)

    def __cdxml_restore_depth_origin__(self, origin_cm: float) -> None:
        """Bind the local z frame after all first-shell positions are known."""
        self.units.__cdxml_require_import__()
        if self.molecule.spec is not None or not self._spec or not self._spec.spatial:
            raise ValueError("a spatial atom is required during import")
        spatial = replace(self._spec.spatial, depth_origin_cm=origin_cm)
        self._spec = replace(self._spec, spatial=spatial)
        self.molecule.__cdxml_follow_depth__(self)

    @edit
    def __cdxml_project_depth__(self, distance_cm: float) -> None:
        """Carry existing local 3D evidence through a change of coordination view."""
        spec = self._spec
        if not spec or not (xyz := spec.spatial):
            return
        if xyz.depth_origin_cm is None:
            if distance_cm:
                raise ValueError("cannot reproject an independent spatial coordinate")
            return
        scale = self.molecule.world.zoom / spec.inherited_zoom
        depth = number(xyz.depth_origin_cm + distance_cm / scale)
        if self._same_length(xyz.depth_cm, depth):
            return
        self._record(Control.DEPTH, xyz.depth_cm, depth)
        self._spec = replace(spec, spatial=replace(xyz, depth_cm=depth))
        self.molecule.__cdxml_follow_depth__(self)

    @edit
    def __cdxml_place_label__(self, caption: AtomText) -> None:
        """Keep the resolved formula baseline and its alignment in the same edit."""
        spec = self._spec
        if not spec or len(spec.letters) != 1 or self.substituted:
            raise ValueError("a single atom caption is required")
        before = (spec.label_source, spec.letters[0])
        after = (LabelSource.POSITIONED, caption)
        if before != after:
            self._record(Control.LABEL_LAYOUT, before, after)
            self._spec = replace(spec, letters=(caption,), label_source=LabelSource.POSITIONED)

    def _explicit_label(self) -> AtomLabel | None:
        spec = self._spec
        if spec is None or len(spec.letters) != 1:
            return self._label
        text = spec.letters[0]
        if text.visible is False:
            return None
        sizes = tuple(
            glyph.style.size_cm
            for glyph in text.glyphs
            if glyph.text and glyph.style.size_cm is not None
        )
        if not sizes or min(sizes) <= 0:
            return None
        default = Unit.PT.convert(self.units.stylesheet.label_size, Unit.CM)
        if text.offset_cm is None and all(isclose(value, default) for value in sizes):
            return None
        return AtomLabel(text.offset_cm, sizes)

    @property
    def label_geometry(self) -> AtomLabel | None:
        label = self._explicit_label()
        if label is None or not self.substituted:
            return label
        # Prefixes have a separate superscript. Replacing the chemical name
        # redistributes the chosen point size over the newly authored runs.
        count = len(symbol_spans(self._symbol))
        return AtomLabel(label.offset_cm, label.sizes_cm[:1] * count)

    @property
    def label_offset(self) -> Point | None:
        """Authored baseline displacement in upright local units, or automatic."""
        if (label := self.label_geometry) is not None and label.offset_cm is not None:
            return self.units.read(label.offset_cm)
        return None

    @property
    def label_sizes(self) -> tuple[float, ...]:
        """Explicit local glyph sizes. An empty tuple uses automatic lettering."""
        label = self.label_geometry
        if label is None:
            return ()
        return tuple(self.units.read_length(size) for size in label.sizes_cm)

    @property
    def molecule(self) -> Molecule:
        parent = self.parent
        assert isinstance(parent, Molecule)
        return parent

    @property
    def symbol(self) -> str:
        return self._symbol

    @symbol.setter
    @edit
    def symbol(self, value: str) -> None:
        if not value or isinstance(self, Condensed):
            raise ValueError("an elemental atom needs a symbol")
        self._record(Control.ELEMENT, self._symbol, value)
        self._symbol = value

    @property
    def align(self) -> Align:
        return self._align


class Condensed(Atom):
    def __init__(
        self,
        parent: Molecule,
        at: Point,
        spans: tuple[Span, ...],
        color: str | None = None,
        align: str = "left",
        *,
        label: AtomLabel | None = None,
        spec: AtomSpec | None = None,
    ) -> None:
        spans = tuple(spans)
        super().__init__(
            parent, at, "".join(s.text for s in spans), color, align, label=label, spec=spec
        )
        self._spans = spans
        self._contents = Molecule(self, ORIGIN)

    @property
    def spans(self) -> tuple[Span, ...]:
        return self._spans

    @property
    def contents(self) -> Molecule:
        return self._contents


@dataclass(frozen=True, slots=True, eq=False)
class Bond(LinkedHandle):
    start: Atom
    end: Atom
    order: int | BondKind | None
    style: BondStyle | None
    color: RGB
    pen: BondPen = BondPen()
    spec: BondSpec | None = None

    @property
    def atropisomer(self) -> AxialWinding | None:
        """Axial winding in local ligand order, independent of document IDs."""
        return self.spec.atropisomer if self.spec else None

    def __post_init__(self) -> None:
        self._bind(object.__getattribute__(self, "start"))

    @property
    def visible(self) -> bool:
        """A usable replacement suppresses the original edge just like explicit hiding."""
        return self.spec is None or self.spec.visible is not False and not self.spec.replaced


class Molecule(Placed):
    def __init__(self, parent: Space, at: Point, *, spec: MoleculeSpec | None = None) -> None:
        super().__init__(parent, at)
        if isinstance(parent, Condensed):
            self._definition = parent
        self._atoms: list[Atom] = []
        self._bonds: list[Bond] = []
        self._members: dict[Item, None] = {}
        self._followers: dict[Space, None] = {}
        self._spec = spec
        self._relations = MolecularRelations()
        self._bold = False
        self._incident: dict[Atom, list[Bond]] = {}
        self._layers: dict[Bond, int] = {}

    @property
    def spec(self) -> MoleculeSpec | None:
        return self._spec

    @property
    def relations(self) -> MolecularRelations:
        return self._relations

    def restore(self, spec: MoleculeSpec, relations: MolecularRelations) -> None:
        """Bind chemical ordering after all endpoints and their bonds exist."""
        self.units.__cdxml_require_import__()
        self._spec, self._relations = spec, relations
        if relations.cleanup:
            self.units.__cdxml_changes__.follow_ancestors(self)
            for target in relations.cleanup:
                target.follow_cleanup(self)
                self.units.__cdxml_changes__.connect(self, target.molecule)

    @property
    def members(self) -> tuple[Item, ...]:
        """Other components placed in the fragment, including atom markers."""
        return tuple(self._members)

    @property
    def followers(self) -> tuple[Space, ...]:
        """Apply a frame change once, through the immediate logical parent."""
        return tuple(self._followers)

    def __cdxml_follow_depth__(self, atom: Atom) -> None:
        """Propagate scaling only to a ligand with a nonzero local depth."""
        spec = atom.spec
        if spec and (xyz := spec.spatial) and xyz.depth_origin_cm is not None:
            if xyz.depth_cm != xyz.depth_origin_cm:
                self.units.__cdxml_changes__.assign(self._followers, atom, None)

    def retain_member(self, item: Item) -> None:
        """Register a non-chemical child during reconstruction."""
        self.units.__cdxml_require_import__()
        parent = item.parent
        if item in self._members:
            raise ValueError("a member must be new and belong to this molecule")
        if isinstance(parent, Atom) and parent in self._incident:
            parent.retain_marker(item)
            self.units.__cdxml_changes__.assign(self._followers, parent, None)
        elif parent is self:
            self.units.__cdxml_changes__.assign(self._followers, item, None)
        else:
            raise ValueError("a member must belong to this molecule or one of its atoms")
        self.units.__cdxml_changes__.assign(self._members, item, None)

    @property
    def atoms(self) -> tuple[Atom, ...]:
        return tuple(self._atoms)

    @property
    def bonds(self) -> tuple[Bond, ...]:
        return tuple(self._bonds)

    @property
    def has_bold_bonds(self) -> bool:
        return self._bold

    def added_atoms(self, start: int) -> tuple[Atom, ...]:
        return tuple(self._atoms[start:]) if start else tuple(self._atoms)

    def added_bonds(self, start: int) -> tuple[Bond, ...]:
        return tuple(self._bonds[start:]) if start else tuple(self._bonds)

    @edit
    def add_atom(self, atom: Atom) -> None:
        """Register one fully specified atom in its owning molecular graph."""
        atom.check_active()
        if atom.parent is not self or atom in self._incident:
            raise ValueError("an atom must be new and belong to this molecule")
        self._append(len(self._atoms))
        self.units.__cdxml_changes__.append(self._atoms, atom)
        self.units.__cdxml_changes__.assign(self._incident, atom, [])
        self.__cdxml_follow_depth__(atom)

    @edit
    def atom(
        self,
        symbol: str,
        *,
        at: Point,
        color: str | None = None,
        align: str = "left",
        label_offset: Point | None = None,
        label_size: float | None = None,
    ) -> Atom:
        """Place an atom with an optional upright label in the current drawing unit."""
        offset = self.units.point(label_offset) if label_offset is not None else None
        standard = Unit.PT.convert(self.units.stylesheet.label_size, Unit.CM)
        size = self.units.length(positive(label_size)) if label_size is not None else standard
        label = None
        if offset is not None or not self._same_length(size, standard):
            label = AtomLabel(offset, (size,) * len(symbol_spans(symbol)))
        atom = Atom(self, at, symbol, color, align, label=label)
        self.add_atom(atom)
        return atom

    @edit
    def condensed(
        self, *content: Content, at: Point, color: str | None = None, align: str = "left"
    ) -> Molecule:
        """Draw a compact label and provide its expandable inner molecular graph."""
        atom = Condensed(self, at, runs(content), color, align)
        self.add_atom(atom)
        return atom.contents

    def incident(self, atom: Atom) -> tuple[Bond, ...]:
        """Read only the edges which can affect this atom's label."""
        return tuple(self._incident[atom])

    def to_rdkit(self) -> RDKitMolecule:
        """Build a fresh RDKit Mol from this logical graph and its current 2D view."""
        from .importers.readback import restore

        with self.units.__cdxml_changes__.reading():
            self.__cdxml_require_concrete_graph__()
            return restore(self)

    def __cdxml_require_concrete_graph__(self) -> None:
        if any(isinstance(atom, Condensed) for atom in self._atoms):
            raise ValueError("only concrete elemental atoms can be converted to RDKit")
        if (
            self.relations.sites
            or self.relations.edges
            or any(edge not in self._layers for links in self._incident.values() for edge in links)
        ):
            raise ValueError("cannot convert a partial molecular drawing to RDKit")

    def to_smiles(self, *, canonical: bool = True) -> str:
        """Write isomeric SMILES with permutations in output order, including allenes.

        Restricted single bonds require a richer representation. Use to_rdkit()
        to keep those axes on the returned graph.
        """
        from .importers.smiles_order import write_smiles

        return write_smiles(self.to_rdkit(), canonical=canonical)

    def visible_incident(self, atom: Atom, *, initial: bool = False) -> tuple[Bond, ...]:
        """Select logical contacts even when an external edge has no physical binding yet."""
        return tuple(
            bond
            for bond in self._incident[atom]
            if bond.visible and (not initial or bond.spec is not None)
        )

    @staticmethod
    def index_bond(bond: Bond) -> None:
        """Bind an imported edge stored outside the endpoints' owning fragment."""
        bond.start.units.__cdxml_require_import__()
        bond.end.units.__cdxml_require_import__()
        Molecule._index_bond(bond)

    @staticmethod
    def _index_bond(bond: Bond) -> None:
        """Each endpoint owns its contacts even when an outer group owns the edge."""
        for atom in dict.fromkeys((bond.start, bond.end)):
            atom.units.__cdxml_changes__.append(atom.molecule._incident[atom], bond)

    @edit
    def bond(
        self,
        start: Atom,
        end: Atom,
        *,
        order: int | str = 1,
        style: str = "solid",
        color: str | None = None,
    ) -> Bond:
        if isinstance(order, str):
            order = BondKind(order)
        elif type(order) is not int or order not in (1, 2, 3):
            raise ValueError("bond order must be 1, 2, 3 or dative")
        ink = self.units.stylesheet.ink if color is None else rgb(color)
        bond = Bond(start, end, order, BondStyle(style), ink)
        self.connect(bond)
        return bond

    def layer_of(self, bond: Bond) -> int:
        """Paint a new edge in connection order, independently of the atoms' ages."""
        return self._layers[bond]

    @edit
    def connect(self, bond: Bond, *, existing: bool = False) -> None:
        """Attach an edge once. Existing native bonds can have parallel endpoints."""
        if existing:
            self.units.__cdxml_require_import__()
        elif bond.order is BondKind.DATIVE and bond.style in (
            BondStyle.WEDGE,
            BondStyle.HASHED_WEDGE,
            BondStyle.HOLLOW_WEDGE,
            BondStyle.WAVY_WEDGE,
        ):
            raise ValueError("ChemDraw cannot show a wedge and a dative arrow on the same bond")
        start, end = bond.start, bond.end
        if (
            start not in self._incident
            or end not in self._incident
            or (start is end and not existing)
        ):
            raise ValueError("a bond needs two different atoms of this molecule")
        for edge in self._incident[start]:
            if edge is bond or (not existing and end in (edge.start, edge.end)):
                raise ValueError("these atoms are already connected")
        self._append(len(self._bonds), Control.LINKS)
        self.units.__cdxml_changes__.append(self._bonds, bond)
        self._bold |= bond.style is BondStyle.BOLD
        self.units.__cdxml_changes__.assign(
            self._layers, bond, self._units.__cdxml_changes__.draw()
        )
        self._index_bond(bond)
