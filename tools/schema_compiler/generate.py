"""Deterministic build-time Python and schema-lock generation."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from pathlib import Path

from tools.schema_compiler.codegen.creation import render_creation
from tools.schema_compiler.codegen.formatting import format_modules
from tools.schema_compiler.codegen.layout import model_modules
from tools.schema_compiler.codegen.metadata import render_metadata
from tools.schema_compiler.codegen.models import render_enums, render_models, render_registry
from tools.schema_compiler.errors import GenerationError
from tools.schema_compiler.index import SchemaIndex
from tools.schema_compiler.ir import Schema

GENERATED_DIR = "src/cdxml_om/_generated"
GENERATOR_VERSION = "0.6.0"
NOTICE = "# AUTO-GENERATED. DO NOT EDIT DIRECTLY.\n"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def schema_hash(root: Path) -> tuple[str, dict[str, str]]:
    canonical = root / "schema" / "canonical"
    inputs = sorted(canonical.glob("*.yaml"))
    input_hashes = {
        path.relative_to(root).as_posix(): _sha256(path.read_bytes()) for path in inputs
    }
    digest = hashlib.sha256()
    for name, checksum in input_hashes.items():
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(checksum.encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest(), input_hashes


def source_hashes(root: Path) -> dict[str, str]:
    sources = root / "schema" / "sources"
    if not sources.exists():
        return {}
    return {
        path.relative_to(root).as_posix(): _sha256(path.read_bytes())
        for path in sorted(sources.rglob("*"))
        if path.is_file() and path.name != "README.md"
    }


def compile_outputs(schema: Schema, root: Path) -> dict[str, str]:
    current_hash, input_hashes = schema_hash(root)
    lock = {
        "schema_version": schema.version,
        "schema_hash": current_hash,
        "generator_version": GENERATOR_VERSION,
        "input_hashes": input_hashes,
        "source_hashes": source_hashes(root),
    }
    index = SchemaIndex(schema)
    layout = model_modules(index)
    modules = {
        "__init__.py": '"""Static model, enum and metadata modules for the CDXML runtime."""\n',
        **render_creation(index, layout),
        "enums.py": render_enums(index),
        **render_models(index, layout),
        "schema_registry.py": render_registry(index, current_hash),
        **render_metadata(index),
    }
    formatted = format_modules(modules, root)
    return {
        **{f"{GENERATED_DIR}/{name}": NOTICE + source for name, source in formatted.items()},
        "schema/schema.lock.json": json.dumps(lock, indent=2, sort_keys=True) + "\n",
    }


def _pending_writes(outputs: dict[str, str], root: Path) -> Iterator[tuple[Path, str]]:
    for relative, expected in sorted(outputs.items()):
        path = root / relative
        if not path.exists() or path.read_text(encoding="utf-8") != expected:
            yield path, expected


def _unexpected_files(outputs: dict[str, str], root: Path) -> list[Path]:
    return sorted(
        path
        for path in (root / GENERATED_DIR).rglob("*.py")
        if path.relative_to(root).as_posix() not in outputs
    )


def write_outputs(outputs: dict[str, str], root: Path) -> None:
    """Check all cleanup candidates before modifying any files."""
    stale = _unexpected_files(outputs, root)
    for path in stale:
        if not path.read_text(encoding="utf-8").startswith(NOTICE):
            raise GenerationError(
                f"refusing to remove non-generated Python file {path.relative_to(root)}"
            )

    for path, contents in _pending_writes(outputs, root):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8", newline="\n")
    for path in stale:
        path.unlink()


def compare_outputs(outputs: dict[str, str], root: Path) -> tuple[str, ...]:
    differences: list[str] = []
    for path, _ in _pending_writes(outputs, root):
        reason = "generated file is stale" if path.exists() else "missing generated file"
        differences.append(f"{reason}: {path.relative_to(root).as_posix()}")
    for path in _unexpected_files(outputs, root):
        differences.append(f"unexpected generated file: {path.relative_to(root).as_posix()}")
    return tuple(differences)
