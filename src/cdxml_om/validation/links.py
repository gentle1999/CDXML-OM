"""Resolve deferred references against a fresh snapshot of the retained tree."""

from __future__ import annotations

from typing import cast

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA, PROPERTY_METADATA
from cdxml_om._generated._metadata.types import ObjectMetadata, PropertyMetadata
from cdxml_om.core.errors import ResourceResolutionError
from cdxml_om.core.schema.annotations import CONTENT, annotation_link, annotation_target
from cdxml_om.core.schema.bindings import (
    ID_PROPERTY,
    RESOURCE_LINKS,
    SPEC_ID_BY_XML_TAG,
    spec_for,
)
from cdxml_om.core.schema.resources import resolve_resource

from .diagnostics import Diagnostics

_TABLE_TYPES = frozenset(link.scope for link in RESOURCE_LINKS.values())


class _Tables:
    """Record resource rows during the same traversal that checks their fields."""

    def __init__(self, root: etree.Element) -> None:
        self._root = root
        self._rows: dict[tuple[etree.Element, str], list[etree.Element]] = {}

    def observe(self, element: etree.Element, spec: str) -> None:
        if spec in _TABLE_TYPES or spec in RESOURCE_LINKS:
            parent = element.getparent()
            if parent is not None:
                self._rows.setdefault((parent, spec), []).append(element)

    def root_children(self, object_type: str) -> list[etree.Element]:
        return self.members(self._root, object_type)

    def members(self, parent: etree.Element, object_type: str) -> list[etree.Element]:
        return self._rows.get((parent, object_type), [])


class ValidationLinks:
    """Accumulate IDs and links in one pass, including forward references."""

    def __init__(self, root: etree.Element, out: Diagnostics) -> None:
        self.out = out
        self.tables = _Tables(root)
        self.ids: dict[int, list[etree.Element]] = {}
        self.local_ids: dict[tuple[etree.Element, int], list[etree.Element]] = {}
        self.links: list[tuple[etree.Element, str, object]] = []

    def observe(
        self,
        element: etree.Element,
        metadata: ObjectMetadata,
        prop_id: str,
        prop: PropertyMetadata,
        decoded: object,
    ) -> None:
        if prop_id == CONTENT and (target := annotation_target(element)) is not None:
            self.links.append((element, prop_id, target))
        elif prop.resource_reference is not None or (
            prop.reference_target is not None and decoded is not None
        ):
            self.links.append((element, prop_id, decoded))
        if prop.name == "id" and type(decoded) is int:
            if metadata.id_scope == "document":
                self.ids.setdefault(decoded, []).append(element)
            elif metadata.id_scope == "local":
                parent = element.getparent()
                if parent is not None:
                    self.local_ids.setdefault((parent, decoded), []).append(element)

    def check(self) -> None:
        self._duplicates()
        for element, key, value in self.links:
            if PROPERTY_METADATA[key].resource_reference is not None:
                self._resource(element, key, value)
            else:
                self._references(element, key, value)

    def _duplicates(self) -> None:
        for numeric_id, matching_objects in self.ids.items():
            if len(matching_objects) > 1:
                for element in matching_objects:
                    self.out.add(
                        "duplicate-id",
                        f"document-scoped object ID {numeric_id} "
                        f"occurs {len(matching_objects)} times",
                        element,
                        "common.id",
                    )

        for (scope_element, local_id), matching_local_ids in self.local_ids.items():
            if len(matching_local_ids) > 1:
                scope_name = (
                    scope_element.tag if isinstance(scope_element.tag, str) else "unknown table"
                )
                for element in matching_local_ids:
                    property_id = ID_PROPERTY[spec_for(element)]
                    self.out.add(
                        "duplicate-local-id",
                        f"local ID {local_id} occurs {len(matching_local_ids)} times "
                        f"in {scope_name!r}",
                        element,
                        property_id,
                        category="resources",
                    )

    def _local_rows(self, table: etree.Element, value: int) -> list[etree.Element]:
        return self.local_ids.get((table, value), [])

    def _resource(self, element: etree.Element, property_id: str, value: object) -> None:
        try:
            resolve_resource(
                self.tables,
                element,
                property_id,
                PROPERTY_METADATA[property_id],
                decoded=value,
                local_rows=self._local_rows,
            )
        except ResourceResolutionError as exc:
            code = {
                "ambiguous": "ambiguous-resource-reference",
                "invalid": "invalid-resource-reference",
            }.get(exc.reason, "dangling-resource-reference")
            self.out.add(code, str(exc), element, property_id, category="resources")

    def _references(self, element: etree.Element, property_id: str, target_ids: object) -> None:
        prop = PROPERTY_METADATA[property_id]
        if property_id == CONTENT and (link := annotation_link(element)) is not None:
            allowed: frozenset[str] | None = link.targets
        elif prop.reference_target is None:
            return
        else:
            allowed = None if prop.reference_target == "*" else frozenset((prop.reference_target,))
        values: tuple[object, ...] = (
            cast(tuple[object, ...], target_ids) if isinstance(target_ids, tuple) else (target_ids,)
        )
        for target_id in values:
            if not isinstance(target_id, int) or isinstance(target_id, bool):
                continue
            if target_id == prop.reference_null_sentinel:
                continue
            target_matches = self.ids.get(target_id, [])
            if not target_matches:
                self.out.add(
                    "dangling-reference",
                    f"{property_id} refers to missing object ID {target_id}",
                    element,
                    property_id,
                )
            elif len(target_matches) > 1:
                self.out.add(
                    "ambiguous-reference",
                    f"{property_id} refers to ambiguous object ID {target_id}",
                    element,
                    property_id,
                )
            else:
                actual_tag = target_matches[0].tag
                if not isinstance(actual_tag, str):
                    continue
                actual_spec_id = SPEC_ID_BY_XML_TAG[actual_tag]
                if allowed is not None and actual_spec_id not in allowed:
                    actual_name = OBJECT_METADATA[actual_spec_id].python_name
                    expected_name = (
                        OBJECT_METADATA[next(iter(allowed))].python_name
                        if len(allowed) == 1
                        else "a movable drawing object"
                    )
                    self.out.add(
                        "wrong-reference-target",
                        f"{property_id} targets {actual_name}, expected {expected_name}",
                        element,
                        property_id,
                    )
