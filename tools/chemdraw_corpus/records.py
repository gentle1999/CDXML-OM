"""Corpus records and shared validation of repository-local files and JSON."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any, Literal, cast, overload

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = REPOSITORY_ROOT / "tests/fixtures/chemdraw/manifest.json"
DEFAULT_EVIDENCE = REPOSITORY_ROOT / "tests/fixtures/chemdraw/application-evidence.json"
SHA256 = re.compile(r"^[0-9a-f]{64}$")
FEATURE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")


class CorpusError(ValueError):
    """Raised when corpus metadata or evidence is incomplete or inconsistent."""


@dataclass(frozen=True, slots=True)
class CorpusFixture:
    fixture_id: str
    file: str
    sha256: str
    application: str | None
    application_version: str | None
    platform: str | None
    features: tuple[str, ...]
    application_metadata_basis: str
    independently_verified: bool
    verification_status: str
    verification_evidence_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Corpus:
    manifest_path: Path
    repository_root: Path
    fixtures: tuple[CorpusFixture, ...]


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CorpusError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def read_json(path: Path) -> Any:
    try:
        with path.open(encoding="utf-8") as stream:
            return json.load(stream, object_pairs_hook=_reject_duplicate_keys)
    except (OSError, json.JSONDecodeError) as error:
        raise CorpusError(f"cannot read JSON file {path}: {error}") from error


def mapping(value: object, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise CorpusError(f"{context} must be a JSON object")
    candidate = cast(dict[object, Any], value)
    if not all(isinstance(key, str) for key in candidate):
        raise CorpusError(f"{context} must use string keys")
    return cast(dict[str, Any], candidate)


def exact_keys(value: dict[str, Any], expected: set[str], context: str) -> None:
    missing = expected - value.keys()
    extra = value.keys() - expected
    if missing or extra:
        parts: list[str] = []
        if missing:
            parts.append(f"missing {', '.join(sorted(missing))}")
        if extra:
            parts.append(f"unknown {', '.join(sorted(extra))}")
        raise CorpusError(f"{context}: {'; '.join(parts)}")


@overload
def string(value: object, context: str, *, nullable: Literal[False] = False) -> str: ...


@overload
def string(value: object, context: str, *, nullable: Literal[True]) -> str | None: ...


def string(value: object, context: str, *, nullable: bool = False) -> str | None:
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not value.strip():
        raise CorpusError(
            f"{context} must be a non-empty string" + (" or null" if nullable else "")
        )
    return value


def iso_date(value: object, context: str) -> str:
    text = string(value, context)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise CorpusError(f"{context} must be an ISO date (YYYY-MM-DD)")
    try:
        date.fromisoformat(text)
    except ValueError as error:
        raise CorpusError(f"{context} must be an ISO date (YYYY-MM-DD)") from error
    return text


def optional_contributor_date(value: object, context: str) -> str | None:
    """Validate a contributor-reported date, allowing explicit unknown as null.

    Acquisition and retrieval dates remain required. Only a source creation or
    export date supplied by a contributor can be unknown without blocking the
    fixture record.
    """
    if value is None:
        return None
    return iso_date(value, context)


def safe_repo_file(repository_root: Path, value: object, context: str) -> tuple[str, Path]:
    relative = string(value, context)
    if "\\" in relative:
        raise CorpusError(f"{context} must use POSIX separators")
    pure_path = PurePosixPath(relative)
    if (
        pure_path.is_absolute()
        or not pure_path.parts
        or any(part in {".", ".."} for part in pure_path.parts)
    ):
        raise CorpusError(f"{context} must be a repository-relative path without traversal")
    target = repository_root.joinpath(*pure_path.parts)
    try:
        target.resolve(strict=True).relative_to(repository_root.resolve(strict=True))
    except (OSError, ValueError) as error:
        raise CorpusError(f"{context} resolves outside the repository or does not exist") from error
    if not target.is_file():
        raise CorpusError(f"{context} is not a regular file")
    return relative, target


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def encoded_json(value: Mapping[str, object]) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


@dataclass(frozen=True, slots=True)
class CheckedFile:
    relative: str
    path: Path
    digest: str

    @classmethod
    def read(
        cls,
        root: Path,
        fields: dict[str, Any],
        context: str,
        *,
        file_key: str = "file",
        hash_key: str = "sha256",
    ) -> CheckedFile:
        relative, path = safe_repo_file(root, fields[file_key], f"{context}.{file_key}")
        expected = string(fields[hash_key], f"{context}.{hash_key}")
        if not SHA256.fullmatch(expected) or sha256(path) != expected:
            raise CorpusError(f"{context}.{hash_key} does not match {file_key}")
        return cls(relative, path, expected)
