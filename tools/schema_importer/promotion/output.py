"""Validate the exact rendered candidate before replacing any canonical YAML."""

from __future__ import annotations

import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

import yaml

from tools.schema_compiler.loader import SCHEMA_VERSION, load_schema
from tools.schema_compiler.validate import validate_schema
from tools.schema_importer.common import CANONICAL_ROOT
from tools.schema_importer.errors import ImporterError
from tools.schema_importer.promotion.records import (
    OVERRIDES_PATH,
    Pair,
    Row,
    raw_rows,
    snake,
)


def _duplicate_property_exceptions(properties: list[Row], overrides: Row) -> list[Row]:
    """Return only explicitly reviewed aliases; never excuse arbitrary ID reuse."""
    raw = overrides.get("cdx_property_aliases", [])
    aliases = raw_rows(raw, "cdx_property_aliases") if raw else []
    result: list[Row] = []
    by_id = {cast(str, prop["id"]): prop for prop in properties}
    for alias in aliases:
        property_ids = alias.get("property_ids")
        cdx_id = alias.get("cdx_id")
        rationale = alias.get("rationale")
        provenance = alias.get("provenance")
        if (
            not isinstance(property_ids, list)
            or len(cast(list[object], property_ids)) < 2
            or type(cdx_id) is not int
            or not isinstance(rationale, str)
            or not rationale.strip()
            or not isinstance(provenance, list)
            or not provenance
        ):
            raise ImporterError(
                "FULL_SCHEMA_ALIAS_OVERRIDE",
                "each CDX property alias needs property_ids, cdx_id, rationale, and provenance",
                str(OVERRIDES_PATH),
            )
        property_id_rows = cast(list[object], property_ids)
        if any(not isinstance(item, str) for item in property_id_rows):
            raise ImporterError(
                "FULL_SCHEMA_ALIAS_OVERRIDE",
                f"alias {alias.get('id')!r} property_ids must be strings",
                str(OVERRIDES_PATH),
            )
        ids = cast(list[str], property_id_rows)
        if any(item not in by_id or by_id[item].get("cdx_id") != cdx_id for item in ids):
            raise ImporterError(
                "FULL_SCHEMA_ALIAS_OVERRIDE",
                f"alias {alias.get('id')!r} does not match canonical property IDs",
                str(OVERRIDES_PATH),
            )
        for prop_id in ids:
            result.append(
                {
                    "id": f"alias_{snake(cast(str, alias.get('id', prop_id)))}_{snake(prop_id)}",
                    "rule": "duplicate_property_cdx_id",
                    "target": f"property:{prop_id}",
                    "rationale": rationale,
                    "provenance": provenance,
                }
            )
    return result


def _render_yaml(value: Row) -> str:
    return yaml.safe_dump(value, sort_keys=False, allow_unicode=True, width=100)


def _validate_candidate(
    rendered: dict[str, str],
    expected_elements: int,
    expected_pairs: set[Pair],
) -> None:
    with TemporaryDirectory(prefix="cdxml-full-schema-") as temporary:
        candidate_root = Path(temporary)
        candidate_canonical = candidate_root / "schema" / "canonical"
        candidate_canonical.mkdir(parents=True)
        shutil.copyfile(CANONICAL_ROOT / "datatypes.yaml", candidate_canonical / "datatypes.yaml")
        for filename, content in rendered.items():
            (candidate_canonical / filename).write_text(content, encoding="utf-8")
        candidate = load_schema(candidate_root)
        issues = validate_schema(candidate)
        if issues:
            details = "\n".join(str(issue) for issue in issues[:30])
            raise ImporterError(
                "FULL_SCHEMA_VALIDATION",
                f"candidate canonical schema has {len(issues)} validation issue(s):\n{details}",
                str(OVERRIDES_PATH),
            )
        if len(candidate.objects) != expected_elements:
            raise ImporterError(
                "FULL_SCHEMA_ELEMENT_COUNT",
                f"candidate has {len(candidate.objects)} models, expected {expected_elements}",
                str(OVERRIDES_PATH),
            )
        property_map = {item.id: item for item in candidate.properties}
        actual_pairs = {
            (obj.xml_tag, property_map[property_id].xml_name)
            for obj in candidate.objects
            for property_id in obj.properties
            if property_map[property_id].storage == "attribute"
        }
        missing_pairs = expected_pairs - actual_pairs
        if missing_pairs:
            raise ImporterError(
                "FULL_SCHEMA_PAIR_COUNT",
                f"candidate omits pinned DTD pairs: {sorted(missing_pairs)[:12]!r}",
                str(OVERRIDES_PATH),
            )


def write_candidate(
    *,
    objects: list[Row],
    properties: list[Row],
    enums: list[Row],
    overrides: Row,
    expected_pairs: set[Pair],
    expected_elements: int,
    dry_run: bool,
) -> None:
    outputs: dict[str, Row] = {
        "objects.yaml": {
            "version": SCHEMA_VERSION,
            "objects": objects,
            "exceptions": _duplicate_property_exceptions(properties, overrides),
        },
        "properties.yaml": {"version": SCHEMA_VERSION, "properties": properties},
        "enums.yaml": {"version": SCHEMA_VERSION, "enums": enums},
    }
    rendered = {name: _render_yaml(value) for name, value in outputs.items()}
    _validate_candidate(rendered, expected_elements, expected_pairs)
    if dry_run:
        return
    with TemporaryDirectory(prefix="full-schema-candidate-", dir=CANONICAL_ROOT) as temporary_dir:
        candidate_dir = Path(temporary_dir)
        staged: dict[str, Path] = {}
        for filename, content in rendered.items():
            temporary = candidate_dir / filename
            temporary.write_text(content, encoding="utf-8")
            staged[filename] = temporary
        for filename, temporary in staged.items():
            temporary.replace(CANONICAL_ROOT / filename)
