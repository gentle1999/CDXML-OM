"""Read an isolated canonical snapshot, with no dependency on the generated package."""

from __future__ import annotations

from pathlib import Path

from tools.schema_compiler.errors import SchemaError
from tools.schema_compiler.ir import Schema
from tools.schema_compiler.loader import SCHEMA_VERSION, SECTIONS, decode_schema, read_canonical
from tools.schema_compiler.validate import validate_schema

from ..report import SchemaApiDiffError


def _canonical_directory(snapshot: Path) -> Path:
    resolved = snapshot.expanduser().resolve()
    candidates = (resolved / "schema" / "canonical", resolved / "canonical", resolved)
    for candidate in candidates:
        if all((candidate / f"{name}.yaml").is_file() for name in SECTIONS):
            return candidate
    raise SchemaApiDiffError(
        f"{snapshot} must be a project root, schema directory, or canonical schema directory"
    )


def load_schema_snapshot(snapshot: Path) -> Schema:
    """Load and validate a project root or a directory containing canonical YAML files."""
    canonical = _canonical_directory(snapshot)
    try:
        version, files = read_canonical(canonical)
        if version == 1:
            # Only the comparison tool accepts pre-v2 snapshots. Record.rows
            # yields private dictionaries, so neither snapshot is rewritten.
            properties = files["properties"]
            rows = list(properties.rows("properties", section=True))
            for row in rows:
                if "owner" in row.data and "owners" not in row.data:
                    row.data["owners"] = [row.data.pop("owner")]
            properties.data["properties"] = [row.data for row in rows]
        elif version != SCHEMA_VERSION:
            raise SchemaApiDiffError(f"unsupported schema version {version} in {snapshot}")
        schema = decode_schema(version, files)
    except (OSError, SchemaError) as exc:
        raise SchemaApiDiffError(f"could not load schema snapshot {snapshot}: {exc}") from exc
    # Names reserved by today's runtime may be the very fields we must report
    # as renamed. Their original declarations still undergo structural checks.
    issues = validate_schema(schema, check_runtime_names=version == SCHEMA_VERSION)
    if issues:
        details = "; ".join(str(issue) for issue in issues)
        raise SchemaApiDiffError(f"schema snapshot {snapshot} is invalid: {details}")
    return schema
