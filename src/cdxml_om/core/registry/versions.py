"""Retain readable XML revisions without indexing or copying a book on each edit."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from copy import deepcopy
from weakref import ref

from lxml import etree

Branch = tuple[etree.ElementTree, dict[etree.Element, etree.Element]]
RestoreText = Callable[[etree.Element], None]
RestoreTail = Callable[[etree.Element, etree.Element], None]


def clone_tree(source: etree.ElementTree) -> etree.ElementTree:
    """Copy the entire XML document, preserving the order outside the root."""
    tree = deepcopy(source)
    # Some lxml versions repeatedly insert following nodes after the root.
    root = tree.getroot()
    suffix = list(root.itersiblings())
    if len(suffix) > 1:
        original = source.getroot().itersiblings()
        if any(
            etree.tostring(a) != etree.tostring(b) for a, b in zip(suffix, original, strict=True)
        ):
            for node in suffix:
                root.addnext(node)
    return tree


class _Source:
    """Physical source shared by snapshots until an unrestricted structural write."""

    def __init__(self, tree: etree.ElementTree) -> None:
        self.tree = tree
        self.originals: tuple[etree.Element, ...] | None = None

    def freeze(self) -> None:
        # Retain the original identities. The editor can now detach, move or
        # reorder those nodes without changing the path of a historical edit.
        originals = tuple(self.tree.iter())
        tree = clone_tree(self.tree)
        self.tree, self.originals = tree, originals

    def branch(self) -> Branch:
        tree = clone_tree(self.tree)
        originals = self.originals or self.tree.iter()
        return tree, dict(zip(originals, tree.iter(), strict=True))


class _Changes:
    """First physical writes since a reader pinned this version.

    Older views share the suffix of the history. The live writer holds only a
    weak reference to its end, so a released drawing never pins older changes.
    """

    def __init__(self, source: _Source) -> None:
        self.source = source
        self.next: _Changes | None = None
        self.attributes: dict[etree.Element, dict[str, str]] = {}
        self.leading: dict[etree.Element, RestoreText] = {}
        self.tails: dict[etree.Element, RestoreTail] = {}
        self.inserted: dict[etree.Element, None] = {}
        self.retracted: list[tuple[etree.Element, etree.Element, etree.Element | None]] = []

    def fork(self) -> _Changes:
        if not (self.attributes or self.leading or self.tails or self.inserted or self.retracted):
            return self
        self.next = _Changes(self.source)
        return self.next

    def restore(self, targets: dict[etree.Element, etree.Element]) -> None:
        # A rollback removes provisional children in reverse insertion order.
        # Restore parents and following siblings first, then apply field deltas.
        for container, child, following in reversed(self.retracted):
            copy = deepcopy(child)
            if following is None:
                targets[container].append(copy)
            else:
                targets[following].addprevious(copy)
            targets.update(zip(child.iter(), copy.iter(), strict=True))
        # An insertion already unwound by a failed layout may have no counterpart.
        for owner, attributes in self.attributes.items():
            if (target := targets.get(owner)) is not None:
                target.attrib.clear()
                target.attrib.update(attributes)
        for owner, restore in self.leading.items():
            if (target := targets.get(owner)) is not None:
                restore(target)
        for owner, tail in self.tails.items():
            if (target := targets.get(owner)) is not None:
                if (parent := target.getparent()) is not None:
                    tail(parent, target)
        for owner in reversed(self.inserted):
            if (target := targets.get(owner)) is not None:
                if (parent := target.getparent()) is not None:
                    parent.remove(target)

    def read(self) -> Branch:
        tree, targets = self.source.branch()
        changes: list[_Changes] = []
        current: _Changes | None = self
        while current is not None:
            changes.append(current)
            current = current.next
        for delta in reversed(changes):
            delta.restore(targets)
        return tree, targets


class TreeVersions:
    """Private physical history for immutable drawing results. No live OM references."""

    def __init__(self, tree: etree.ElementTree, *, shared: Callable[[], bool]) -> None:
        self._tree = tree
        self._shared = shared
        self._latest: ref[_Changes] | None = None

    @property
    def current(self) -> _Changes | None:
        return self._latest() if self._latest is not None else None

    def retain(self) -> Callable[[], Branch]:
        current = self.current
        version = current.fork() if current else _Changes(_Source(self._tree))
        self._latest = ref(version)
        # An already escaped lxml handle can mutate the tree without passing
        # through our change journal, even if its owner just called reindex().
        if self._shared():
            self.freeze()
        return version.read

    def attributes(self, owner: etree.Element) -> None:
        if (changes := self.current) and owner not in changes.attributes:
            changes.attributes[owner] = dict(owner.attrib)

    def text(self, owner: etree.Element, undo: RestoreText) -> None:
        if changes := self.current:
            changes.leading.setdefault(owner, undo)

    def tail(self, owner: etree.Element, undo: RestoreTail) -> None:
        if changes := self.current:
            changes.tails.setdefault(owner, undo)

    def inserting(self, children: Iterable[etree.Element]) -> None:
        if changes := self.current:
            changes.inserted.update(dict.fromkeys(children))

    def retracting(self, parent: etree.Element, child: etree.Element) -> None:
        """Retain a removed subtree only if it was part of an outstanding preview."""
        if changes := self.current:
            if child in changes.inserted:
                del changes.inserted[child]
            else:
                changes.retracted.append((parent, child, child.getnext()))

    def freeze(self) -> None:
        """Separate the source once before an unrestricted or nonlocal rewrite."""
        if changes := self.current:
            changes.source.freeze()
        self._latest = None
