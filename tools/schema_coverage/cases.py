"""Normalized feature cases and a source index scoped to one catalog load."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import TypedDict, cast

from .sources import CoverageError, mapping, string


class Case(TypedDict):
    case_id: str | None
    pytest_nodeid: str | None
    assertions: tuple[str, ...]
    chemdraw_evidence: tuple[dict[str, str], ...]


class SDKCase(Case):
    raw_pytest_nodeid: str


class TestNodes:
    """Resolve each source file once, without caching it across evidence runs."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.owners: dict[str, tuple[str, ...]] = {}
        self._functions: dict[str, set[str]] = {}

    def register(self, node_id: str, owner: tuple[str, ...]) -> None:
        path, separator, function = node_id.partition("::")
        if not separator or "::" in function or not path.startswith("tests/"):
            raise CoverageError(
                f"invalid pytest node ID {node_id!r}; expected tests/path.py::test_name"
            )
        if not path.endswith(".py") or ".." in Path(path).parts or "\\" in path:
            raise CoverageError(
                f"pytest node ID must use a repository-relative test path: {node_id!r}"
            )
        name, _, parameters = function.partition("[")
        if (
            not name.startswith("test_")
            or not name.isidentifier()
            or not parameters.endswith("]")
            or "[" in parameters
        ):
            raise CoverageError(f"invalid pytest test function in node ID {node_id!r}")
        if path not in self._functions:
            self._functions[path] = self._read_functions(path, node_id)
        if name not in self._functions[path]:
            raise CoverageError(f"pytest node ID {node_id!r} names no test function in its source")
        if self.owners.setdefault(node_id, owner) != owner:
            raise CoverageError(f"pytest node ID {node_id!r} is assigned to multiple features")

    def _read_functions(self, path: str, node_id: str) -> set[str]:
        try:
            source = (self.root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise CoverageError(
                f"test source referenced by {node_id!r} is unavailable: {exc}"
            ) from exc
        try:
            module = ast.parse(source, filename=path)
        except SyntaxError as exc:
            raise CoverageError(f"cannot parse test source {path}: {exc}") from exc
        return {
            node.name
            for node in module.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }


def chemdraw_evidence(value: object, root: Path, location: str) -> tuple[dict[str, str], ...]:
    if not isinstance(value, list):
        raise CoverageError(f"{location}.chemdraw_evidence must be an array")
    records: list[dict[str, str]] = []
    for index, raw in enumerate(cast(list[object], value)):
        item = mapping(raw, f"{location}.chemdraw_evidence[{index}]")
        required = ("application", "version", "verified_on", "artifact", "observation")
        record = {
            key: string(item.get(key), f"{location}.chemdraw_evidence[{index}].{key}")
            for key in required
        }
        if Path(record["artifact"]).is_absolute() or ".." in Path(record["artifact"]).parts:
            raise CoverageError("ChemDraw evidence artifacts must be repository-relative paths")
        artifact = root / record["artifact"]
        if not artifact.is_file():
            raise CoverageError(f"ChemDraw evidence artifact is missing: {record['artifact']}")
        records.append(record)
    return tuple(records)
