"""Arrange contracted backbone labels, keeping real bonds and terminal caps."""

from __future__ import annotations

from cmath import rect
from collections.abc import Sequence
from itertools import pairwise
from math import dist, pi, sin
from statistics import median
from typing import TYPE_CHECKING, cast

from ..chemistry import BondStyle
from ..coordinates import ORIGIN, Point, Space, Unit
from ..structure import Atom, Bond, Molecule
from ..stylesheet import validate_residue_count
from .geometry import center

if TYPE_CHECKING:
    from ..drawing import Page


def _terminal(atom: Atom) -> bool:
    return bool(atom.spec and atom.spec.connection_type == "Terminus")


def _residue(atom: Atom) -> bool:
    spec = atom.spec
    if spec is None:
        return False
    if spec.kind in ("Fragment", "Nickname", "GenericNickname") or _terminal(atom):
        return True
    # Older one-letter drawings can reopen with a labelled C, S or T
    # interpreted as an element. Require the role, label and backbone to
    # agree. Leave the native element, isotope and any warning untouched.
    if (
        spec.kind not in (None, "Element")
        or spec.connection_type not in ("Peptide", "DNA", "RNA")
        or len(spec.letters) != 1
        or len(atom.symbol) != 1
        or "".join(run.text for run in spec.letters[0].glyphs) != atom.symbol
    ):
        return False
    bonds = atom.molecule.incident(atom)
    return bool(bonds) and all(b.spec and b.spec.connectivity == "Staggered" for b in bonds)


def _backbones(molecule: Molecule) -> list[tuple[list[Atom], bool]]:
    """Use bond paths and attachment roles, never file order or an atom ID sort."""
    atoms = molecule.atoms
    if not molecule.spec or molecule.spec.sequence in (None, "Unknown") or not atoms:
        raise ValueError("expected a contracted biopolymer")
    if molecule.relations.sites or molecule.relations.edges:
        raise ValueError("a partial sequence cannot be aligned")
    neighbors: dict[Atom, list[Atom]] = {}
    incoming: set[Atom] = set()
    owned = set(molecule.bonds)
    for atom in atoms:
        if not _residue(atom):
            raise ValueError("contract expanded structures before aligning residues")
        neighbors[atom] = []
        for bond in molecule.incident(atom):
            if bond not in owned or bond.order != 1:
                raise ValueError("expected a complete single-bonded backbone")
            # A cross-link is real chemistry, but does not order the residues.
            if bond.spec and bond.spec.connectivity == "Bridged":
                continue
            neighbors[atom].append(bond.start if bond.end is atom else bond.end)
            if bond.end is atom:
                incoming.add(atom)
        if len(neighbors[atom]) > 2 or (_terminal(atom) and len(neighbors[atom]) != 1):
            raise ValueError("ambiguous or branched biopolymer backbone")
    ends = [atom for atom in atoms if len(neighbors[atom]) <= 1]
    chains: list[tuple[list[Atom], bool]] = []
    used: set[Atom] = set()
    # Termini can precede every residue in native node order. Follow the
    # directed start first. Any remaining degree-two components are rings.
    for atom in (*sorted(ends, key=incoming.__contains__), *atoms):
        if atom in used:
            continue
        cyclic = len(neighbors[atom]) == 2
        chain: list[Atom] = []
        while atom not in used:
            used.add(atom)
            chain.append(atom)
            for other in neighbors[atom]:
                if other not in used:
                    atom = other
                    break
        if all(_terminal(a) for a in chain) or (cyclic and len(chain) < 3):
            raise ValueError("invalid residue chain")
        chains.append((chain, cyclic))
    return chains


def _path(
    chain: list[Atom],
    widths: dict[Atom, float],
    line: int,
    block: int,
    spacing: float,
    gap: float,
    height: float,
) -> list[complex]:
    """Start each line on the same residue axis. Caps do not consume a column."""
    first, last = int(_terminal(chain[0])), int(_terminal(chain[-1]))
    count = len(chain) - first - last
    result: list[complex] = []
    x = 0.0
    for index, atom in enumerate(chain):
        i = index - first
        row, column = divmod(min(max(0, i), count - 1), line)
        if i < 0:
            x = -(widths[atom] + widths[chain[1]]) / 2 - spacing
        elif column == 0 and i < count:
            x = 0.0
        else:
            x += (widths[chain[index - 1]] + widths[atom]) / 2 + spacing
            if i < count and column % block == 0:
                x += gap
        result.append(complex(x, row * height))
    return result


def _generic_length(
    path: list[Atom],
    widths: dict[Atom, float],
    size: float,
    block: int,
    fallback: float,
) -> float:
    """For a chain of generic labels the incoming backbone supplies the scale."""
    if len(path) < 2:
        return fallback
    points = [complex(*atom.local.origin) for atom in path]
    # A previously arranged chain already carries its spacing in the white
    # space between successive labels. Counting their widths as bond length
    # a second time would change the diagram after every cleanup.
    # The previous line length may have been reduced to fit a narrow page.
    # A native file rounds positions to hundredths of a point.
    tolerance = Unit.PT.convert(0.04, Unit.CM)
    first = int(_terminal(path[0]))
    count = len(path) - first - int(_terminal(path[-1]))
    line = next(
        (i for i in range(1, count) if abs((points[first + i] - points[first]).imag) > tolerance),
        count,
    )
    gap = 0.8 * size
    if line == 1 and count > 1:
        spacing = ((points[first + 1] - points[first]).imag - 0.9 * size) / 1.25
    else:
        last = max(1, first + line - 1)
        tight = _path(path, widths, line, block, 0.0, gap, 0.0)
        spacing = (points[last] - points[0] - tight[last] + tight[0]).real / last
    if spacing > 0:
        height = max(0.9 * size + 1.25 * spacing, 1.45 * size)
        grid = _path(path, widths, line, block, spacing, gap, height)
        shift = points[0] - grid[0]
        if all(abs(p - q - shift) < tolerance for p, q in zip(points, grid, strict=True)):
            return spacing / 0.4
    lengths = [dist(a.local.origin, b.local.origin) for a, b in pairwise(path)]
    return median(lengths) or fallback


