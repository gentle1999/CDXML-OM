"""Explicit upstream DTD check, separate from offline comparisons."""

from __future__ import annotations

import hashlib
import json
import math
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import cast

from tools.schema_compiler.sources import SOURCES

from .report import SchemaApiDiffError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
_LOCK_PATH = Path("schema/schema.lock.json")
_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")


def _pinned_dtd(root: Path) -> tuple[str, str]:
    lock_path = root / _LOCK_PATH
    try:
        payload_object: object = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SchemaApiDiffError(f"cannot read schema lock {lock_path}: {exc}") from exc
    if not isinstance(payload_object, dict):
        raise SchemaApiDiffError(f"schema lock {lock_path} must contain a JSON object")
    payload = cast(dict[str, object], payload_object)
    raw_source_hashes = payload.get("source_hashes")
    if not isinstance(raw_source_hashes, dict):
        raise SchemaApiDiffError(f"schema lock {lock_path} has no source_hashes mapping")
    source_hashes = cast(dict[str, object], raw_source_hashes)
    dtd_paths = sorted(path for path in source_hashes if path.endswith(".dtd"))
    if len(dtd_paths) != 1:
        raise SchemaApiDiffError(
            f"schema lock must pin exactly one DTD source, found {dtd_paths!r}"
        )
    dtd_path = dtd_paths[0]
    expected = source_hashes[dtd_path]
    if not isinstance(expected, str) or _SHA256_PATTERN.fullmatch(expected) is None:
        raise SchemaApiDiffError(f"schema lock has an invalid SHA-256 for {dtd_path}")
    return dtd_path, expected


def check_upstream_dtd(root: Path = PROJECT_ROOT, *, timeout: float = 30.0) -> str:
    """Fetch the configured upstream DTD and compare it with the schema-lock digest."""
    if not math.isfinite(timeout) or timeout <= 0:
        raise SchemaApiDiffError("upstream DTD timeout must be a finite positive number")
    dtd_path, expected = _pinned_dtd(root)
    source = SOURCES.get("revvity_dtd")
    if source is None:
        raise SchemaApiDiffError("the configured Revvity DTD source URL is missing")
    try:
        with urllib.request.urlopen(source.uri, timeout=timeout) as response:
            content = response.read()
    except (OSError, TimeoutError, urllib.error.URLError) as exc:
        raise SchemaApiDiffError(f"could not fetch upstream DTD {source.uri}: {exc}") from exc
    actual = hashlib.sha256(content).hexdigest()
    if actual != expected:
        raise SchemaApiDiffError(
            f"upstream DTD digest mismatch for {dtd_path}: expected {expected}, found {actual}"
        )
    return actual
