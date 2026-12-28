"""Find a legal insertion point for an ordered batch."""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import ExitStack
from functools import cache
from itertools import chain, repeat

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated._metadata.types import ObjectMetadata
from cdxml_om.core.content_model import ContentModel
from cdxml_om.core.errors import MutationError
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.schema.bindings import SPEC_ID_BY_MODEL, canonical_xml_tag, spec_id_for
from cdxml_om.core.schema.content import content_tokens

Position = tuple[int | None, frozenset[int] | None]


@cache
def _ranks(owner: str, order: tuple[type[CDXMLElement] | None, ...]) -> Mapping[str | None, int]:
    """Only freely repeated alternatives can be inserted out of arrival order."""

    def alternative(model: ContentModel) -> bool:
        return model.kind == "element" or (
            model.kind == "or"
            and all(child.occurrence == "once" and alternative(child) for child in model.children)
        )

    model = OBJECT_METADATA[owner].content_model
    if model is None or model.occurrence != "mult" or not alternative(model):
        raise TypeError(f"{owner} requires a fixed content order")
    ranks = {SPEC_ID_BY_MODEL[kind] if kind else None: i for i, kind in enumerate(order)}
    if None not in ranks or len(ranks) != len(order):
        raise TypeError("an insertion order needs distinct kinds and one default position")
    return ranks


class MemberOrder:
    """First inserted sibling of each member kind in one projection transaction.

    Only new children participate. A prior snapshot, an imported sibling or a
    native collection edit never changes the position of an existing member.
    """

    def __init__(
        self, ranks: Mapping[type[CDXMLElement], tuple[type[CDXMLElement] | None, ...]]
    ) -> None:
        self._ranks = {
            SPEC_ID_BY_MODEL[parent]: _ranks(SPEC_ID_BY_MODEL[parent], kinds)
            for parent, kinds in ranks.items()
        }
        self._first: dict[tuple[etree.Element, int], etree.Element] = {}
        self.suffix: tuple[etree.Element, str, int] | None = None

    def batches(
        self, parent: etree.Element, kind: str, children: list[etree.Element], undo: ExitStack
    ) -> tuple[tuple[list[etree.Element], etree.Element | None], ...]:
        """Split an insertion only if a previous flush separates the two roles."""
        parent_id = spec_id_for(parent)
        if parent_id is None or not (ranks := self._ranks.get(parent_id)):
            return ((children, None),)
        # Each kind can have a trailing role. The default type order remains
        # unchanged when two roles share the same collection and XML tag.
        limit = 2 * len(ranks)
        rank = 2 * ranks.get(kind, ranks[None])
        split = len(children)
        if self.suffix and self.suffix[:2] == (parent, kind):
            split -= self.suffix[2]
            if not 0 <= split < len(children):
                raise MutationError("invalid trailing member count")
        if not split:
            anchor = self._following(parent, rank + 1, limit, children[0], undo)
            return ((children, anchor),)
        before = self._following(parent, rank, limit, children[0], undo)
        if split < len(children):
            after = self._following(parent, rank + 1, limit, children[split], undo)
            if before is not after:
                return ((children[:split], before), (children[split:], after))
        return ((children, before),)

    def _following(
        self, parent: etree.Element, rank: int, limit: int, child: etree.Element, undo: ExitStack
    ) -> etree.Element | None:
        """Find the first higher-ranked member born in this transaction."""
        if rank:
            key = (parent, rank)
            previous = self._first.get(key)
            if previous is None or previous.getparent() is not parent:
                if previous is None:
                    undo.callback(self._first.pop, key, None)
                else:
                    undo.callback(self._first.__setitem__, key, previous)
                self._first[key] = child
        for later in range(rank + 1, limit):
            anchor = self._first.get((parent, later))
            if anchor is not None and anchor.getparent() is parent:
                return anchor
        return None


def insertion_index(
    parent: etree.Element,
    owner: ObjectMetadata,
    child: ObjectMetadata,
    count: int,
    previous: frozenset[int] | None,
) -> Position:
    model = owner.content_model
    if model is not None:
        if previous is not None:
            after = model.accepting_states(repeat(child.xml_tag, count), previous)
            if after is not None:
                return None, after
        content = content_tokens(parent, model)
        after = model.accepting_states(chain(content.tokens, repeat(child.xml_tag, count)))
        if after is not None:
            return None, after
        gap = model.choose_insertion_gap(content.tokens, child.xml_tag, count=count)
        if gap is None:
            raise MutationError(
                f"{child.python_name} cannot be inserted without violating "
                f"{owner.python_name}'s DTD content model"
            )
        index = content.insertion_index(parent, gap)
        if index is None:
            raise MutationError(
                f"the legal {child.python_name} content-model gap falls inside "
                "retained text and cannot be represented without rewriting XML"
            )
        return index, None

    if parent.tag == "CDXML":
        # Developer schemas without a recursive model still declare root order.
        order = {
            OBJECT_METADATA[item.object_type].xml_tag: i for i, item in enumerate(owner.children)
        }
        for i, existing in enumerate(parent):
            if isinstance(existing.tag, str):
                rank = order.get(canonical_xml_tag(existing.tag))
                if rank is not None and rank > order[child.xml_tag]:
                    return i, None
    return None, None