def _metrics(
    molecule: Molecule, paths: list[tuple[list[Atom], bool]], block: int, creating: bool
) -> tuple[dict[Atom, float], float, float, float]:
    """Advance labels by their actual run widths and leave a visible bond between them."""
    units = molecule.units
    sheet = units.stylesheet
    default_size = size = Unit.PT.convert(sheet.label_size, Unit.CM)
    widths: dict[Atom, float] = {}
    for atom in molecule.atoms:
        style = atom.label_geometry
        font = max(style.sizes_cm, default=default_size) if style else default_size
        font *= atom.local.zoom
        size = max(size, font)
        widths[atom] = units.measure.text_advance(
            atom.symbol, font, sheet.label_font, sheet.label_face or 0
        )
    length = sheet.bond_length_in(Unit.CM)
    if molecule.spec and molecule.spec.sequence == "Biopolymer":
        if not creating and len(paths) == 1 and not paths[0][1]:
            length = _generic_length(paths[0][0], widths, size, block, length)
        height = 0.9 * size + length / 2
    else:
        height = (1.21 if any(len(a.symbol) > 1 for a in widths) else 0.92) * size + length / 2
    return widths, size, 0.4 * length, max(height, 1.45 * size)


def arrange(
    molecule: Molecule,
    line: int | None,
    block: int | None,
    *,
    clean_up: bool = True,
    creating: bool = False,
) -> None:
    validate_residue_count(line)
    validate_residue_count(block)
    chains = _backbones(molecule)
    sheet = molecule.units.stylesheet
    block = block or sheet.residue_block_count or 10
    default_line = sheet.residue_wrap_count or 40
    widths, size, spacing, height = _metrics(molecule, chains, block, creating)
    width = max(widths.values())
    gap = 0.8 * size
    pitch = width + spacing
    if not clean_up:
        line = block = len(molecule.atoms)
    elif line is None:
        line = default_line
        # Explicit counts take precedence. Bound the remaining pitch conservatively
        # so that even a wide label and the return path fit inside the page.
        page_width = cast("Page", molecule.sheet).size_cm[0] / molecule.world.zoom
        caps = max(int(_terminal(path[0])) + int(_terminal(path[-1])) for path, _ in chains)
        available = page_width - width - caps * pitch - 2 * spacing
        line = min(line, len(molecule.atoms), max(1, int(available / pitch) + 1))
        while line > 1 and (line - 1) * pitch + (line - 1) // block * gap > available:
            line -= 1
    positions: dict[Atom, complex] = {}
    top = 0.0
    for chain, cyclic in chains:
        if cyclic:
            radius = pitch / (2 * sin(pi / len(chain)))
            row = [rect(radius, 2 * pi * j / len(chain) - pi / 2) for j in range(len(chain))]
        else:
            row = _path(chain, widths, line, block, spacing, gap, height)
        offset = complex(0, top - min(p.imag for p in row))
        positions.update((a, p + offset) for a, p in zip(chain, row, strict=True))
        top = max(p.imag for p in row) + offset.imag + 1.5 * height
    if creating or chains[0][1]:
        shift = center(tuple(complex(*a.local.origin) for a in positions)) - center(
            tuple(positions.values())
        )
    else:
        first = chains[0][0][0]
        shift = complex(*first.local.origin) - positions[first]
    for atom, point in positions.items():
        target = point + shift
        atom.move_to(molecule.units.read((target.real, target.imag)))


def _labels(sequence: object, kind: object) -> tuple[str, ...]:
    if not isinstance(kind, str):
        raise TypeError("expected a sequence type")
    if isinstance(sequence, str) and kind.casefold() == "peptide3":
        if len(sequence) % 3:
            raise ValueError("Peptide3 requires complete three-letter labels")
        sequence = tuple(sequence[i : i + 3] for i in range(0, len(sequence), 3))
    if not isinstance(sequence, Sequence) or not sequence:
        raise ValueError("expected an ordered sequence of residue labels")
    labels: list[str] = []
    for value in cast(Sequence[object], sequence):
        if (
            not isinstance(value, str)
            or not value
            or not value.isprintable()
            or value != value.strip()
        ):
            raise ValueError("expected a nonempty residue label")
        labels.append(value)
    return tuple(labels)


def create(
    parent: Space,
    sequence: str | Sequence[str],
    kind: str,
    at: Point,
    line: int | None,
    block: int | None,
    *,
    clean_up: bool,
) -> Molecule:
    labels = _labels(sequence, kind)
    units = parent.units
    sheet = units.stylesheet
    data = units.sequence_drawing(kind, labels, sheet)
    molecule = Molecule(parent, at, spec=data.fragment)
    previous = None
    for label, spec in zip(labels, data.residues, strict=True):
        atom = Atom(molecule, ORIGIN, label, sheet.atom_ink, "center", spec=spec)
        molecule.add_atom(atom)
        if previous is not None:
            molecule.connect(Bond(previous, atom, 1, BondStyle.SOLID, sheet.ink, spec=data.link))
        previous = atom
    arrange(molecule, line, block, clean_up=clean_up, creating=True)
    return molecule
