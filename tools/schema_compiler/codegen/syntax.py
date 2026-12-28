"""Small Python source fragments shared by the package renderers."""

from __future__ import annotations

import keyword
import re
from collections.abc import Iterable

from tools.schema_compiler.ir import Scalar

MAPPING_IMPORTS = """\
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final
"""


def module_component(value: str) -> str:
    """Normalize a schema name for a semantic generated-module filename."""
    snake = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", value)
    snake = re.sub(r"([A-Z])([A-Z][a-z])", r"\1_\2", snake)
    component = re.sub(r"[^A-Za-z0-9_]+", "_", snake).strip("_").lower()
    if not component or component[0].isdigit():
        component = f"schema_{component}"
    if keyword.iskeyword(component) or component == "__init__":
        component = f"{component}_module"
    return component


def _string_literal(value: str) -> str:
    """Prefer spaces and path boundaries so citation text stays searchable."""
    width = 64
    if len(value) <= width:
        return repr(value)

    chunks: list[str] = []
    start = 0
    while len(value) - start > width:
        stop = start + width
        boundary = max(value.rfind(" ", start, stop), value.rfind("/", start, stop))
        if boundary != -1:
            stop = boundary + 1
        chunks.append(repr(value[start:stop]))
        start = stop
    chunks.append(repr(value[start:]))
    return "(\n" + "\n".join(chunks) + "\n)"


def literal(value: Scalar | tuple[str, ...]) -> str:
    """Quote schema data separately from generated Python expressions."""
    return _string_literal(value) if isinstance(value, str) else repr(value)


def call(name: str, /, **arguments: str) -> str:
    """Render keyword arguments that are already Python source expressions."""
    fields = "\n".join(f"    {key}={value}," for key, value in arguments.items())
    return f"{name}(\n{fields}\n)"


def tuple_expr(items: Iterable[str]) -> str:
    return "(" + "".join(f"{item},\n" for item in items) + ")"


def mapping_expr(entries: Iterable[str]) -> str:
    return "MappingProxyType({" + "".join(f"{entry},\n" for entry in entries) + "})"


def typed_mapping(name: str, value_type: str, entries: Iterable[str]) -> str:
    return f"{name}: Final[Mapping[str, {value_type}]] = {mapping_expr(entries)}"
