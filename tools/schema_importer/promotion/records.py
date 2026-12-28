"""Boundary types, paths and source references shared by the promotion stages."""

from __future__ import annotations

import re
from pathlib import Path
from typing import cast

import yaml

from tools.schema_importer.common import CANONICAL_ROOT, PROJECT_ROOT
from tools.schema_importer.errors import ImporterError

Row = dict[str, object]
Pair = tuple[str, str]
EVIDENCE_PATH = PROJECT_ROOT / "schema" / "sources" / "sdk" / "evidence.json"
OVERRIDES_PATH = PROJECT_ROOT / "schema" / "overrides" / "full_schema.yaml"
DTDSHA256 = "5311978e514ffe154108540c3634c314dc66031a4f3c877a681fc6dca8e128c2"


def load_mapping(path: Path) -> Row:
    raw: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ImporterError("FULL_SCHEMA_INPUT", f"expected mapping in {path}", str(path))
    return cast(Row, raw)


def tag_key(owner: str, name: str) -> str:
    return f"{owner}@{name}"


def snake(value: str) -> str:
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", value)
    text = re.sub(r"([A-Z])([A-Z][a-z])", r"\1_\2", text)
    text = re.sub(r"[^A-Za-z0-9_]+", "_", text).strip("_").lower()
    return text or "field"


def raw_rows(value: object, label: str) -> list[Row]:
    if not isinstance(value, list):
        raise ImporterError("FULL_SCHEMA_INPUT", f"{label} must be a list", label)
    rows: list[Row] = []
    for index, raw in enumerate(cast(list[object], value)):
        if not isinstance(raw, dict):
            raise ImporterError("FULL_SCHEMA_INPUT", f"{label}[{index}] must be a mapping", label)
        rows.append(cast(Row, raw))
    return rows


def source_ref(source: Row) -> dict[str, str] | None:
    source_id = source.get("source_id")
    locator = source.get("locator")
    if isinstance(source_id, str) and isinstance(locator, str) and source_id and locator:
        return {"source": source_id, "locator": locator}
    return None


def provenance_entries(value: object) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return []
    entries: list[dict[str, str]] = []
    for raw in cast(list[object], value):
        if not isinstance(raw, dict):
            continue
        row = cast(Row, raw)
        source = row.get("source")
        locator = row.get("locator")
        if isinstance(source, str) and isinstance(locator, str):
            entries.append({"source": source, "locator": locator})
    return entries


def _merge_provenance(*groups: object) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for group in groups:
        for entry in provenance_entries(group):
            if entry not in entries:
                entries.append(entry)
    return entries


def merge_property_provenance(prop: Row, additions: object) -> None:
    prop["provenance"] = _merge_provenance(prop.get("provenance", []), additions)


def owners_of(prop: Row) -> list[str]:
    owners = prop.get("owners")
    if (
        "owner" in prop
        or not isinstance(owners, list)
        or not owners
        or not all(isinstance(item, str) and item for item in cast(list[object], owners))
    ):
        raise ImporterError(
            "FULL_SCHEMA_PROPERTY_OWNER",
            "declare property owners with a nonempty list of object names",
            str(CANONICAL_ROOT / "properties.yaml"),
        )
    return cast(list[str], owners)


def pair_key(pair: Row) -> Pair:
    return cast(str, pair["owner_xml_name"]), cast(str, pair["xml_name"])


def enum_values(pair: Row) -> tuple[str, ...]:
    raw = pair.get("enum_values")
    return tuple(cast(list[str], raw)) if isinstance(raw, list) else ()
