"""Recover typed component trees and their reference identities in two passes."""

from __future__ import annotations

from collections.abc import Iterable
from typing import cast

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated._metadata.types import PropertyMetadata
from cdxml_om._generated.models import AltGroup, Annotation, Arrow, Bond, Fragment, Node, Page, Text
from cdxml_om.core.errors import CodecError, ReferenceResolutionError
from cdxml_om.core.markers import Hint
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates.bindings import CELL, binding_for

from ...coordinates import ORIGIN, Point, Space
from ...drawing import Page as LogicalPage
from ...parts import Association, Links, Parameter, Part, PartKey, Target
from ..appearance import resource
from ..context import Projection
from ..dependencies import COMPONENT_IDS
from .members import Addresses
from .values import local

# Resolve ordered rows through the same member addresses as composite drawings.
_SHARED = (
    Arrow.arrow_source.property_id,
    Arrow.arrow_target.property_id,
    Page.splitter_positions.property_id,
    Fragment.connection_order.property_id,
    Node.attachments.property_id,
    Node.bond_ordering.property_id,
    Bond.bond_circular_ordering.property_id,
    Bond.crossing_bonds.property_id,
    Node.alt_group_id.property_id,
    Text.superseded_by.property_id,
)


class Capture:
    """Resolve identities before reading collections with forward or cyclic links."""

    def __init__(self, ctx: Projection, roots: Iterable[CDXMLElement]) -> None:
        self.ctx = ctx
        self.keys: dict[CDXMLElement, PartKey] = {}
        self._addresses = Addresses(ctx)
        pending = list(roots)
        while pending:
            item = pending.pop()
            owner = ctx.logical.get(item)
            if owner is None or ctx.objects[owner] is not item:
                self.keys[item] = PartKey()
            pending.extend(item.iter_children())

    def target(self, value: object) -> Target | None:
        if not isinstance(value, CDXMLElement):
            return None
        if identity := self.keys.get(value):
            return Target(identity)
        return self._addresses.target(value)

    def _read(
        self, owner: CDXMLElement, origin: Point, key: str, prop: PropertyMetadata
    ) -> Parameter | None:
        value = owner.document.__cdxml_field__(owner, key)
        if prop.reference_target:
            if prop.reference_many and isinstance(value, tuple):
                refs = cast(tuple[object, ...], value)
                targets = tuple(self.target(ref) for ref in refs)
                # Keep null slots only where the schema assigns them a meaning.
                if all(
                    t is not None or (ref is None and prop.reference_null_sentinel is not None)
                    for ref, t in zip(refs, targets, strict=True)
                ):
                    return Links(targets)
                return None
            return self.target(value)
        if prop.resource_reference and isinstance(value, int):
            return resource(owner.document, prop.resource_reference.target, value)
        binding = binding_for(owner, key)
        if isinstance(owner, Page) and binding is not CELL:
            origin = ORIGIN
        return local(value, origin, prop.name, binding)

    def associations(self, native: CDXMLElement) -> Iterable[Association]:
        if native in self.keys or (kind := COMPONENT_IDS.get(type(native))) is None:
            return
        props = OBJECT_METADATA[kind].properties
        for key in _SHARED:
            prop = props.get(key)
            if prop is None or not native.is_explicit(getattr(type(native), prop.name)):
                continue
            try:
                links = self._read(native, ORIGIN, key, prop)
            except (CodecError, ReferenceResolutionError):
                continue
            if not isinstance(links, (Target, Links)) or not (source := self.target(native)):
                continue
            if key == Bond.crossing_bonds.property_id and isinstance(links, Links):
                owner = self.ctx.logical[native]
                page = owner.sheet if isinstance(owner, Space) else owner.start.sheet
                slots = tuple(item for item in links.targets if item is not None)
                if isinstance(page, LogicalPage) and all(
                    self.ctx.resolve(t) is not None for t in slots
                ):
                    page.crossings.record(source, slots)
                    continue
            yield Association(source, prop.name, links)

    def decode(self, native: CDXMLElement, origin: Point) -> Part | None:
        """Keep typed facts including explicit defaults, never XML spellings."""
        kind: str | None = COMPONENT_IDS.get(type(native))
        if kind is None:
            return None
        if isinstance(native, Annotation) and native.keyword in tuple(Hint):
            return None
        fields: list[tuple[str, Parameter]] = []
        for key, prop in OBJECT_METADATA[kind].properties.items():
            if prop.name == "id" or not native.is_explicit(getattr(type(native), prop.name)):
                continue
            try:
                value = self._read(native, origin, key, prop)
            except (CodecError, ReferenceResolutionError):
                value = None
            if value is not None:
                fields.append((key, value))
            elif prop.required:
                return None
        base = ORIGIN if isinstance(native, Page) else origin
        children = tuple(
            part for child in native.iter_children() if (part := self.decode(child, base))
        )
        # An unrecognized vendor bracket can be the only allowed child. A
        # source-only extension must not become an invalid empty alternative.
        if isinstance(native, AltGroup) and not children:
            return None
        return Part(kind, tuple(fields), children, self.keys.get(native))
