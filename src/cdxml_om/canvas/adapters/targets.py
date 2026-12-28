"""Resolve a component rule's declared paths to concrete native instances."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, MutableMapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, TypeVar

from cdxml_om._generated.models import (
    Annotation,
    Bond,
    CDXMLRoot,
    ColorTable,
    FontTable,
    Node,
    Page,
    Text,
    TextRun,
)
from cdxml_om.core.handles import LiveHandle
from cdxml_om.core.models import CDXMLElement, CheckedIterator
from cdxml_om.geometry.visibility import replacement_on_sheet, sheet

from ..coordinates import Space
from ..drawing import Component, Level, Surface
from ..structure import Atom, Molecule
from ..structure import Bond as LogicalBond
from .dependencies import Ports, Relation, ports

if TYPE_CHECKING:
    from .context import Projection

_RESOURCES = ports(Relation.RESOURCES).members


class Sources:
    """Resolve only the handles reachable by a selected rule's declared read paths."""

    __slots__ = (
        "_logical",
        "_item",
        "_paths",
        "_reads",
        "_assigned",
        "_replacements",
        "_parents",
        "_factory",
    )

    def __init__(
        self,
        logical: Mapping[CDXMLElement, Space | LogicalBond],
        item: Space,
        reads: Ports,
        factory: Targets | None = None,
    ) -> None:
        self._factory = factory
        self._assigned: set[tuple[CDXMLElement, str]] | None = None
        self._replacements: set[CDXMLElement] | None = None
        self._parents: set[CDXMLElement] | None = None
        self._reads = reads
        self._logical = logical
        self._item = item
        self._paths = reads.relations

    def follow(self, owner: CDXMLElement, key: str, value: CDXMLElement) -> None:
        """An incident bond may point at another shape that governs its visibility."""
        if key != Bond.superseded_by.property_id or Relation.REPLACEMENTS not in self._paths:
            return
        # Checking visibility walks both endpoint paths up to their sheets.
        # This admits navigation only, never reads of unrelated ancestor fields.
        if self._parents is None:
            self._parents = set()
        for endpoint in (owner, value):
            current: CDXMLElement | None = endpoint
            while (
                current is not None
                and not isinstance(current, Page)
                and current not in self._parents
            ):
                self._parents.add(current)
                current = current.__cdxml_parent__()
        if replacement_on_sheet(value, sheet(owner)):
            if self._replacements is None:
                self._replacements = set()
            self._replacements.add(value)

    def assigned(self, owner: CDXMLElement, key: str) -> None:
        """Read back this rule's own successful outputs without consuming their old values."""
        if key not in self._reads.fields:
            if self._assigned is None:
                self._assigned = set()
            self._assigned.add((owner, key))

    def require_field(self, owner: CDXMLElement, key: str) -> None:
        if self._factory and self._factory.produced(owner):
            return
        if key not in self._reads.fields:
            if self._assigned and (owner, key) in self._assigned:
                return
            raise TypeError(f"undeclared projection input field {type(owner).__name__}.{key}")
        if (
            self._replacements
            and owner in self._replacements
            and key in (Bond.visible.property_id, Bond.superseded_by.property_id)
        ):
            return
        self.require_native(owner)

    def require_collection(self, owner: CDXMLElement | None, member: str) -> None:
        if self._factory and owner is not None and self._factory.produced(owner):
            return
        if member not in self._reads.members:
            raise TypeError(f"undeclared projection input collection {member}")
        if owner is None:
            if member not in _RESOURCES or Relation.RESOURCES not in self._paths:
                raise TypeError("undeclared projection input enumeration")
            return
        self.require_native(owner)

    def require_structure(self, owner: CDXMLElement) -> None:
        if Relation.STRUCTURE not in self._paths:
            raise TypeError("undeclared projection input structure")
        self.require_native(owner)

    def require_parent(self, owner: CDXMLElement) -> None:
        if self._parents is not None and owner in self._parents:
            return
        # A geometry write locates its sheet through all enclosing groups
        # and pages. This permits navigation only, never their field values.
        ancestor = self._logical.get(owner)
        if isinstance(ancestor, Space) and _within(self._item, ancestor):
            return
        self.require_native(owner)

    def require_geometry(self, owners: tuple[CDXMLElement, ...]) -> None:
        if Relation.GEOMETRY not in self._paths:
            raise TypeError("undeclared projection input geometry")
        for owner in owners:
            self.require_native(owner)

    def require_native(self, owner: CDXMLElement) -> None:
        """Resolve retained handles and reverse lookups through the same owner path."""
        current: CDXMLElement | None = owner
        while current is not None:
            if self._factory and self._factory.produced(current):
                return
            if isinstance(current, CDXMLRoot):
                return
            if (logical := self._logical.get(current)) is not None:
                self.require(logical)
                return
            spec = getattr(current, "__spec_id__", "")
            if spec in _RESOURCES and Relation.RESOURCES in self._paths:
                return
            if spec not in self._reads.members:
                break
            current = current.__cdxml_parent__()
        raise TypeError(f"undeclared projection input owner {type(owner).__name__}")

    def require_point(self, source: Space) -> None:
        """A terminal label uses the direction of its incident bond."""
        if source is self._item:
            return
        if isinstance(source, Atom) and Relation.LINKS in self._paths:
            owner = self._item
            if isinstance(owner, Atom) and any(
                source is edge.start or source is edge.end
                for edge in owner.molecule.visible_incident(owner)
            ):
                return
            if (
                isinstance(owner, Molecule)
                and source.molecule is not owner
                and any(
                    owner in (edge.start.molecule, edge.end.molecule)
                    for edge in source.molecule.visible_incident(source)
                )
            ):
                return
        self.require(source)

    def require(self, source: Space | LogicalBond, relation: Relation | None = None) -> None:
        if relation is not None and relation not in self._paths:
            raise TypeError(f"undeclared projection input relation {relation.name}")
        if source is not self._item and not self._allows(source):
            raise TypeError(f"undeclared projection input owner {type(source).__name__}")

    def _allows(self, source: Space | LogicalBond) -> bool:
        owner = self._item
        if Relation.DRIVER in self._paths and isinstance(owner, Component):
            if source is owner.authored_driver:
                return True
        if Relation.PARENT in self._paths and (
            source is owner.parent or isinstance(owner, Level) and source is owner.profile.parent
        ):
            return True
        if isinstance(source, LogicalBond):
            if Relation.LINKS in self._paths:
                if owner in (source.start, source.end):
                    return True
                if isinstance(owner, Surface) and owner.owns_bond(source):
                    return True
            return Relation.MEMBERS in self._paths and all(
                _within(node, owner) for node in (source.start, source.end)
            )
        return Relation.MEMBERS in self._paths and _within(source, owner)


