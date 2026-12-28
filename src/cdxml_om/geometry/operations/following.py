"""Plan authored follow links independently of the chosen storage layout."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from typing import TypeVar

from cdxml_om._generated.models import Bond, ColoredMolecularArea, Graphic, Node
from cdxml_om.core.errors import CodecError, MutationError, ReferenceResolutionError
from cdxml_om.core.models import CDXMLElement

from ..visibility import charge_hosts, containers, sheet
from .compose import Composition
from .context import GeometrySource
from .relations import structural_nodes
from .selection import Selection

_Member = TypeVar("_Member")
_Driver = TypeVar("_Driver")


def ordered_links(links: Mapping[_Member, _Driver]) -> Iterator[tuple[_Member, _Driver]]:
    """Visit a driver before its followers. Ignore whole paths ending in a cycle."""
    pending: dict[object, tuple[_Member, _Driver]] = {k: (k, v) for k, v in links.items()}
    invalid: set[object] = set()
    while pending:
        _, (member, target) = pending.popitem()
        path = {member: target}
        while target in pending:
            member, target = pending.pop(target)
            path[member] = target
        if target in path or target in invalid:
            invalid.update(path)
            continue
        yield from reversed(path.items())


class MotionFollowers:
    """Index driver and storage ancestry once, then walk only the requested paths."""

    def __init__(self, links: Iterable[tuple[CDXMLElement, CDXMLElement]]) -> None:
        self._carried: dict[CDXMLElement, list[CDXMLElement]] = {}
        hosts: dict[CDXMLElement, Node | None] = {}

        def represented_atom(item: CDXMLElement) -> Node | None:
            if not isinstance(item, Graphic):
                return None
            if item not in hosts:
                hosts[item] = next(charge_hosts(item), None)
            return hosts[item]

        accepted = {
            member: driver
            for member, driver in links
            if not isinstance(member.parent, Node)
            and represented_atom(member) is None
            and (page := sheet(member)) is not None
            and sheet(driver) is page
        }
        for member, driver in ordered_links(accepted):
            storage = set(containers(member))
            # Atom motion already carries its charge symbol. Extend the path
            # to user attachments without assigning the symbol a second time.
            sources = dict.fromkeys((driver, *containers(driver)))
            if (atom := represented_atom(driver)) is not None:
                sources.update(dict.fromkeys((atom, *containers(atom))))
            for start in sources:
                # A common container already moves both sites in one traversal.
                if start not in storage:
                    self._carried.setdefault(start, []).append(member)

    def companions(
        self, items: tuple[CDXMLElement, ...], source: GeometrySource
    ) -> tuple[CDXMLElement, ...]:
        if not self._carried:
            return ()
        work = list(items)
        for item in items:
            if isinstance(item, (Bond, ColoredMolecularArea)):
                work.extend(structural_nodes(item))
        present = set(work)
        initial = len(work)
        for driver in work:
            for member in self._carried.get(driver, ()):
                if member in present:
                    continue
                present.add(member)
                # A damaged marker may address an unpositioned drawing. As
                # during import, preserve it without binding the broken path.
                try:
                    Composition.check_target(Selection((member,), source), member, preflight=True)
                except (CodecError, MutationError, ReferenceResolutionError):
                    continue
                work.append(member)
        return tuple(work[initial:])
