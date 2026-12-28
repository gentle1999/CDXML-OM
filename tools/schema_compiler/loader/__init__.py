"""Load the canonical YAML files into a YAML-independent schema."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from tools.schema_compiler.ir import Schema

from .objects import exception_spec, object_spec
from .properties import property_spec
from .records import Record
from .types import datatype_spec, enum_spec
from .yaml_input import issue, read_yaml

SCHEMA_VERSION = 2
SECTIONS = ("objects", "properties", "datatypes", "enums")


def read_canonical(canonical: Path) -> tuple[int, dict[str, Record]]:
    """Read one consistent set of canonical records without changing the source."""
    files = {
        name: Record(read_yaml(canonical / f"{name}.yaml"), f"{name}.yaml") for name in SECTIONS
    }
    versions = {file.integer("version") for file in files.values()}
    if len(versions) != 1:
        raise issue("SCHEMA_VERSION", "canonical file versions differ", "schema/canonical")

    return versions.pop(), files


def decode_schema(version: int, files: dict[str, Record]) -> Schema:
    """Convert records with normalized field names into immutable definitions."""

    def section(name: str) -> Iterator[Record]:
        source = "objects" if name == "exceptions" else name
        return files[source].rows(name, section=True)

    return Schema(
        version=version,
        objects=tuple(object_spec(row) for row in section("objects")),
        properties=tuple(property_spec(row) for row in section("properties")),
        datatypes=tuple(datatype_spec(row) for row in section("datatypes")),
        enums=tuple(enum_spec(row) for row in section("enums")),
        exceptions=tuple(exception_spec(row) for row in section("exceptions")),
    )


def load_schema(root: Path) -> Schema:
    """Read the current input format rooted at ``schema/canonical``."""
    version, files = read_canonical(root / "schema" / "canonical")
    if version != SCHEMA_VERSION:
        raise issue(
            "SCHEMA_VERSION", f"expected schema version {SCHEMA_VERSION}", "schema/canonical"
        )
    return decode_schema(version, files)


__all__ = ["SCHEMA_VERSION", "SECTIONS", "decode_schema", "load_schema", "read_canonical"]
