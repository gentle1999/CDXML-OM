"""Preflight a persistent CDXML group without cloning any member or changing IDs."""

from __future__ import annotations

from collections.abc import Sequence

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated.models import Annotation, Group, Page
from cdxml_om.core.editing.transaction import protect_removal
from cdxml_om.core.errors import MutationError
from cdxml_om.core.markers import Hint
from cdxml_om.core.models import CDXMLElement, unwrap
from cdxml_om.core.registry import ObjectRegistry
from cdxml_om.core.schema.bindings import spec_id_for
from cdxml_om.geometry.operations.markers import companions, rows


def _check(parent: Page | Group, children: Sequence[etree.Element]) -> None:
    """Both page and group models accept an ordered choice of drawing components."""
    metadata = OBJECT_METADATA[parent.__spec_id__]
    allowed = {c.object_type for c in metadata.children}
    for child in children:
        kind = spec_id_for(child)
        if kind is not None and kind not in allowed:
            raise MutationError(f"{kind} is not allowed inside {metadata.python_name}")


def _ordered(parent: Page | Group, members: Sequence[etree.Element]) -> None:
    model = OBJECT_METADATA[parent.__spec_id__].content_model
    if model is not None:
        known = [OBJECT_METADATA[key].xml_tag for m in members if (key := spec_id_for(m))]
        if not model.accepts(known):
            raise MutationError(f"invalid content order for {type(parent).__name__}")


def group_members(
    objects: ObjectRegistry, items: Sequence[CDXMLElement], group: Group
) -> tuple[Page | Group, list[etree.Element]]:
    if not items:
        raise MutationError("group requires at least one component")
    for item in items:
        objects.require_current(item, "group member")
        if isinstance(item, Annotation) and item.keyword == Hint.AXES:
            raise MutationError("a local frame belongs to its container")
    parent = items[0].parent
    if not isinstance(parent, (Page, Group)) or any(item.parent is not parent for item in items):
        raise MutationError("group members must have the same Page or Group parent")
    selected = {unwrap(item) for item in items}
    if len(selected) != len(items):
        raise MutationError("duplicate group member")
    selected.update(unwrap(caption) for caption in companions(items))
    children = [node for node in unwrap(parent) if node in selected]
    _check(group, children)
    _ordered(group, children)
    _ordered(
        parent,
        [
            unwrap(group) if node is children[0] else node
            for node in unwrap(parent)
            if node is children[0] or node not in selected
        ],
    )
    return parent, children


def ungroup_members(
    objects: ObjectRegistry, group: CDXMLElement
) -> tuple[Page | Group, list[etree.Element], list[Annotation]]:
    if not isinstance(group, Group):
        raise MutationError("ungroup requires a Group")
    objects.require_current(group, "group")
    parent = group.parent
    if not isinstance(parent, (Page, Group)):
        raise MutationError("ungroup requires a Page or Group parent")
    node = unwrap(group)
    protect_removal(objects, node, keep_children=True)
    # The origin belongs to this group, including when its value is malformed
    # or duplicated. Every other annotation and opaque extension travels with
    # the promoted members in its original order.
    retired = rows(group, Hint.AXES)
    owned = {unwrap(row) for row in retired}
    children = [child for child in node if child not in owned]
    _check(parent, children)
    _ordered(
        parent,
        [item for child in unwrap(parent) for item in (children if child is node else [child])],
    )
    return parent, children, retired