K = TypeVar("K")
V = TypeVar("V")


class Bindings(LiveHandle, MutableMapping[K, V]):
    """A retained mapping or cursor consults the rule active at each access."""

    __slots__ = ("_current", "_rows", "_require")

    def __init__(
        self,
        current: Callable[[], Sources | None],
        rows: dict[K, V],
        require: Callable[[Sources, K], None] | None = None,
    ) -> None:
        self._current = current
        self._rows = rows
        self._require = require

    def _unrestricted(self) -> None:
        if self._current() is not None:
            raise TypeError("undeclared projection input enumeration or index edit")

    def __getitem__(self, key: K) -> V:
        if (source := self._current()) is not None:
            if self._require is None:
                raise TypeError("undeclared projection input index")
            self._require(source, key)
        return self._rows[key]

    def __iter__(self) -> Iterator[K]:
        self._unrestricted()
        return CheckedIterator(iter(self._rows), self._unrestricted)

    def __len__(self) -> int:
        self._unrestricted()
        return len(self._rows)

    def __setitem__(self, key: K, value: V) -> None:
        self._unrestricted()
        self._rows[key] = value

    def __delitem__(self, key: K) -> None:
        self._unrestricted()
        del self._rows[key]

    def popitem(self) -> tuple[K, V]:
        # The rollback journal removes additions in reverse insertion order.
        self._unrestricted()
        return self._rows.popitem()


def _within(item: Space, owner: Space) -> bool:
    current: Space | None = item
    while current is not None and current is not owner:
        current = current.parent
    return current is owner


