"""Allocate a new set of component objects and resolve links inside a page."""

from __future__ import annotations

from typing import NamedTuple

from cdxml_om._generated._metadata import OBJECT_METADATA, PROPERTY_METADATA
from cdxml_om._generated.models import Page
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates.bindings import CELL, binding_on

from ...coordinates import ORIGIN, Point
from ...parts import Association, Links, Part, PartKey, Target
from ..context import Projection
from ..dependencies import COMPONENT_IDS
from .members import Addresses
from .values import physical


def create_body(
    ctx: Projection,
    parent: CDXMLElement,
    part: Part,
    origin: Point,
    *,
    required: dict[str, CDXMLElement] | None = None,
) -> CDXMLElement:
    """Create one record, using the generated codecs and a fresh document identity."""
    children = OBJECT_METADATA[COMPONENT_IDS[type(parent)]].children
    route = next((entry for entry in children if entry.object_type == part.kind), None)
    if route is None:
        raise ValueError(f"{part.kind} is not allowed in {type(parent).__name__}")
    kind = OBJECT_BY_SPEC_ID[part.kind]
    values: dict[str, object] = dict(required or {})
    for key, value in part.fields:
        if isinstance(value, (Target, Links)):
            continue
        binding = binding_on(kind, key)
        base = ORIGIN if kind is Page and binding is not CELL else origin
        values[PROPERTY_METADATA[key].name] = physical(ctx, value, base, binding)
    native: CDXMLElement = getattr(parent, route.collection_name).create(**values)
    return native


class _Request(NamedTuple):
    parent: CDXMLElement
    part: Part
    origin: Point


class Assembly:
    """Build the creation dependencies first, then project optional references."""

    def __init__(self, ctx: Projection) -> None:
        self.ctx = ctx
        self.keys: dict[PartKey, CDXMLElement] = {}
        self._addresses = Addresses(ctx)
        self.pending: list[_Request] = []
        self.links: list[tuple[CDXMLElement, str, Target | Links]] = []

    def _lookup(self, target: Target) -> CDXMLElement | None:
        if isinstance(target.owner, PartKey):
            return self.keys.get(target.owner)
        return self._addresses.resolve(target)

    def resolve(self, target: Target) -> CDXMLElement:
        if (native := self._lookup(target)) is None:
            raise ValueError("unbound reference in logical illustration")
        return native

    def add(self, native: CDXMLElement, part: Part, origin: Point) -> None:
        if part.identity:
            if part.identity in self.keys:
                raise ValueError("duplicate logical part key")
            self.keys[part.identity] = native
        for key, value in part.fields:
            if isinstance(value, (Target, Links)) and not PROPERTY_METADATA[key].required:
                self.links.append((native, PROPERTY_METADATA[key].name, value))
        base = ORIGIN if isinstance(native, Page) else origin
        for child in part.children:
            self._child(_Request(native, child, base))

    def _child(self, request: _Request) -> None:
        parent, part, origin = request
        required: dict[str, CDXMLElement] = {}
        for key, value in part.fields:
            if isinstance(value, Target) and PROPERTY_METADATA[key].required:
                if (native := self._lookup(value)) is None:
                    self.pending.append(request)
                    return
                required[PROPERTY_METADATA[key].name] = native
        member = create_body(self.ctx, parent, part, origin, required=required)
        self.add(member, part, origin)

    def finish(self, associations: tuple[Association, ...] = ()) -> None:
        while self.pending:
            before = len(self.keys)
            missing, self.pending = self.pending, []
            for row in missing:
                self._child(row)
            if self.pending and len(self.keys) == before:
                raise ValueError("unresolved required reference in logical illustration")
        for link in associations:
            self.links.append((self.resolve(link.source), link.field, link.value))
        for native, name, value in self.links:
            if isinstance(value, Target):
                setattr(native, name, self.resolve(value))
            else:
                setattr(native, name, tuple(self.resolve(t) if t else None for t in value.targets))
