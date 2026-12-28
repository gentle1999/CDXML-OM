"""Reference each part by its owner's logical ordering, independent of document IDs."""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from cdxml_om._generated.models import Fragment, Group, Node
from cdxml_om.core.models import CDXMLElement

from ...drawing import EquilibriumArrow
from ...parts import Address, Member, PartKey, Target
from ...structure import Molecule
from ..context import Handle, Projection


def _parts(
    role: Member, components: Iterable[CDXMLElement]
) -> Iterator[tuple[Address, CDXMLElement]]:
    for index, native in enumerate(components):
        yield Address(role, index), native


def members(ctx: Projection, owner: Handle) -> Iterator[tuple[Address, CDXMLElement]]:
    native = ctx.objects[owner]
    if isinstance(owner, EquilibriumArrow):
        group = native.parent
        if isinstance(group, Group) and ctx.logical.get(group) is owner:
            yield Address(Member.GROUP, 0), group
        yield from _parts(Member.CAPTION, ctx.captions[owner])
    elif isinstance(native, Node):
        yield from _parts(Member.CAPTION, native.texts)
    elif isinstance(native, Fragment) and isinstance(owner, Molecule):
        # Unplaced sites are bound as members. Their variable text collections
        # are indexed at capture and at assembly, after all labels exist.
        vertices = (node for node in native.nodes if ctx.logical.get(node) is owner)
        yield from _parts(Member.CAPTION, (t for node in vertices for t in node.texts))


class Addresses:
    """Resolve primary and member identities within a single projection pass."""

    def __init__(self, ctx: Projection) -> None:
        self._ctx = ctx
        self._targets: dict[Handle, dict[CDXMLElement, Target]] = {}
        self._parts: dict[Handle, dict[Address, CDXMLElement]] = {}

    def target(self, native: CDXMLElement) -> Target | None:
        if target := self._ctx.target(native):
            return target
        owner = self._ctx.logical.get(native)
        if owner is None:
            return None
        if owner not in self._targets:
            self._targets[owner] = {
                child: Target(owner, address) for address, child in members(self._ctx, owner)
            }
        return self._targets[owner].get(native)

    def resolve(self, target: Target) -> CDXMLElement | None:
        if isinstance(target.owner, PartKey):
            return None
        if native := self._ctx.resolve(target):
            return native
        owner = target.owner
        if target.address is None or owner not in self._ctx.objects:
            return None
        if owner not in self._parts:
            self._parts[owner] = dict(members(self._ctx, owner))
        return self._parts[owner].get(target.address)
