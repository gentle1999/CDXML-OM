"""Shared, deterministic diagnostics for schema and wheel comparisons."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import ClassVar, Generic, TypeVar

V = TypeVar("V", int, str)


class SchemaApiDiffError(RuntimeError):
    """Raised when a snapshot or pinned upstream source cannot be checked."""


@dataclass(frozen=True, slots=True)
class SchemaChange:
    """One stable, machine-readable change to the generated public API."""

    kind: str
    path: str
    breaking: bool
    before: object | None = None
    after: object | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "path": self.path,
            "breaking": self.breaking,
            "before": self.before,
            "after": self.after,
        }


@dataclass(frozen=True, slots=True)
class ApiDiff(Generic[V]):
    """A comparison result that can be rendered as text or JSON."""

    subject: ClassVar[str]
    before_version: V
    after_version: V
    changes: tuple[SchemaChange, ...]

    @property
    def breaking_count(self) -> int:
        return sum(change.breaking for change in self.changes)

    def as_dict(self) -> dict[str, object]:
        return {
            "format": f"cdxml-om-{self.subject}-api-diff",
            "format_version": 1,
            f"before_{self.subject}_version": self.before_version,
            f"after_{self.subject}_version": self.after_version,
            "summary": {
                "total": len(self.changes),
                "breaking": self.breaking_count,
                "additive": len(self.changes) - self.breaking_count,
            },
            "changes": [change.as_dict() for change in self.changes],
        }

    def to_json(self) -> str:
        return json.dumps(self.as_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"

    def to_text(self) -> str:
        lines = [
            f"{self.subject.title()} API diff from {self.before_version} to {self.after_version}, "
            f"{len(self.changes)} change(s), {self.breaking_count} breaking"
        ]
        if not self.changes:
            lines.append("No public API changes.")
            return "\n".join(lines) + "\n"
        for change in self.changes:
            marker = "BREAKING" if change.breaking else "ADDITIVE"
            lines.append(f"- {marker} {change.kind} {change.path}")
            if change.before is not None or change.after is not None:
                lines.append(f"  before: {change.before!r}")
                lines.append(f"  after:  {change.after!r}")
        return "\n".join(lines) + "\n"


class SchemaApiDiff(ApiDiff[int]):
    subject = "schema"


class WheelApiDiff(ApiDiff[str]):
    subject = "wheel"


class Changes:
    """Collect only effective changes and give every report a stable order."""

    def __init__(self) -> None:
        self._items: list[SchemaChange] = []

    def record(
        self, kind: str, path: str, before: object, after: object, *, breaking: bool = True
    ) -> None:
        if before != after or type(before) is not type(after):
            self._items.append(SchemaChange(kind, path, breaking, before, after))

    def transition(
        self,
        name: str,
        path: str,
        before: object,
        after: object,
        *,
        added_breaks: bool = False,
    ) -> None:
        """Record an addition, removal or replacement of an optional feature."""
        if before is None:
            self.record(f"{name}-added", path, None, after, breaking=added_breaks)
        elif after is None:
            self.record(f"{name}-removed", path, before, None)
        else:
            self.record(f"{name}-changed", path, before, after)

    def ordered(self) -> tuple[SchemaChange, ...]:
        return tuple(sorted(self._items, key=lambda item: (item.path, item.kind)))
