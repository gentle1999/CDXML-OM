"""Read evidence inputs, verify their identities and check the pinned DTD inventory."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import cast

from tools.schema_importer.candidate import DTDElementCandidate
from tools.schema_importer.dtd_importer import import_dtd

PINNED_DTD_SHA256 = "5311978e514ffe154108540c3634c314dc66031a4f3c877a681fc6dca8e128c2"
DTD_RELATIVE_PATH = "schema/sources/revvity-CDXML.dtd"
LOCK_RELATIVE_PATH = "schema/schema.lock.json"


class CoverageError(ValueError):
    """The pinned DTD, feature-case catalog, or test-run evidence is invalid."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_bytes(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def read_json(path: Path, label: str) -> dict[str, object]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CoverageError(f"cannot read {label} at {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise CoverageError(f"{label} must be a JSON object")
    return cast(dict[str, object], value)


def mapping(value: object, location: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise CoverageError(f"{location} must be a JSON object with text keys")
    raw = cast(dict[object, object], value)
    if any(not isinstance(key, str) for key in raw):
        raise CoverageError(f"{location} must be a JSON object with text keys")
    return {cast(str, key): item for key, item in raw.items()}


def string(value: object, location: str) -> str:
    if not isinstance(value, str) or not value:
        raise CoverageError(f"{location} must be non-empty text")
    return value


def string_list(value: object, location: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise CoverageError(f"{location} must be an array of non-empty text values")
    raw = cast(list[object], value)
    if any(not isinstance(item, str) or not item for item in raw):
        raise CoverageError(f"{location} must be an array of non-empty text values")
    entries = cast(list[str], raw)
    if len(entries) != len(set(entries)):
        raise CoverageError(f"{location} contains duplicate entries")
    return tuple(entries)


def pinned_inventory(root: Path) -> tuple[str, tuple[DTDElementCandidate, ...]]:
    dtd_path = root / DTD_RELATIVE_PATH
    try:
        raw = dtd_path.read_bytes()
    except OSError as exc:
        raise CoverageError(f"cannot read pinned DTD {DTD_RELATIVE_PATH}: {exc}") from exc
    digest = sha256(raw)
    if digest != PINNED_DTD_SHA256:
        raise CoverageError(
            f"pinned DTD digest changed: expected {PINNED_DTD_SHA256}, found {digest}"
        )
    lock = read_json(root / LOCK_RELATIVE_PATH, "schema lock")
    hashes = mapping(lock.get("source_hashes"), "schema lock source_hashes")
    if hashes.get(DTD_RELATIVE_PATH) != PINNED_DTD_SHA256:
        raise CoverageError("schema lock does not name the fixed pinned DTD digest")
    try:
        candidate = import_dtd(str(dtd_path))
    except Exception as exc:
        raise CoverageError(f"cannot parse the pinned DTD: {exc}") from exc
    if candidate.source.sha256 != PINNED_DTD_SHA256:
        raise CoverageError("DTD importer digest disagrees with the pinned DTD bytes")
    elements = candidate.dtd_elements
    tags = [item.xml_name for item in elements]
    if len(tags) != len(set(tags)):
        raise CoverageError("pinned DTD contains duplicate element declarations")
    pairs = [(item.xml_name, attribute.name) for item in elements for attribute in item.attributes]
    if len(pairs) != len(set(pairs)):
        raise CoverageError("pinned DTD contains duplicate owner-attribute declarations")
    if len(elements) != 53 or len(pairs) != 762:
        raise CoverageError(
            "pinned DTD inventory differs from the accepted denominator "
            f"(expected 53 elements/762 owner-attribute pairs, found {len(elements)}/{len(pairs)})"
        )
    return digest, elements
