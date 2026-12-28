"""Typed OM relationships that connect components across containment boundaries."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from contextlib import ExitStack
from dataclasses import dataclass
from enum import Enum, auto
from functools import partial
from typing import TypeAlias, TypeGuard

from cdxml_om._generated.models import (
    Arrow,
    Bond,
    ColoredMolecularArea,
    Fragment,
    Graphic,
    Group,
    Node,
    ReactionStep,
    Text,
)
from cdxml_om.core.errors import MutationError
from cdxml_om.core.models import CDXMLElement

from ..visibility import Representable, above_crossing, replacement_on_sheet, sheet

PendingFields: TypeAlias = Mapping[CDXMLElement, Collection[str]]
InkTest: TypeAlias = Callable[[PendingFields], bool]


@dataclass(frozen=True, slots=True)
class Reconnection:
    """A structural writer and its endpoint identities before an indexed edit."""

    bond: Bond
    begin: Node
    end: Node


_MEMBERS = frozenset((ReactionStep.reactants.property_id, ReactionStep.products.property_id))
_DESCRIPTIVE = frozenset(
    (
        ReactionStep.arrows.property_id,
        ReactionStep.reaction_step_plusses.property_id,
        ReactionStep.reaction_step_objects_above_arrow.property_id,
        ReactionStep.reaction_step_objects_below_arrow.property_id,
        ReactionStep.reaction_step_atom_map.property_id,
        ReactionStep.reaction_step_atom_map_auto.property_id,
        ReactionStep.reaction_step_atom_map_manual.property_id,
    )
)


def _crossing(source: Bond, target: Bond, pending: PendingFields) -> bool:
    # A depth change can introduce or remove an existing exclusion. Keep
    # that transition ordered, then use only the established stacking order.
    return (
        Bond.z.property_id in pending.get(source, ())
        or Bond.z.property_id in pending.get(target, ())
        or above_crossing(source, target)
    )


class Relation(Enum):
    """What the source reads from its target, independent of XML storage.

    Keep unfamiliar references coupled. A crossing affects only the source's
    ink. A replacement can also carry a legacy shaft's controls. A step
    describes existing marks. Its two sides can share label cleanup only.
    """

    SHARED = auto()
    CROSSING = auto()
    REPLACEMENT = auto()
    REACTION_MEMBER = auto()
    DESCRIPTIVE = auto()

    @classmethod
    def of(cls, property_id: str) -> Relation:
        if property_id == Bond.crossing_bonds.property_id:
            return cls.CROSSING
        if property_id == Text.superseded_by.property_id:
            return cls.REPLACEMENT
        if property_id in _MEMBERS:
            return cls.REACTION_MEMBER
        if property_id in _DESCRIPTIVE:
            return cls.DESCRIPTIVE
        return cls.SHARED

    def participant(self, host: CDXMLElement, target: CDXMLElement) -> bool:
        """Test a proposed link before attachment, using the destination sheet."""
        if self is Relation.SHARED:
            return True
        if self is Relation.REACTION_MEMBER:
            return isinstance(target, Fragment)
        if self is Relation.CROSSING:
            return isinstance(target, Bond) and sheet(host) is sheet(target)
        return self is Relation.REPLACEMENT and replacement_on_sheet(target, sheet(host))

    def connects(self, source: CDXMLElement, target: CDXMLElement) -> bool:
        """Steps use cleanup followers. Only other active links join the graph."""
        return (
            self is not Relation.REACTION_MEMBER
            and (self is not Relation.CROSSING or isinstance(source, Bond))
            and (self is not Relation.REPLACEMENT or isinstance(source, Representable))
            and self.participant(source, target)
        )

    def carries_controls(self, source: CDXMLElement, target: CDXMLElement) -> bool:
        """Can the target write its reader's coordinates through this active link?

        A graphic can become coincident with its arrow between queued edits.
        Only the solver sees each intermediate shaft and decides whether to
        carry it. Retain that order even when both share one table branch.
        """
        return self is Relation.SHARED or (
            self is Relation.REPLACEMENT
            and isinstance(source, Graphic)
            and isinstance(target, Arrow)
        )

    def ink_test(self, source: CDXMLElement, target: CDXMLElement) -> InkTest | None:
        """Defer reading stacking order until the particular stroke is requested."""
        if self is Relation.CROSSING and isinstance(source, Bond) and isinstance(target, Bond):
            return partial(_crossing, source, target)
        return None


Link: TypeAlias = tuple[CDXMLElement, Relation, CDXMLElement]


@dataclass(frozen=True, slots=True)
class LinkDelta:
    """Old and current declarations from the same affected regions."""

    before: Iterable[Link]
    after: Iterable[Link]


LinkObserver: TypeAlias = Callable[[LinkDelta | None, ExitStack | None], None]


def ancestors(item: CDXMLElement) -> Iterator[CDXMLElement]:
    while (parent := item.parent) is not None:
        yield parent
        item = parent


def carries_vertices(
    child: CDXMLElement, parent: CDXMLElement | None
) -> TypeGuard[Bond | ColoredMolecularArea]:
    """A group bond or an area can bring external atoms into a parent gesture."""
    return isinstance(child, ColoredMolecularArea) or (
        isinstance(parent, Group) and isinstance(child, Bond)
    )


def structural_nodes(item: Node | Bond | ColoredMolecularArea) -> Iterator[Node]:
    """Select only the endpoints of a bond or the vertices of an area."""
    if isinstance(item, Node):
        yield item
    elif isinstance(item, Bond):
        yield item.begin
        yield item.end
    else:
        for basis in item.basis_objects:
            if isinstance(basis, Bond):
                yield basis.begin
                yield basis.end
            elif isinstance(basis, Node):
                yield basis
            else:
                raise MutationError("unsupported molecular area basis")


def representations(item: CDXMLElement) -> Iterator[CDXMLElement]:
    """Reconsider originals when their replacement becomes invisible."""
    pending = [item]
    seen: set[CDXMLElement] = set()
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        yield current
        if isinstance(current, Graphic):
            for link in current.representations:
                yield link.object_reference
        if isinstance(current, Representable):
            pending.extend(
                ref.source
                for ref in current.document.references_to(current)
                if (
                    Relation.of(ref.property_id) is Relation.REPLACEMENT
                    and Relation.REPLACEMENT.connects(ref.source, current)
                )
                or (isinstance(current, Node) and isinstance(ref.source, Bond))
            )
