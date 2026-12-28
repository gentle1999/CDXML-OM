"""Arrange a single reaction step from validated molecular drawings in local units."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..cleanup.reaction import arrange
from ..coordinates import ORIGIN, positive
from ..reactions import Reaction
from .model import Depiction, ReactionDepiction
from .placement import place

if TYPE_CHECKING:
    from ..drawing import Group, Text
    from ..structure import Atom, Molecule


def _mapping(side: tuple[Depiction, ...]) -> dict[int, tuple[int, int]]:
    indices: dict[int, tuple[int, int]] = {}
    for i, mol in enumerate(side):
        for j, atom in enumerate(mol.atoms):
            if key := atom.atom_map:
                if key in indices:
                    raise ValueError(f"duplicate atom map {key} on one side of the reaction")
                indices[key] = (i, j)
    return indices


def compose(
    group: Group,
    drawing: ReactionDepiction,
    bond_length: float | None,
    *,
    clean_up: bool,
) -> Reaction:
    """Build the participant handles once. Reuse the editor's equation layout."""
    units = group.units
    length = (
        units.stylesheet.bond_length_in(units.unit)
        if bond_length is None
        else positive(bond_length)
    )
    start, end = _mapping(drawing.reactants), _mapping(drawing.products)
    pluses: list[Text] = []

    def build(row: tuple[Depiction, ...], *, separators: bool = True) -> tuple[Molecule, ...]:
        molecules: list[Molecule] = []
        for mol in row:
            participant = group.group()
            molecules.append(participant.add(place(participant, mol, ORIGIN, length)))
        if separators:
            pluses.extend(group.text("+", at=ORIGIN, align="center") for _ in row[1:])
        return tuple(molecules)

    reactants = build(drawing.reactants)
    arrow = group.arrow(ORIGIN, (length, 0.0))
    products = build(drawing.products)
    # A literal plus in the conditions can disable ChemDraw's Clean Up Reaction.
    agents = build(drawing.agents, separators=False)

    def atom(side: tuple[Molecule, ...], index: tuple[int, int]) -> Atom:
        return side[index[0]].atoms[index[1]]

    pairs = tuple(
        (atom(reactants, start[key]), atom(products, end[key]))
        for key in sorted(start.keys() & end.keys())
    )
    reaction = Reaction(
        group, reactants, products, agents, arrow, tuple(pluses), pairs, below=agents
    )
    arrange(reaction, bond_length=length, wrap=clean_up)
    return reaction
