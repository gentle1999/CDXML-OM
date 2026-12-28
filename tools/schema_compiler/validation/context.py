"""Shared schema lookup, diagnostics and explicitly recorded exceptions."""

from __future__ import annotations

from collections import Counter
from collections.abc import Hashable
from typing import TypeVar

from tools.schema_compiler.errors import SchemaIssue
from tools.schema_compiler.index import SchemaIndex
from tools.schema_compiler.ir import Schema

VALID_STATUSES = frozenset(
    {
        "known",
        "implemented",
        "typed",
        "tested",
        "round_trip_verified",
        "chemdraw_verified",
        "unsupported",
    }
)
EXCEPTION_RULES = frozenset(
    {
        "duplicate_object_cdx_id",
        "duplicate_property_cdx_id",
        "object_xml_tag_collision",
        "property_xml_name_collision",
        "invalid_object_namespace",
        "invalid_property_namespace",
        "invalid_property_link_count",
    }
)
U = TypeVar("U", bound=Hashable)


class ValidationContext:
    """One isolated validation pass. Only report() consults schema exceptions."""

    def __init__(self, schema: Schema) -> None:
        self.schema = schema
        self.index = SchemaIndex(schema)
        self.issues: list[SchemaIssue] = []
        self._exceptions: set[tuple[str, str]] = set()
        self._used: set[tuple[str, str]] = set()
        counts = Counter(item.id for item in schema.exceptions)
        for exception in schema.exceptions:
            location = f"exception:{exception.id}"
            key = (exception.rule, exception.target)
            if counts[exception.id] > 1:
                self.add(
                    "DUPLICATE_EXCEPTION", f"duplicate exception id {exception.id!r}", location
                )
            if key in self._exceptions:
                self.add("DUPLICATE_EXCEPTION", f"duplicate exception for {key!r}", location)
            self._exceptions.add(key)
            if exception.rule not in EXCEPTION_RULES:
                self.add(
                    "INVALID_EXCEPTION_RULE",
                    f"unsupported exception rule {exception.rule!r}",
                    location,
                )
            if not exception.target or not exception.rationale.strip() or not exception.provenance:
                self.add(
                    "INCOMPLETE_EXCEPTION",
                    "exception requires target, rationale, and provenance",
                    location,
                )

    def add(self, code: str, message: str, location: str) -> None:
        self.issues.append(SchemaIssue(code, message, location))

    def report(self, code: str, message: str, location: str) -> None:
        key = (code.lower(), location)
        if key in self._exceptions:
            self._used.add(key)
        else:
            self.add(code, message, location)

    def unique(self, items: list[tuple[U, str]], code: str, label: str) -> None:
        counts = Counter(value for value, _ in items)
        for value, location in items:
            if counts[value] > 1:
                self.report(code, f"duplicate {label} {value!r}", location)

    def finish(self) -> tuple[SchemaIssue, ...]:
        for exception in self.schema.exceptions:
            key = (exception.rule, exception.target)
            if key not in self._used:
                self.add(
                    "UNUSED_EXCEPTION",
                    f"exception {exception.id!r} matches no current issue",
                    f"exception:{exception.id}",
                )
        return tuple(self.issues)
