"""Index exceptions to inherited motion using typed input facts and structural links.

Only the document adapter sees element identities. Links internal to one
fragment need no wrappers, including at the point where a typed control changes.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Generator, Iterable, Iterator
from contextlib import ExitStack, contextmanager
from itertools import chain

from lxml import etree

from cdxml_om._generated._metadata import PROPERTY_METADATA
from cdxml_om._generated.models import Bond, CDXMLRoot, Fragment, Group, Node, ObjectTag, Page
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.core.handles import restore_writer
from cdxml_om.core.models import CDXMLElement, unwrap
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.core.schema.bindings import SPEC_ID_BY_XML_TAG
from cdxml_om.geometry.coordinates.inputs import InitialParameter, Unreadable
from cdxml_om.geometry.operations.controls import INHERITANCE, METADATA_ONLY
from cdxml_om.geometry.operations.controls.dependencies import MotionKind
from cdxml_om.geometry.operations.controls.molecules import carbon_labels_enabled
from cdxml_om.geometry.operations.relations import Link, LinkDelta, LinkObserver, Relation
from cdxml_om.geometry.visibility import Scope

from .source_policy import Facts, SourcePolicy, present

_MODELS = {name: OBJECT_BY_SPEC_ID[key] for name, key in SPEC_ID_BY_XML_TAG.items()}
_SCOPE = frozenset(name for name, model in _MODELS.items() if model in (Page, Group, Fragment))
_FRAGMENT = frozenset(name for name, model in _MODELS.items() if model is Fragment)
_ENDPOINTS = (Bond.begin.property_id, Bond.end.property_id)
_REPLACEMENT = PROPERTY_METADATA[Bond.superseded_by.property_id].xml_name
_POLICIES = {
    name: SourcePolicy.compile(model, policy)
    for name, model in _MODELS.items()
    if (policy := INHERITANCE.get(model)) is not None
}


def _model(element: etree.Element) -> type[CDXMLElement] | None:
    tag = element.tag
    return _MODELS.get(tag) if isinstance(tag, str) else None


def _page(item: etree.Element) -> etree.Element | None:
    """Match the drawing's sheet roots, including a nickname's private definition."""
    result: etree.Element | None = None
    for node in chain((item,), item.iterancestors()):
        model = _model(node)
        if model is Page:
            result = node
        elif model in (Fragment, Group) and (host := node.getparent()) is not None:
            if _model(host) is Node:
                return node
    return result


def _region(item: etree.Element) -> etree.Element | None:
    """Page and group members can change independently. A fragment owns its links."""
    if _model(item) is Page:
        return item
    while (parent := item.getparent()) is not None:
        if _model(parent) in (Page, Group):
            return item
        item = parent
    return None


def _cleanup(item: etree.Element, policy: SourcePolicy, facts: Facts) -> bool:
    """Only an enabled or unreadable cleanup switch on a caption can be a follower."""
    spec = policy.declaration
    if not spec.needs_cleanup or spec.caption is None:
        return False
    flag = facts.get(spec.needs_cleanup)
    enabled = isinstance(flag, Unreadable) or (
        isinstance(flag, InitialParameter) and bool(flag.value)
    )
    return enabled and any(_model(child) is spec.caption for child in item)


class _BranchIndex:
    """Raw exceptions and union-find roots for one independent piece of the tree."""

    def __init__(self, facts: Callable[[etree.Element], Facts]) -> None:
        self._facts = facts
        self.limits: dict[etree.Element, MotionKind] = {}
        self.framed: set[etree.Element] = set()
        self.shared: set[etree.Element] = set()
        self.cleanup: dict[etree.Element, list[etree.Element]] = {}
        self._components: dict[etree.Element, etree.Element] = {}
        self._order: dict[etree.Element, int] = {}
        self.links: set[tuple[etree.Element, Relation, etree.Element]] = set()
        self.unbonded: set[etree.Element] = set()
        self._endpoints: dict[etree.Element, etree.Element] | None = None
        self.external = False
        self.unresolved = False

    def _constrain(self, item: etree.Element, reasons: MotionKind = MotionKind.ALL) -> None:
        # A malformed frame on the scope itself also prevents deferred projection.
        for parent in chain((item,), item.iterancestors()):
            if isinstance(parent.tag, str) and parent.tag in _SCOPE:
                prior = self.limits.get(parent, MotionKind.NONE)
                if reasons in prior:
                    break
                self.limits[parent] = prior | reasons
                if _MODELS[parent.tag] is Page:
                    break

    def representative(self, item: etree.Element) -> etree.Element:
        """Path compression keeps shared vertices in one dependency component."""
        root = item
        while root in self._components:
            root = self._components[root]
        while item is not root:
            following = self._components[item]
            self._components[item] = root
            item = following
        return root

    def inspect(self, item: etree.Element) -> None:
        if not isinstance(item.tag, str):
            return
        if (host := item.getparent()) is not None and host.tag in _FRAGMENT:
            self._order[item] = len(self._order)
        policy = _POLICIES.get(item.tag)
        if policy is None:
            self._constrain(item)
            return
        spec = policy.declaration
        facts = self._facts(item)
        if spec.leaf and len(item):
            if _cleanup(item, policy, facts):
                if (parent := item.getparent()) is not None and parent.tag in _FRAGMENT:
                    self.cleanup.setdefault(parent, []).append(item)
                self._constrain(item)
                return
            # A metadata child has no geometry to inherit. Its own policy and
            # references are inspected separately, as are those of a caption.
            if any(
                kind not in METADATA_ONLY and (spec.caption is None or kind is not spec.caption)
                for kind in map(_model, item)
            ):
                self._constrain(item)
                return
        if spec.stationary:
            host = item.getparent()
            if host is None or host.tag not in _SCOPE or not policy.stationary(facts):
                self._constrain(item)
                return
            # A fixed caption is independent of a plain drag. A frame
            # around it or a goal for the final center requires remeasurement.
            self._constrain(item, MotionKind.UNIFORM)
        framed = policy.framed(facts)
        if framed and item.tag in _SCOPE:
            for parent in chain((item,), item.iterancestors()):
                if isinstance(parent.tag, str) and parent.tag in _SCOPE:
                    self.framed.add(parent)
                    if _model(parent) is Page:
                        break
        # SupersededBy is a structural reference owned by the link index.
        sensitive = any(
            item.get(_REPLACEMENT) is not None
            if key == Bond.superseded_by.property_id
            else present(facts, key)
            for key in spec.scale_sensitive
        )
        if blocked := spec.blocked(framed=framed, sensitive=sensitive):
            self._constrain(item, blocked)
        if spec.needs_bond and not blocked & MotionKind.SCALE:
            self.unbonded.add(item)
        if not policy.valid(facts):
            self._constrain(item)

    def _visible_bond(self, *members: etree.Element) -> bool:
        """Only a visible edge and two visible atoms certify uniform scaling."""
        for item in members:
            if item.get(_REPLACEMENT) is not None:
                return False
            flag = self._facts(item).get(Bond.visible.property_id)
            if flag is not None and (not isinstance(flag, InitialParameter) or not flag.value):
                return False
        return True

    def link(self, source: etree.Element, key: str, target: etree.Element | None) -> None:
        relation = Relation.of(key)
        if relation is Relation.DESCRIPTIVE:
            # The document registry still owns these references for validation and edits.
            return
        if target is None:
            self.unresolved = True
            self._constrain(source)
            return
        if relation is not Relation.SHARED:
            # Retain ink links and reaction membership through regrouping and
            # retargeting without merging independent molecular components.
            self.links.add((source, relation, target))
            return
        parent = source.getparent()
        if (
            parent is not None
            and parent.tag in _FRAGMENT
            and target.getparent() is parent
            and source.tag not in _SCOPE
            and target.tag not in _SCOPE
        ):
            # Only complete same-fragment pairs count here. External controllers
            # use the active sheet graph when their component is projected.
            if (
                self.unbonded
                and key in _ENDPOINTS
                and _model(source) is Bond
                and _model(target) is Node
            ):
                if self._endpoints is None:
                    self._endpoints = {}
                if (first := self._endpoints.pop(source, None)) is None:
                    self._endpoints[source] = target
                elif self._visible_bond(source, first, target):
                    self.unbonded.discard(first)
                    self.unbonded.discard(target)
            left, right = self.representative(source), self.representative(target)
            if left is not right:
                # The registry visits incoming references by target, a region
                # refresh by source. Queued edits keep the same branch key in
                # both cases by using the first member in document order.
                if self._order[right] < self._order[left]:
                    left, right = right, left
                self._components[right] = left
            return
        # External controllers can drive other atoms in the same fragment.
        # Use its common frame as their transaction boundary.
        for endpoint in (source, target):
            if endpoint.tag in _FRAGMENT:
                self.shared.add(endpoint)
            elif (host := endpoint.getparent()) is not None and host.tag in _FRAGMENT:
                self.shared.add(host)
        if _page(source) is not _page(target):
            self.external = True
        self.links.add((source, relation, target))

    def finish(self) -> None:
        self._endpoints = None
        self._order.clear()
        for atom in self.unbonded:
            self._constrain(atom, MotionKind.SCALE)
        self.unbonded.clear()


class SourceIndex:
    """Index independent subtrees and count their contributions to the enclosing scopes."""

    def __init__(self, objects: ObjectRegistry) -> None:
        self._objects = objects
        self._parts: dict[etree.Element | None, _BranchIndex] = {}
        self._limits: dict[etree.Element, Counter[MotionKind]] = {}
        self._framed: Counter[etree.Element] = Counter()
        self._shared: Counter[etree.Element] = Counter()
        self._incoming: dict[etree.Element, Counter[etree.Element | None]] = {}
        self._linked: dict[etree.Element | None, _BranchIndex] = {}
        self._dirty: set[etree.Element] = set()
        self._external = False
        self._unresolved = False
        self._ready = False
        self._undo: ExitStack | None = None
        self._observer: LinkObserver | None = None
        self._build()

    def observe(self, observer: LinkObserver) -> None:
        """Publish link changes once the old and new partitions are both known."""
        self._observer = observer

    def invalidate(self) -> None:
        # Retain known cross-sheet dependencies until a rebuild proves the
        # links are gone, even if a later append can identify its own page.
        if (undo := self._undo) is not None:
            # Keep the old tables intact. An explicit global change may replace
            # them inside a batch, but failure still has a constant-time inverse.
            undo.callback(setattr, self, "_ready", self._ready)
            undo.callback(setattr, self, "_parts", self._parts)
            undo.callback(setattr, self, "_limits", self._limits)
            undo.callback(setattr, self, "_framed", self._framed)
            undo.callback(setattr, self, "_shared", self._shared)
            undo.callback(setattr, self, "_incoming", self._incoming)
            undo.callback(setattr, self, "_linked", self._linked)
            undo.callback(setattr, self, "_dirty", self._dirty)
        self._ready = False
        self._parts = {}
        self._limits = {}
        self._framed = Counter()
        self._shared = Counter()
        self._incoming = {}
        self._linked = {}
        self._dirty = set()
        if self._observer is not None:
            self._observer(None, self._undo)

    @contextmanager
    def tracking(self, undo: ExitStack) -> Generator[None, None, None]:
        """Journal the region changes actually published by this plan."""
        undo.callback(setattr, self, "_external", self._external)
        undo.callback(setattr, self, "_unresolved", self._unresolved)
        with restore_writer(self, "_undo"):
            self._undo = undo
            yield

    def _contribute(self, root: etree.Element | None, part: _BranchIndex, delta: int) -> None:
        """Removing one exception must not unlock a scope with a second exception."""
        for scope, reasons in part.limits.items():
            totals = self._limits.setdefault(scope, Counter())
            totals[reasons] += delta
            if not totals[reasons]:
                del totals[reasons]
                if not totals:
                    del self._limits[scope]
        for counts, members in ((self._framed, part.framed), (self._shared, part.shared)):
            for member in members:
                counts[member] += delta
                if not counts[member]:
                    del counts[member]
        if not part.links:
            return
        if delta > 0:
            self._linked[root] = part
        else:
            del self._linked[root]
        for _, _, target in part.links:
            self._count_link(root, target, delta)

    def _count_link(self, root: etree.Element | None, target: etree.Element, delta: int) -> None:
        # Several strokes in the same region can refer to the same crossing.
        incoming = self._incoming.setdefault(target, Counter())
        incoming[root] += delta
        if not incoming[root]:
            del incoming[root]
            if not incoming:
                del self._incoming[target]

    def crossing(self, source: Bond, target: Bond, *, add: bool) -> None:
        """A local ink edge cannot change molecular components or inherited poses."""
        if not self._ready:
            return
        raw, other = unwrap(source), unwrap(target)
        root = _region(raw)
        if root in self._dirty:
            # The next batch boundary will index this row from the registry.
            return
        part = self._parts[root]
        edge = raw, Relation.CROSSING, other
        if add == (edge in part.links):
            return
        if add:
            part.links.add(edge)
            self._linked[root] = part
        else:
            part.links.remove(edge)
            if not part.links:
                del self._linked[root]
        self._count_link(root, other, 1 if add else -1)

    def _scan(self, root: etree.Element) -> _BranchIndex:
        part = _BranchIndex(self._objects.__cdxml_imported__)
        # A nested table has a separate region for each cell and its members.
        # A leaf or container header owns just one object in this region.
        sources: Iterable[etree.Element] = (root,)
        if len(root) and _model(root) not in (Group, Page):
            sources = [item for item in root.iter() if _region(item) is root]
        for item in sources:
            part.inspect(item)
        for source in sources:
            for key, target in self._objects.__cdxml_reference_targets__(source):
                part.link(source, key, target)
        part.finish()
        return part

    def refresh(
        self, touched: set[etree.Element] | None, *, constructing: bool = False
    ) -> set[Scope] | None:
        """Rebuild affected link components, including old incoming references.

        A valid link has indexed ends even when it crosses sheets. Only an
        unresolved ID or an unknown former region needs document-wide recovery.
        """
        if not touched or self._unresolved or (self._external and not self._ready):
            self.invalidate()
            return None
        if constructing:
            members = self._objects.__cdxml_collections__
            if touched == {members.root} and not members.root_children(Page.__spec_id__):
                # Defaults installed before the first page affect the drawing,
                # but the empty index still describes every existing branch.
                return None
            # Adding a top-level page also touches its parent. The append-only
            # construction path cannot modify root defaults in this operation.
            touched = touched.difference(
                host
                for item in touched
                if _model(item) is Page
                and (host := item.getparent()) is not None
                and _model(host) is CDXMLRoot
            )
        pages: set[Scope] = set()
        regions: set[etree.Element] = set()
        retired: set[etree.Element] = set()
        batching = self._objects.transaction is not None
        external = False
        for item in touched:
            if item in self._parts:
                retired.add(item)
            for referrer in self._incoming.get(item, ()):
                if referrer is None:
                    self.invalidate()
                    return None
                if self._objects.attached(referrer):
                    regions.add(referrer)
            if not self._objects.attached(item):
                if constructing:
                    self.invalidate()
                    return None
                continue
            page, region = _page(item), _region(item)
            if page is None or region is None:
                self.invalidate()
                return None
            owner = self._objects.wrap(page)
            assert isinstance(owner, Scope)
            if not self._ready and not constructing and isinstance(owner, Page):
                self.invalidate()
                return None
            pages.add(owner)
            regions.add(region)
            if not self._ready or batching:
                for field, target in self._objects.__cdxml_reference_targets__(item):
                    relation = Relation.of(field)
                    if relation is Relation.DESCRIPTIVE:
                        continue
                    if target is None:
                        self._unresolved = True
                        self.invalidate()
                        return None
                    if relation is Relation.SHARED and _page(target) is not page:
                        external = True
                        self._external = True

        if not pages:
            self.invalidate()
            return None
        # Keep the old drawing boundary when a real cross-sheet participant
        # changes, without rescanning unrelated components on either sheet.
        external |= any(
            part.external for key in regions | retired if (part := self._parts.get(key))
        )
        affected = None if external else pages
        if not self._ready:
            # A future traversal will build the index once. Do not scan the
            # rest of the document just to invalidate the appended page.
            return affected
        if batching:
            # A molecule may arrive as separate vertex, edge, label and marker
            # insertions. Replace its region once at the next read or commit.
            fresh = (regions | retired) - self._dirty
            if fresh:
                if self._undo is not None:
                    self._undo.callback(self._dirty.difference_update, fresh)
                self._dirty.update(fresh)
            return affected
        return affected if self._replace(regions, retired) else None

    def finish_batch(self) -> None:
        """Flush the final tree shape, excluding regions detached during the batch."""
        if not self._dirty:
            return
        dirty, self._dirty = self._dirty, set()
        if (undo := self._undo) is not None:
            undo.callback(setattr, self, "_dirty", dirty)
        regions = {key for key in dirty if self._objects.attached(key) and _region(key) is key}
        self._replace(regions, dirty)

    def _replace(self, regions: set[etree.Element], retired: set[etree.Element]) -> bool:
        updated = {key: self._scan(key) for key in regions}
        if any(part.unresolved for part in updated.values()):
            self._unresolved = True
            self.invalidate()
            return False
        external = any(part.external for part in updated.values())
        self._external |= external
        changed = retired | regions
        # A link can change the component boundary at its remote end. Reaction
        # steps also need refreshing when a participant gains or loses labels.
        affected: set[etree.Element | None] = set(changed)
        for key in changed:
            for part in (self._parts.get(key), updated.get(key)):
                if part is not None:
                    affected.update(_region(item) for item in part.shared)
                    for fragment in part.cleanup:
                        affected.update(self._incoming.get(fragment, ()))
        before = self._parts_with_links(affected)
        for key in changed:
            if (undo := self._undo) is not None:
                undo.callback(self._install, key, self._parts.get(key))
            self._install(key, updated.get(key))
        after = self._parts_with_links(affected)
        if self._observer is not None and (before or after):
            self._observer(LinkDelta(self._links(before), self._links(after)), self._undo)
        return not external

    def _parts_with_links(self, affected: set[etree.Element | None]) -> list[_BranchIndex]:
        return [part for key in affected if (part := self._linked.get(key)) is not None]

    def _install(self, key: etree.Element, part: _BranchIndex | None) -> None:
        if old := self._parts.pop(key, None):
            self._contribute(key, old, -1)
        if part is not None:
            self._parts[key] = part
            self._contribute(key, part, 1)

    def _build(self) -> None:
        self.finish_batch()
        if self._ready:
            return
        if self._undo is not None:
            self.invalidate()
        self._external = False
        self._unresolved = False
        candidates = self._objects.__cdxml_candidates__(CDXMLElement)
        if self._undo is None and not self._objects.raw_exposed:
            # A single moving vertex asks for its host's bond count and caption tags.
            # Discover those rows here, without another walk on the first point read.
            candidates = self._objects.__cdxml_collections__.indexing(
                candidates,
                owners=(Fragment.__spec_id__, Group.__spec_id__),
                members=(Bond.__spec_id__, ObjectTag.__spec_id__),
            )
        for item in candidates:
            key = _region(item)
            if key not in self._parts:
                self._parts[key] = _BranchIndex(self._objects.__cdxml_imported__)
            self._parts[key].inspect(item)
        for source, field, target in self._objects.__cdxml_reference_elements__():
            self._parts[_region(source)].link(source, field, target)
        for key, part in self._parts.items():
            part.finish()
            self._contribute(key, part, 1)
            self._external |= part.external
            self._unresolved |= part.unresolved
        self._ready = True

    def component(self, member: CDXMLElement, parent: Fragment) -> CDXMLElement:
        self._build()
        element = unwrap(parent)
        if element in self._shared:
            return parent
        region = self._parts[_region(element)]
        return self._objects.wrap(region.representative(unwrap(member)))

    def cleanup(self, fragment: Fragment) -> Iterator[Node]:
        """Only atoms with a caption and an enabled cleanup rule can follow remotely."""
        element = unwrap(fragment)
        if self._objects.raw_exposed:
            # An external handle can toggle the switch before reindex().
            for atom in fragment.nodes:
                item = unwrap(atom)
                if _cleanup(item, _POLICIES[atom.xml_tag], self._objects.__cdxml_imported__(item)):
                    yield atom
            return
        self._build()
        for raw in self._parts[_region(element)].cleanup.get(element, ()):
            node = self._objects.wrap(raw)
            assert isinstance(node, Node)
            yield node

    def _links(self, parts: Iterable[_BranchIndex]) -> Iterator[Link]:
        for part in parts:
            for a, relation, b in part.links:
                yield self._objects.wrap(a), relation, self._objects.wrap(b)

    def links(self) -> Iterator[Link]:
        self._build()
        yield from self._links(self._linked.values())

    def uniform(self, scope: Scope, kind: MotionKind = MotionKind.DRAG) -> bool:
        if self._objects.raw_exposed:
            return False
        if kind & MotionKind.SCALE and carbon_labels_enabled(scope.document.root):
            # A document default can expose an implicit carbon. The atom adapter
            # must project its final font size with the transformed controls.
            return False
        self._build()
        element = unwrap(scope)
        if element in self._framed:
            kind |= MotionKind.UNIFORM
        return not any(reason & kind for reason in self._limits.get(element, ()))
