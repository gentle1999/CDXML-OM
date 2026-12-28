"""Reject duplicate keys before decoding canonical YAML records."""

from __future__ import annotations

from collections.abc import Hashable
from pathlib import Path
from typing import cast

import yaml

from tools.schema_compiler.errors import SchemaError, SchemaIssue

YamlMapping = dict[str, object]


def issue(code: str, message: str, location: str) -> SchemaError:
    return SchemaError((SchemaIssue(code, message, location),))


class _UniqueKeySafeLoader(yaml.SafeLoader):
    """Safe YAML loader that rejects silent last-key-wins overwrites."""


def _construct_unique_mapping(
    loader: _UniqueKeySafeLoader,
    node: yaml.MappingNode,
) -> dict[Hashable, object]:
    loader.flatten_mapping(node)
    mapping: dict[Hashable, object] = {}
    for key_node, value_node in node.value:
        raw_key = cast(
            object,
            loader.construct_object(key_node, deep=True),  # pyright: ignore[reportUnknownMemberType]
        )
        if not isinstance(raw_key, Hashable):
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                "found an unhashable mapping key",
                key_node.start_mark,
            )
        if raw_key in mapping:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"found duplicate key {raw_key!r}",
                key_node.start_mark,
            )
        value = cast(
            object,
            loader.construct_object(value_node, deep=True),  # pyright: ignore[reportUnknownMemberType]
        )
        mapping[raw_key] = value
    return mapping


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def mapping(value: object, location: str) -> YamlMapping:
    if not isinstance(value, dict):
        raise issue("SCHEMA_SHAPE", "expected a YAML mapping", location)
    result: YamlMapping = {}
    raw_mapping = cast(dict[object, object], value)
    for key, child in raw_mapping.items():
        if not isinstance(key, str):
            raise issue("SCHEMA_SHAPE", "mapping keys must be text", location)
        result[key] = child
    return result


def read_list(value: object, location: str) -> list[object]:
    if not isinstance(value, list):
        raise issue("SCHEMA_SHAPE", "expected a YAML list", location)
    return cast(list[object], value)


def read_yaml(path: Path) -> YamlMapping:
    try:
        value: object = yaml.load(
            path.read_text(encoding="utf-8"),
            Loader=_UniqueKeySafeLoader,
        )
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise issue("SCHEMA_INPUT", str(exc), str(path)) from exc
    return mapping(value, str(path))
