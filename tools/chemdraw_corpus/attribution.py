"""Validate application claims, authorship, source records and distribution metadata."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote, urlsplit

from lxml import etree

from .records import (
    CorpusError,
    exact_keys,
    iso_date,
    mapping,
    optional_contributor_date,
    read_json,
    safe_repo_file,
    string,
)

_GIT_REVISION = re.compile(r"^[0-9a-f]{40}$")


@dataclass(frozen=True, slots=True)
class ApplicationMetadata:
    name: str | None
    version: str | None
    platform: str | None
    basis: str
    independently_verified: bool


def application_metadata(
    entry: dict[str, Any], context: str, root: etree.Element
) -> ApplicationMetadata:
    application = string(entry["application"], f"{context}.application", nullable=True)
    application_version = string(
        entry["application_version"], f"{context}.application_version", nullable=True
    )
    platform = string(entry["platform"], f"{context}.platform", nullable=True)
    metadata = mapping(entry["application_metadata"], f"{context}.application_metadata")
    exact_keys(
        metadata,
        {"basis", "field", "independently_verified"},
        f"{context}.application_metadata",
    )
    basis = string(metadata["basis"], f"{context}.application_metadata.basis")
    metadata_field = string(
        metadata["field"], f"{context}.application_metadata.field", nullable=True
    )
    independently_verified = metadata["independently_verified"]
    if not isinstance(independently_verified, bool):
        raise CorpusError(f"{context}.application_metadata.independently_verified must be boolean")
    if basis == "embedded-metadata":
        if (
            application is None
            or application_version is None
            or metadata_field != "CreationProgram"
        ):
            raise CorpusError(
                f"{context} embedded application metadata requires application, version, "
                "and CreationProgram"
            )
        if independently_verified:
            raise CorpusError(
                f"{context} embedded XML metadata cannot be marked independently verified"
            )
        expected_program = f"{application} {application_version}"
        if root.get(metadata_field) != expected_program:
            raise CorpusError(
                f"{context} application claim does not match root "
                f"{metadata_field}={expected_program!r}"
            )
    elif basis == "unknown":
        if any(value is not None for value in (application, application_version, metadata_field)):
            raise CorpusError(f"{context} unknown application metadata must use null values")
        if independently_verified:
            raise CorpusError(f"{context} unknown application metadata cannot be verified")
        if root.get("CreationProgram") is not None:
            raise CorpusError(f"{context} must record the embedded CreationProgram claim")
    elif basis == "contributor-attestation":
        if application is None or metadata_field is not None or independently_verified:
            raise CorpusError(
                f"{context} contributor attestation requires an unverified application claim"
            )
    else:
        raise CorpusError(f"{context}.application_metadata.basis is unsupported: {basis!r}")
    return ApplicationMetadata(
        application, application_version, platform, basis, independently_verified
    )


def _upstream(provenance: dict[str, Any], context: str) -> None:
    exact_keys(
        provenance,
        {"origin", "repository", "revision", "path", "url", "retrieved_on", "confidence"},
        f"{context}.provenance",
    )
    for key in ("repository", "path", "url"):
        string(provenance[key], f"{context}.provenance.{key}")
    revision = string(provenance["revision"], f"{context}.provenance.revision")
    if not _GIT_REVISION.fullmatch(revision):
        raise CorpusError(f"{context}.provenance.revision must be a pinned 40-character commit")
    source_path = string(provenance["path"], f"{context}.provenance.path")
    source_url = string(provenance["url"], f"{context}.provenance.url")
    parsed_url = urlsplit(source_url)
    pure_source_path = PurePosixPath(source_path)
    if (
        pure_source_path.is_absolute()
        or any(part in {".", ".."} for part in pure_source_path.parts)
        or parsed_url.scheme != "https"
        or not parsed_url.netloc
        or revision not in parsed_url.path
        or source_path not in unquote(parsed_url.path)
    ):
        raise CorpusError(
            f"{context}.provenance URL must pin the listed repository path and commit"
        )
    iso_date(provenance["retrieved_on"], f"{context}.provenance.retrieved_on")
    if provenance["confidence"] != "pinned-source-copy":
        raise CorpusError(f"{context}.provenance.confidence must be pinned-source-copy")


def _export(
    provenance: dict[str, Any],
    context: str,
    metadata: ApplicationMetadata,
    repository_root: Path,
    root: etree.Element,
    actual_hash: str,
) -> None:
    automated = provenance.get("confidence") == "automated-export"
    fields = {
        "origin",
        "creator",
        "exported_on",
        "acquired_on",
        "source_description",
        "confidence",
    }
    if automated:
        fields.add("reopen_record")
    exact_keys(
        provenance,
        fields,
        f"{context}.provenance",
    )
    for key in ("creator", "source_description"):
        string(provenance[key], f"{context}.provenance.{key}")
    if metadata.name is None:
        raise CorpusError(f"{context} ChemDraw export requires a known application name")
    optional_contributor_date(provenance["exported_on"], f"{context}.provenance.exported_on")
    iso_date(provenance["acquired_on"], f"{context}.provenance.acquired_on")
    if automated:
        # This records acquisition from ChemDraw. Verification of a library edit
        # still needs separate, paired evidence in application-evidence.json.
        _, record_path = safe_repo_file(
            repository_root, provenance["reopen_record"], f"{context}.provenance.reopen_record"
        )
        record = mapping(read_json(record_path), f"{context}.provenance.reopen_record")
        try:
            observed_at = datetime.fromisoformat(record.get("date", ""))
        except (TypeError, ValueError) as exc:
            raise CorpusError(f"{context} invalid automation timestamp") from exc
        if (
            observed_at.tzinfo is None
            or observed_at.date().isoformat() != provenance["exported_on"]
            or record.get("reopened") is not True
            or record.get("app") != metadata.version
            or record.get("sha256") != actual_hash
            or root.get("Name") != f"{record.get('name')}.cdxml"
            or metadata.basis != "embedded-metadata"
            or metadata.name != "ChemDraw"
            or not metadata.platform
        ):
            raise CorpusError(f"{context} automation record does not match the saved export")
    elif provenance["confidence"] != "contributor-reported-export":
        raise CorpusError(
            f"{context}.provenance.confidence must be contributor-reported-export "
            "or automated-export"
        )
    if metadata.basis not in {"embedded-metadata", "contributor-attestation"}:
        raise CorpusError(
            f"{context} ChemDraw export needs a documented application metadata basis"
        )


def _authored(provenance: dict[str, Any], context: str) -> None:
    exact_keys(
        provenance,
        {
            "origin",
            "creator",
            "authored_on",
            "acquired_on",
            "source_description",
            "rights_holder",
            "rights_basis",
            "confidence",
        },
        f"{context}.provenance",
    )
    for key in ("creator", "source_description"):
        string(provenance[key], f"{context}.provenance.{key}")
    optional_contributor_date(provenance["authored_on"], f"{context}.provenance.authored_on")
    iso_date(provenance["acquired_on"], f"{context}.provenance.acquired_on")
    rights_holder = string(
        provenance["rights_holder"], f"{context}.provenance.rights_holder", nullable=True
    )
    rights_basis = string(
        provenance["rights_basis"], f"{context}.provenance.rights_basis", nullable=True
    )
    if (rights_holder is None) != (rights_basis is None):
        raise CorpusError(
            f"{context} user-authored rights holder and rights basis must both be known or null"
        )
    if provenance["confidence"] != "contributor-reported-authorship":
        raise CorpusError(
            f"{context}.provenance.confidence must be contributor-reported-authorship"
        )


def _redistribution(entry: dict[str, Any], context: str, repository_root: Path) -> None:
    redistribution = mapping(entry["redistribution"], f"{context}.redistribution")
    exact_keys(
        redistribution,
        {"status", "license", "notice_file", "basis"},
        f"{context}.redistribution",
    )
    status = string(redistribution["status"], f"{context}.redistribution.status")
    if status not in {"permitted-under-source-project-license", "restricted", "unknown"}:
        raise CorpusError(f"{context}.redistribution.status is unsupported: {status!r}")
    string(redistribution["basis"], f"{context}.redistribution.basis")
    license_name = string(
        redistribution["license"], f"{context}.redistribution.license", nullable=True
    )
    notice = redistribution["notice_file"]
    if status == "permitted-under-source-project-license":
        if license_name is None:
            raise CorpusError(f"{context}.redistribution.license is required for permitted status")
        safe_repo_file(repository_root, notice, f"{context}.redistribution.notice_file")
    elif license_name is not None or notice is not None:
        raise CorpusError(
            f"{context}.redistribution license and notice must be null unless status is permitted"
        )


def check_attribution(
    entry: dict[str, Any],
    context: str,
    metadata: ApplicationMetadata,
    repository_root: Path,
    root: etree.Element,
    actual_hash: str,
) -> None:
    provenance = mapping(entry["provenance"], f"{context}.provenance")
    origin = provenance.get("origin")
    if origin == "upstream-repository":
        _upstream(provenance, context)
    elif origin == "chemdraw-export":
        _export(provenance, context, metadata, repository_root, root, actual_hash)
    elif origin == "user-authored":
        _authored(provenance, context)
    else:
        raise CorpusError(f"{context}.provenance.origin is unsupported: {origin!r}")
    _redistribution(entry, context, repository_root)
