"""Keep canonical property identities and owner links consistent during merges."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Generator
from contextlib import contextmanager
from typing import cast

from tools.schema_importer.common import CANONICAL_ROOT
from tools.schema_importer.errors import ImporterError
from tools.schema_importer.promotion.records import (
    OVERRIDES_PATH,
    Pair,
    Row,
    merge_property_provenance,
    owners_of,
    tag_key,
)


def _existing_property_map(
    properties: list[Row],
    objects: list[Row],
) -> dict[Pair, Row]:
    object_tag_by_id = {
        cast(str, item["id"]): cast(str, item["xml_tag"])
        for item in objects
        if isinstance(item.get("id"), str) and isinstance(item.get("xml_tag"), str)
    }
    result: dict[Pair, Row] = {}
    for prop in properties:
        if prop.get("storage", "attribute") != "attribute":
            continue
        xml_name = prop.get("xml_name")
        if not isinstance(xml_name, str):
            continue
        for owner in owners_of(prop):
            result[(object_tag_by_id.get(owner, owner), xml_name)] = prop
    return result


def _property_signature(prop: Row) -> tuple[object, ...]:
    datatype = cast(str, prop.get("datatype", "string"))
    reference = prop.get("reference")
    many = bool(prop.get("reference_many", False))
    if prop.get("enum") is not None:
        codec = "enum"
    elif reference is not None:
        codec = "object_id_list" if many else "integer"
    else:
        codec = cast(
            str,
            prop.get(
                "codec",
                {
                    "string": "string",
                    "integer": "integer",
                    "object_id": "integer",
                    "local_id": "integer",
                    "float": "float",
                    "boolean": "bool",
                    "point_2d": "point_2d",
                    "point_3d": "point_3d",
                    "bounding_box": "bounding_box",
                }.get(datatype, datatype),
            ),
        )
    aliases_raw = prop.get("xml_aliases", [])
    aliases = tuple(cast(list[str], aliases_raw)) if isinstance(aliases_raw, list) else ()
    return (
        prop.get("name"),
        prop.get("xml_name"),
        datatype,
        codec,
        prop.get("cdx_id"),
        prop.get("cdx_constant"),
        bool(prop.get("required", False)),
        prop.get("default"),
        reference,
        many,
        prop.get("enum"),
        aliases,
        prop.get("reference_null_sentinel"),
        json.dumps(prop.get("resource_reference"), sort_keys=True),
        prop.get("storage", "attribute"),
        prop.get("status", "known"),
    )


def merge_property_owners(prop: Row, owners: list[str]) -> None:
    prop["owners"] = sorted(set(owners_of(prop)).union(owners))


class PropertyCatalog:
    """A single writer for the ordered rows, their signatures and XML bindings."""

    def __init__(self, properties: list[Row], objects: list[Row]):
        self.rows = list(properties)
        self._original = _existing_property_map(properties, objects)
        self.bindings: dict[Pair, Row] = {}
        self._by_id = {str(item["id"]): item for item in properties}
        self._canonical_ids = frozenset(self._by_id)
        self._by_signature: dict[tuple[object, ...], Row] = {}

    def shared_id(self, owners: list[str]) -> Row:
        common = self._by_id.get("common.id")
        if common is None:
            raise ImporterError(
                "FULL_SCHEMA_ID_POLICY",
                "canonical common.id property is missing",
                str(CANONICAL_ROOT),
            )
        merge_property_owners(common, owners)
        return common

    def existing(self, key: Pair) -> Row | None:
        return self._original.get(key)

    def bind(self, key: Pair, prop: Row) -> None:
        """Bind a reconciled canonical row, preferring it over a synthesized match."""
        old = self.bindings.get(key)
        if old is not None and old is not prop:
            raise ImporterError(
                "FULL_SCHEMA_PROPERTY_OWNER", f"duplicate binding for {key!r}", str(CANONICAL_ROOT)
            )
        signature = _property_signature(prop)
        previous = self._by_signature.get(signature)
        # A promotion can give two established fields the same value type.
        # Merge a synthesized match without retiring a published property ID.
        if (
            previous is not None
            and previous is not prop
            and previous["id"] not in self._canonical_ids
        ):
            self._merge(previous, prop)
        self._by_signature[signature] = prop
        self.bindings[key] = prop

    @contextmanager
    def revise(self, key: Pair, prop: Row) -> Generator[None, None, None]:
        """Drop the old signature before revising a multi-owner row or an XML alias."""
        signature = _property_signature(prop)
        if self._by_signature.get(signature) is prop:
            del self._by_signature[signature]
        yield
        self.bind(key, prop)

    def add(self, key: Pair, candidate: Row) -> None:
        owners = owners_of(candidate)
        signature = _property_signature(candidate)
        previous = self._by_signature.get(signature)
        if previous is not None:
            merge_property_owners(previous, owners)
            merge_property_provenance(previous, candidate.get("provenance", []))
            self.bindings[key] = previous
            return
        prop_id = cast(str, candidate["id"])
        if prop_id in self._by_id and prop_id.startswith("dtd."):
            prop_id += "." + hashlib.sha1(key[1].encode()).hexdigest()[:6]
            candidate["id"] = prop_id
        if prop_id in self._by_id:
            raise ImporterError(
                "FULL_SCHEMA_SDK_EXTRA"
                if prop_id.startswith("sdk.")
                else "FULL_SCHEMA_PROPERTY_OWNER",
                f"field identifier collision for {tag_key(*key)}",
                str(OVERRIDES_PATH),
            )
        self._by_id[prop_id] = candidate
        self.rows.append(candidate)
        self.bind(key, candidate)

    def _merge(self, source: Row, target: Row) -> None:
        merge_property_owners(target, owners_of(source))
        merge_property_provenance(target, source.get("provenance", []))
        for index in (self._original, self.bindings):
            for key, prop in index.items():
                if prop is source:
                    index[key] = target
        self.rows.remove(source)
        del self._by_id[cast(str, source["id"])]