@dataclass(slots=True)
class Targets:
    """A factory owns its new subtree. An edit owns its bindings and declared edges.

    No traversal or sheet-wide set is needed. New members are registered by
    the insertion operation before a factory can attach labels and metadata.
    """

    ctx: Projection
    # Ownership checks can authorize a write without reading the old member.
    logical: Mapping[CDXMLElement, Space | LogicalBond]
    item: Space
    writes: Ports | None
    paths: frozenset[Relation]
    parent: CDXMLElement | None
    roots: frozenset[str]
    _created: set[CDXMLElement] = field(default_factory=set[CDXMLElement])

    def produced(self, owner: CDXMLElement) -> bool:
        """A factory can read back the members created within its own call."""
        return owner in self._created

    def created(self, children: Sequence[CDXMLElement]) -> None:
        self._created.update(children)

    def bind(self, item: Space | LogicalBond, *parts: CDXMLElement) -> None:
        """A link to a foreign handle must fail even when no field is assigned."""
        self._descendant(item if isinstance(item, Space) else item.start)
        if isinstance(item, LogicalBond):
            self._descendant(item.end)
        for part in parts:
            self.require(part)

    def _descendant(self, item: Space) -> None:
        if not _within(item, self.item):
            raise TypeError("undeclared projection owner")

    def delegate(self, item: Space, parent: CDXMLElement) -> None:
        """A child factory may write only under its actual physical container."""
        logical = item.parent
        if logical is None:
            raise TypeError("undeclared projection parent")
        if self.item is not item:
            self._descendant(logical)
        if isinstance(logical, Level):
            expected: CDXMLElement | None = self.ctx.container(logical)
        else:
            expected = self.ctx.objects.get(logical)
            if isinstance(expected, Node):
                # A charge belongs to its atom but is stored in the same fragment.
                expected = expected.parent
        if expected is not parent:
            raise TypeError("undeclared projection parent")

    def require(self, owner: CDXMLElement, *, insert: str | None = None) -> None:
        if insert in _RESOURCES and (
            owner is self.ctx.doc.root or isinstance(owner, (ColorTable, FontTable))
        ):
            # Resource creation has its own declared member types and indexes.
            return
        if insert in self.roots and owner is self.parent:
            return
        if self._owns(owner):
            return
        raise TypeError(
            f"undeclared projection target {type(owner).__name__} for {type(self.item).__name__}"
        )

    def require_marker(self, owner: CDXMLElement) -> None:
        # Preserving an inferred profile marks its existing rail starts. This
        # must not grant permission to edit or create those nodes themselves.
        if Relation.RAILS in self.paths and isinstance(owner, Node):
            level = self.logical.get(owner)
            if isinstance(level, Level) and level.profile is self.item:
                rail = self.ctx.read_rail(level)
                if owner is rail.start:
                    return
        self.require(owner)

    def _local(self, owner: CDXMLElement | None) -> bool:
        if owner is None:
            return False
        if owner in self._created:
            return True
        if self.writes is None:
            return False
        if self.logical.get(owner) is self.item:
            return True
        primary = self.ctx.objects.get(self.item)
        return (
            primary is not None
            and getattr(owner, "__spec_id__", "") in self.writes.members
            and owner.parent is primary
        )

    def _owns(self, owner: CDXMLElement) -> bool:
        if self._local(owner):
            return True
        if self.writes is None:
            return False
        if isinstance(owner, Annotation) and Relation.MARKERS in self.writes.relations:
            return owner.parent is not None and self._owns(owner.parent)
        if Relation.LABELS in self.paths:
            # A label path starts at this component. It cannot extend some
            # other permission (e.g. a marker on the containing fragment).
            if isinstance(owner, TextRun):
                label = owner.parent
                return isinstance(label, Text) and (self._local(label) or self._local(label.parent))
            if isinstance(owner, Text):
                return self._local(owner.parent)
        primary = self.ctx.objects.get(self.item)
        if primary is None:
            return False
        if Relation.PARENT in self.writes.relations and primary.parent is owner:
            return True
        if Relation.LINKS in self.writes.relations and isinstance(primary, Node):
            return isinstance(owner, Bond) and (owner.begin is primary or owner.end is primary)
        return False
