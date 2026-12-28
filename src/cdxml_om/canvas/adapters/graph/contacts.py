"""Calculate local contact changes and project the affected ordered rows."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from functools import partial

from cdxml_om._generated.models import Bond, Node
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.structure.crossings import initialize, ordered_crossings, same_shape

from ...coordinates import ORIGIN, Point, Space
from ...drawing import EnergyProfile, Level, Page, Surface
from ...parts import CrossingRows, Member, Target
from ...structure import Atom
from ...structure import Bond as Connection
from ..context import Projection
from .values import explicit


def _rows(ctx: Projection, native: Bond) -> CrossingRows | None:
    owner = ctx.logical.get(native)
    if owner is None:
        return None
    page = owner.start.sheet if isinstance(owner, Connection) else owner.sheet
    return page.crossings if isinstance(page, Page) else None


def _positions(
    ctx: Projection, node: Node, driver: Atom | Level, frame: Space
) -> tuple[Point, Point]:
    """Current and initial endpoint positions below their common frame."""
    changes = driver.units.__cdxml_changes__
    point = original = ORIGIN
    if isinstance(driver, Level) and ctx.rails[driver].middle is not node:
        index = int(ctx.rails[driver].end is node)
        point = driver.local_ends()[index]
        original = driver.local_ends(original=True)[index]
    parent: Space | None = driver
    while parent is not None and parent is not frame:
        pose = parent.local
        point = pose.apply(point)
        original = (changes.reference_pose(parent) or pose).apply(original)
        parent = parent.parent
    return point, original


def _imported(edge: Target) -> bool:
    owner = edge.owner
    if isinstance(owner, (Connection, Level)):
        return owner.spec is not None
    if isinstance(owner, EnergyProfile) and edge.address and edge.address.role is Member.SEGMENT:
        return owner.original_segment(edge.address.ordinal)
    return False


def crossing_directions(ctx: Projection, first: Bond, second: Bond) -> tuple[bool, bool] | None:
    """Keep authored slots while all four controls remain in their original geometry."""
    left, right = ctx.target(first), ctx.target(second)
    if left is None or right is None or not _imported(left) or not _imported(right):
        return None
    drivers: list[tuple[Node, Atom | Level]] = []
    for endpoint in (first.begin, first.end, second.begin, second.end):
        driver = ctx.logical.get(endpoint)
        if not isinstance(driver, (Atom, Level)):
            return None
        drivers.append((endpoint, driver))
    first_driver = drivers[0][1]
    shared = first_driver.parent
    if shared is None or any(driver.parent is not shared for _, driver in drivers):
        shared = Surface.common(first_driver, *(driver for _, driver in drivers[1:]))
    if not same_shape(_positions(ctx, node, value, shared) for node, value in drivers):
        return None
    rows = _rows(ctx, first)
    return rows.directions(left, right) if rows else None


def initialize_contacts(ctx: Projection, bonds: Sequence[Bond]) -> None:
    """Only resolve peers in this fragment. External contacts bind after all fragments exist."""
    if not bonds:
        return
    original = _rows(ctx, bonds[0])
    directions = partial(crossing_directions, ctx)
    if original is None or not original.rows:
        initialize(bonds, authored=directions)
        return
    local = {key: bond for bond in bonds if (key := ctx.target(bond)) is not None}

    def peers(bond: Bond) -> Iterator[Bond]:
        if edge := ctx.target(bond):
            for peer in original.peers(edge):
                if other := local.get(peer):
                    yield other

    initialize(bonds, authored=directions, peers=peers)


def crossing_peers(ctx: Projection, native: Bond) -> Iterator[Bond]:
    if (edge := ctx.target(native)) and (rows := _rows(ctx, native)):
        for peer in rows.peers(edge):
            if isinstance(other := ctx.resolve(peer), Bond):
                yield other


def _targets(ctx: Projection, slots: tuple[Target, ...]) -> tuple[CDXMLElement, ...]:
    row: list[CDXMLElement] = []
    for target in slots:
        value = ctx.resolve(target)
        if value is None:
            raise ValueError("unbound contact target")
        row.append(value)
    return tuple(row)


def crossing_slots(ctx: Projection, native: Bond) -> tuple[CDXMLElement, ...] | None:
    if (edge := ctx.target(native)) and (rows := _rows(ctx, native)):
        if (slots := rows.rows.get(edge)) is not None:
            return _targets(ctx, slots)
    return None


def _local_pair(first: Bond, second: CDXMLElement, key: Target, peer: Target) -> bool:
    """Only edges in the same drawing can replace an explicit directional hint."""
    return (
        isinstance(second, Bond)
        and first is not second
        and first.parent is second.parent
        and _imported(key)
        and _imported(peer)
    )


def restore_contacts(ctx: Projection, page: Page) -> None:
    """Restore ordering around the contacts already computed by each new graph.

    Local contacts have been calculated from the final poses. Edges spanning
    several fragments are queued separately when their endpoints bind.
    """
    for key, slots in page.crossings.rows.items():
        bond = ctx.resolve(key)
        assert isinstance(bond, Bond)
        peers = _targets(ctx, slots)
        external = tuple(
            peer
            for peer, slot in zip(peers, slots, strict=True)
            if not _local_pair(bond, peer, key, slot)
        )
        current = explicit(bond, Bond.crossing_bonds)
        ordered = ordered_crossings((*external, *(current or ())), peers)
        if current != ordered:
            bond.crossing_bonds = ordered
