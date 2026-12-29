"""The ordered, visible contents of a logical sheet, including its container boundaries."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, MutableMapping
from typing import TypeAlias

from cdxml_om._generated.models import (
    Annotation,
    Arrow,
    Bond,
    Border,
    BracketedGroup,
    ChemicalProperty,
    ColoredMolecularArea,
    Curve,
    EmbeddedObject,
    Fragment,
    Graphic,
    Group,
    ObjectTag,
    ReactionScheme,
    ReactionStep,
    RegistryNumber,
    Represent,
    Table,
    Text,
)
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.revisions import RevisionMap

from ..cache import CacheHistory, Patch, commit
from ..style import DrawingStyle
from ..visibility import (
    Drawable,
    Representable,
    Scope,
    attached_texts,
    containers,
    residue_block,
    visible,
)

Item: TypeAlias = Drawable | ColoredMolecularArea | EmbeddedObject
Member: TypeAlias = Item | Group | Fragment
# A direct, non-molecular mark has no graph topology of its own.
Independent: TypeAlias = Arrow | Curve | Graphic | Text | EmbeddedObject


class Contents:
    """Index immediate children lazily. Rendering and measurement share this traversal."""

    def __init__(self, owner: Scope, style: DrawingStyle):
        self.owner = owner
        self.style = style
        self._members: MutableMapping[Scope, tuple[Member, ...]] = RevisionMap()
        self._owners: MutableMapping[Member, tuple[Scope, int]] = RevisionMap()
        self._omitted: MutableMapping[Scope, bool] = RevisionMap()
        self._hidden: MutableMapping[Scope, bool] = RevisionMap()
        self._indexed: MutableMapping[Scope, bool] = RevisionMap()
        self._suppressed: MutableMapping[Member, bool] = RevisionMap()

    def preserve(self, history: CacheHistory) -> None:
        history.watch(self._members)
        history.watch(self._owners)
        history.watch(self._omitted)
        history.watch(self._hidden)
        history.watch(self._indexed)
        history.watch(self._suppressed)

    def reuse(self, previous: Contents) -> None:
        """A coordinate-only pass preserves visibility, membership and document order."""
        self._members = Patch(previous._members)
        self._owners = Patch(previous._owners)
        self._omitted = Patch(previous._omitted)
        self._hidden = Patch(previous._hidden)
        self._indexed = Patch(previous._indexed)
        self._suppressed = Patch(previous._suppressed)

    def publish(self) -> None:
        self._members = commit(self._members)
        self._owners = commit(self._owners)
        self._omitted = commit(self._omitted)
        self._hidden = commit(self._hidden)
        self._indexed = commit(self._indexed)
        self._suppressed = commit(self._suppressed)

    def track(self, item: CDXMLElement) -> None:
        """Remember a path to cached ink, even when the child was inspected directly."""
        for scope in containers(item):
            if scope in self._indexed:
                break
            self._indexed[scope] = True

    def indexed(self, parent: Scope) -> Iterator[Member]:
        """Invalidate cached descendants without opening an unmeasured subtree."""
        if parent in self._indexed:
            for child in self.children(parent):
                yield child
                if isinstance(child, (Group, Fragment)):
                    yield from self.indexed(child)

    def slots(self, parent: Scope) -> tuple[Member, ...]:
        """Keep a stable extent-tree leaf even while a mark is hidden."""
        if parent not in self._members:
            self.track(parent)
            self._members[parent] = tuple(self._select(parent))
            for index, member in enumerate(self._members[parent]):
                self._owners[member] = parent, index
        return self._members[parent]

    def suppressed(self, item: Member) -> bool:
        return item in self._suppressed

    def children(self, parent: Scope) -> Iterator[Member]:
        return (item for item in self.slots(parent) if not self.suppressed(item))

    def _unhide(self, parent: Scope) -> None:
        for container in containers(parent):
            self._hidden.pop(container, None)

    def toggle(self, item: Independent) -> None:
        parent = item.parent
        assert isinstance(parent, Scope)
        self._unhide(parent)
        if self._visible(item):
            self._suppressed.pop(item, None)
        else:
            self._suppressed[item] = True

    def extend(self, parent: Scope, additions: tuple[CDXMLElement, ...]) -> tuple[Member, ...]:
        """Index only a newly appended suffix. Cold branches remain lazy."""
        self._unhide(parent)
        if parent not in self._members:
            return ()
        existing = self._members[parent]
        added = tuple(self._select(parent, additions))
        self._members[parent] = existing + added
        for index, member in enumerate(added, len(existing)):
            self._owners[member] = parent, index
        return added

    def host(self, target: CDXMLElement) -> Item | None:
        """Find the page member drawing an item, including separately drawn captions."""
        current: CDXMLElement | None = target
        candidates: list[Item] = []
        while current is not None and not isinstance(current, Scope):
            if isinstance(current, Item):
                candidates.append(current)
            current = current.parent
        if not isinstance(current, Scope):
            return None
        self.slots(current)
        return next(
            (
                item
                for item in candidates
                if (entry := self._owners.get(item))
                and entry[0] is current
                and not self.suppressed(item)
            ),
            None,
        )

    def hidden(self, parent: Scope) -> bool:
        """Omit a frame only when every drawing inside it is currently hidden."""
        if parent not in self._hidden:
            # A stored frame usually needs only the first visible child. Do not
            # turn a visibility query into a measurement of all descendants.
            members = self._members.get(parent)
            seen = False
            for child in members if members is not None else self._select(parent):
                seen = True
                if self.suppressed(child):
                    continue
                if not isinstance(child, (Group, Fragment)) or not self.hidden(child):
                    self._hidden[parent] = False
                    break
            else:
                self._hidden[parent] = seen or parent in self._omitted
        return self._hidden[parent]

    def locations(self, item: CDXMLElement) -> Iterator[tuple[Scope, int]]:
        """Paths to measured containers, including the host of an embedded caption."""
        while item is not self.owner:
            if isinstance(item, Member) and (entry := self._owners.get(item)):
                yield entry
                item = entry[0]
            elif (parent := item.parent) is not None:
                item = parent
            else:
                break

    def owner_of(self, member: Member) -> Scope:
        """Return the immediate scope that contributes this item to a frame."""
        return self._owners[member][0]

    def items(
        self, parent: Scope | None = None, *, include_hidden_bonds: bool = False
    ) -> Iterator[Item]:
        for child in self.slots(parent if parent is not None else self.owner):
            if self.suppressed(child) and not (include_hidden_bonds and isinstance(child, Bond)):
                continue
            if isinstance(child, (Fragment, Group)):
                yield from self.items(child, include_hidden_bonds=include_hidden_bonds)
            else:
                yield child

    def _visible(self, item: Representable | ObjectTag) -> bool:
        with self.style.reading(item):
            return visible(item, page=self.owner, style=self.style)
        # An unreadable visibility flag need not hide the rest of a supported item.
        return True

    def _captions(self, obj: Drawable, numbers: set[int]) -> Iterator[Text]:
        for text in attached_texts(obj, style=self.style):
            if not self._visible(text):
                continue
            # Multiple chains in one biopolymer can restart the numbering.
            # Only the first visible copy of each automatic block number prints.
            with self.style.reading(text):
                node = residue_block(text)
                if node is not None and node.residue_id is not None:
                    if node.residue_id in numbers:
                        continue
                    numbers.add(node.residue_id)
            yield text

    def _select(
        self, parent: Scope | ObjectTag, additions: Iterable[CDXMLElement] | None = None
    ) -> Iterator[Member]:
        numbers: set[int] = set()
        for obj in parent.iter_children() if additions is None else additions:
            if isinstance(obj, (Fragment, Group, ColoredMolecularArea)):
                yield obj
            elif isinstance(obj, Representable):
                if self._visible(obj):
                    yield obj
                    if isinstance(obj, Drawable):
                        yield from self._captions(obj, numbers)
                elif isinstance(parent, Scope):
                    if isinstance(obj, Independent | Bond):
                        self._suppressed[obj] = True
                        yield obj
                    else:
                        self._omitted[parent] = True
            elif isinstance(obj, ObjectTag):
                if self._visible(obj):
                    yield from self._select(obj)
                elif isinstance(parent, Scope):
                    self._omitted[parent] = True
            elif isinstance(obj, Border) and isinstance(parent.parent, Table):
                # The table owns shared borders, not either cell.
                continue
            elif not isinstance(
                obj,
                (
                    Annotation,
                    ReactionScheme,
                    ReactionStep,
                    BracketedGroup,
                    # The separate display text supplies the visible ink.
                    ChemicalProperty,
                    RegistryNumber,
                    Represent,
                ),
            ):
                self.style.issue(obj, "unsupported page object")
