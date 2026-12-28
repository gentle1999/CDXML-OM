"""Project typed controls and placements onto the retained CDXML representation."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack, suppress
from itertools import chain

from lxml import etree

from cdxml_om._generated._metadata import PROPERTY_METADATA
from cdxml_om.core.codecs import decode_property_value
from cdxml_om.core.codecs.geometry import merge_coordinates
from cdxml_om.core.errors import CodecError
from cdxml_om.core.markers import MarkerValue
from cdxml_om.core.models import CDXMLElement, unwrap
from cdxml_om.core.registry.versions import clone_tree
from cdxml_om.core.revisions import RevisionMap
from cdxml_om.core.schema.attributes import AttributeEdit, read_property_attribute
from cdxml_om.core.schema.bindings import field_for
from cdxml_om.geometry.coordinates import ComponentCoordinate, Role
from cdxml_om.geometry.coordinates.state import Assignment, Placement, Source
from cdxml_om.layout.logical import LogicalGeometry
from cdxml_om.layout.scene import Rebind

Encode = Callable[[str, object], str | None]


def _counterpart(
    element: etree.Element, known: dict[etree.Element, etree.Element]
) -> etree.Element:
    """An attribute-only projection preserves child order, including extension nodes."""
    path: list[tuple[etree.Element, int]] = []
    while element not in known:
        parent = element.getparent()
        if parent is None:
            raise ValueError("projection requires an attached element")
        path.append((element, parent.index(element)))
        element = parent
    match = known[element]
    for child, index in reversed(path):
        match = match[index]
        known[child] = match
    return match


class ProjectedTree:
    """An output-only tree. Validation findings still refer to the live OM objects."""

    def __init__(self, source: etree.ElementTree, edits: Iterator[AttributeEdit]) -> None:
        self.tree = clone_tree(source)
        self.transferred = False
        root = self.tree.getroot()
        # Materialize paths only for edited objects. A validation diagnostic can
        # locate its source later without pinning every lxml wrapper on both trees.
        targets = {source.getroot(): root}
        self.original = {root: source.getroot()}
        for edit in edits:
            target = _counterpart(edit.element, targets)
            edit.apply(target)
            self.original[target] = edit.element

    def source_of(self, element: etree.Element) -> etree.Element:
        return _counterpart(element, self.original)


class CDXMLProjection:
    """The sole translation of solved coordinates into concrete XML attributes."""

    def __init__(self, model: LogicalGeometry, encode: Encode) -> None:
        self.model = model
        self.encode = encode
        self.logical_inputs = False
        self._cached: ProjectedTree | None = None
        self._unchanged = False
        self._prefixes = RevisionMap[CDXMLElement, tuple[str, ...]]()

    def remember_order(self, owner: CDXMLElement, undo: ExitStack | None = None) -> None:
        """Remember insertion order only where physical and deferred additions mix."""
        if next(self.model.fields(owner), None) is not None:
            if undo is not None:
                if owner in self._prefixes:
                    undo.callback(self._prefixes.__setitem__, owner, self._prefixes[owner])
                else:
                    undo.callback(self._prefixes.pop, owner, None)
            self._prefixes[owner] = tuple(self.attributes(owner))

    def discard(self) -> None:
        self._prefixes.clear()
        self.invalidate()

    def retire(self, owner: CDXMLElement, undo: ExitStack) -> None:
        """A rollback restores the spelling order for this component only."""
        if owner in self._prefixes:
            undo.callback(self._prefixes.__setitem__, owner, self._prefixes.pop(owner))

    def invalidate(self) -> None:
        self._cached = None
        self._unchanged = False

    def preserve(self, undo: ExitStack) -> None:
        """A private copy can be restored until an independent editor takes ownership."""
        undo.callback(self._restore, self._cached, self._unchanged)

    def _restore(self, cached: ProjectedTree | None, unchanged: bool) -> None:
        self._cached = None if cached is not None and cached.transferred else cached
        self._unchanged = unchanged

    def attribute(self, value: Placement) -> AttributeEdit:
        field = value.field
        element = unwrap(field.owner)
        key, prop = field_for(element, field.property_id)
        previous, spelling = read_property_attribute(element, prop, key)
        target = field.value.encode() if isinstance(field.value, MarkerValue) else field.value
        encoded = self.encode(key, target)
        # A direct assignment requests the field codec's own spelling. For a
        # transformed control, retain untouched components and delimiters.
        if (
            value.inherited_spelling
            and previous
            and encoded
            and isinstance(field, ComponentCoordinate)
        ):
            if field.role is Role.DIMENSION:
                # An undone gesture may leave a scalar projection equal to its
                # input. Keep its author's exact spelling, just as for points.
                if self.logical_inputs:
                    with suppress(CodecError):
                        if target == decode_property_value(key, previous):
                            encoded = previous
            elif field.role is not Role.MODE:
                encoded = merge_coordinates(previous, encoded, logical=self.logical_inputs)
        name = spelling or prop.xml_name
        following: tuple[str, ...] = ()
        prefix = self._prefixes.get(field.owner)
        if prefix and name in prefix and name not in element.keys():
            earlier = prefix[: prefix.index(name)]
            following = tuple(k for k in element.keys() if k not in earlier)
        return AttributeEdit(element, key, name, encoded, following)

    def edits(self, owner: CDXMLElement | None = None) -> Iterator[AttributeEdit]:
        # A contact read can discover a derived reference before an earlier
        # control on its stationary peer has been observed. Newly added links
        # follow the component controls regardless of that read order. Applying
        # an edit to an existing XML attribute still preserves its original slot.
        links: list[AttributeEdit] = []
        for value in self.model.fields(owner):
            edit = self.attribute(value)
            if PROPERTY_METADATA[edit.property_id].reference_target is not None:
                links.append(edit)
            else:
                yield edit
        yield from links

    def attributes(
        self, item: CDXMLElement, *, pending: tuple[Assignment, ...] = ()
    ) -> dict[str, str]:
        result = dict(unwrap(item).attrib)
        edits = self.edits(item)
        if pending:
            # A fixed attribute can be inspected before publication. An
            # overwrite keeps the original insertion position, even after a clear.
            current = {edit.property_id: edit for edit in edits}
            for command in pending:
                current[command.property_id] = self.attribute(
                    Placement(command, Source.AUTHORED, False)
                )
            edits = iter(current.values())
        for edit in edits:
            edit.apply(result)
        return result

    def pin(self) -> Callable[[CDXMLProjection, Rebind], None]:
        """A held drawing needs its rules and spelling order, never a placement cache."""
        scene = self.model.scene.pin()
        prefixes = self._prefixes.pin()
        logical_inputs = self.logical_inputs

        def restore(other: CDXMLProjection, match: Rebind) -> None:
            other.logical_inputs = logical_inputs
            scene(other.model.scene, match)
            for owner, prefix in prefixes().items():
                other._prefixes[match(owner)] = prefix

        return restore

    def take(self, tree: etree.ElementTree) -> etree.ElementTree | None:
        """Transfer an isolated output to an editable branch, never the live source.

        A projection is already a private copy. Drop its cached reference before
        handing over ownership, so later edits on either branch stay independent.
        """
        if (output := self.project(tree)) is None:
            return None
        self._cached = None
        output.transferred = True
        return output.tree

    def project(self, tree: etree.ElementTree) -> ProjectedTree | None:
        if not self.model.edited or self._unchanged:
            return None
        if self._cached is None:
            edits = (edit for edit in self.edits() if edit.changes_source())
            first = next(edits, None)
            if first is None:
                self._unchanged = True
                return None
            self._cached = ProjectedTree(tree, chain((first,), edits))
        return self._cached
