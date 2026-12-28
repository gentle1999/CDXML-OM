"""Editable reaction participants share the ordinary group coordinate system."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .changes import LinkedHandle

if TYPE_CHECKING:
    from .drawing import Group, Page, Text
    from .shapes import Stroke
    from .structure import Atom, Molecule


@dataclass(frozen=True, slots=True, eq=False)
class Reaction(LinkedHandle):
    """One reaction step. The group and its individual members remain editable.

    The tuples follow the input's participant order. Each atom pair points
    from a reactant to its corresponding product, in mapping number order.
    """

    group: Group | Page
    reactants: tuple[Molecule, ...]
    products: tuple[Molecule, ...]
    agents: tuple[Molecule, ...]
    arrow: Stroke
    _pluses: tuple[Text | None, ...]
    atom_map: tuple[tuple[Atom, Atom], ...]
    above: tuple[Molecule | Text, ...] = ()
    below: tuple[Molecule | Text, ...] = ()

    def __post_init__(self) -> None:
        self._bind(object.__getattribute__(self, "group"))

    @property
    def pluses(self) -> tuple[Text, ...]:
        """Fill missing slots without moving a product's existing sign to a reactant."""
        extras = iter(self.group.__cdxml_extra_pluses__)
        slots = (sign if sign is not None else next(extras, None) for sign in self._pluses)
        return tuple(sign for sign in slots if sign is not None) + tuple(extras)

    @property
    def missing_pluses(self) -> int:
        """Number of principal separators still absent from the drawing."""
        required = len(self.reactants) + len(self.products) - 2
        present = sum(sign is not None for sign in self._pluses[:required])
        return max(0, required - present - len(self.group.__cdxml_extra_pluses__))
