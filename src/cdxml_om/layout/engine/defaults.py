"""Collect objects that inherit a document-wide text style or stroke."""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from cdxml_om._generated.models import (
    Arrow,
    CDXMLRoot,
    Curve,
    Graphic,
    Node,
    Text,
)
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.operations.context import Follower, GeometrySource
from cdxml_om.geometry.operations.controls import DEFAULT_CONSUMERS, Effect, controls_for
from cdxml_om.geometry.text.metrics import measure_text

from ..followers import follow_plate
from ..plan import Layout
from .reflow import Reflow, capture


def inherited_text(
    before: GeometrySource, items: Iterator[Text], implicit: Iterable[CDXMLElement] = ()
) -> Reflow | None:
    """Only remeasure saved labels whose effective metrics change with a default."""
    owners = list(items)
    affected: list[CDXMLElement] = [*owners, *implicit]
    if not affected:
        return None
    prior = {
        text: measure_text(text, style=before.style(text))
        for text in owners
        if before.coords.box(text) is not None
    }

    def update(layout: Layout) -> None:
        for text, old in prior.items():
            if (current := measure_text(text, style=layout.style(text))) != old:
                layout.remeasure(text, current, old)

    return capture(before, affected, update, local=False)


def defaults(before: GeometrySource, root: CDXMLRoot, effect: Effect) -> Reflow | None:
    owners = list(DEFAULT_CONSUMERS.members(root, effect))
    if effect & (Effect.MOLECULE | Effect.DRAWING):
        followers: list[Follower] = []
        for item in owners:
            if isinstance(item, (Arrow, Graphic, Curve)):
                if follower := controls_for(item).follow(before):
                    followers.append(follower)

        follow = follow_plate(root, before) if effect & Effect.PLATE else None

        def update(layout: Layout) -> None:
            if follow:
                follow(layout)
            for apply in followers:
                apply(layout)

        return capture(before, owners, update, local=False)
    if effect & (Effect.CAPTIONS | Effect.LABELS):
        return inherited_text(
            before,
            (item for item in owners if isinstance(item, Text)),
            (
                item
                for item in owners
                if not isinstance(item, Text)
                and (not isinstance(item, Node) or before.coords.anchor(item) is not None)
            ),
        )
    return None
