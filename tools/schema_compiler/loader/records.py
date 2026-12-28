"""Typed reads with the path of each canonical file, record or nested field."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import cast

from tools.schema_compiler.ir import Scalar, SourceRef
from tools.schema_compiler.sources import SOURCES

from .yaml_input import YamlMapping, issue, mapping, read_list


@dataclass(frozen=True, slots=True)
class Record:
    data: YamlMapping
    location: str

    def nested(self, key: str) -> Record | None:
        raw = self.data.get(key)
        if raw is None:
            return None
        location = f"{self.location}.{key}"
        return Record(mapping(raw, location), location)

    def rows(self, key: str, *, section: bool = False) -> Iterator[Record]:
        path = f"{self.location}{':' if section else '.'}{key}"
        for i, entry in enumerate(read_list(self.data.get(key, []), path)):
            here = f"{path}[{i}]"
            yield Record(mapping(entry, here), here)

    def text(self, key: str, default: str | None = None) -> str:
        value = self.data.get(key, default)
        if not isinstance(value, str):
            raise issue("SCHEMA_FIELD", f"{key!r} must be str", self.location)
        return value

    def optional_text(self, key: str) -> str | None:
        value = self.data.get(key)
        if value is not None and not isinstance(value, str):
            raise issue("SCHEMA_FIELD", f"{key!r} must be a string or null", self.location)
        return value

    def integer(self, key: str, default: int | None = None) -> int:
        value = self.data.get(key, default)
        if type(value) is not int:
            raise issue("SCHEMA_FIELD", f"{key!r} must be an integer", self.location)
        return value

    def optional_integer(self, key: str) -> int | None:
        value = self.data.get(key)
        if value is not None and type(value) is not int:
            raise issue("SCHEMA_FIELD", f"{key!r} must be an integer or null", self.location)
        return value

    def optional_number(self, key: str) -> int | float | None:
        value = self.data.get(key)
        if value is not None and type(value) not in {int, float}:
            raise issue("SCHEMA_FIELD", f"{key!r} must be a number or null", self.location)
        return cast(int | float | None, value)

    def flag(self, key: str) -> bool:
        value = self.data.get(key, False)
        if type(value) is not bool:
            raise issue("SCHEMA_FIELD", f"{key!r} must be a boolean", self.location)
        return value

    def scalar(self, key: str) -> Scalar:
        value = self.data.get(key)
        if value is not None and not isinstance(value, (str, int, float, bool)):
            raise issue("SCHEMA_FIELD", f"{key!r} must be a scalar", self.location)
        return value

    def strings(self, key: str) -> tuple[str, ...]:
        entries = read_list(self.data.get(key, []), f"{self.location}.{key}")
        if any(not isinstance(entry, str) for entry in entries):
            raise issue("SCHEMA_FIELD", f"{key!r} must contain only strings", self.location)
        return tuple(cast(str, entry) for entry in entries)

    def provenance(self) -> tuple[SourceRef, ...]:
        refs: list[SourceRef] = []
        for row in self.rows("provenance"):
            source_id = row.text("source")
            locator = row.text("locator")
            if source_id not in SOURCES:
                raise issue("UNKNOWN_SOURCE", f"unknown source {source_id!r}", row.location)
            if not locator.strip():
                raise issue("SOURCE_LOCATOR", "locator must be non-empty text", row.location)
            refs.append(SourceRef(source_id, locator, SOURCES[source_id].uri))
        return tuple(refs)
