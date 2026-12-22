"""Validate and exercise the source-grounded ChemDraw fixture corpus.

The manifest distinguishes XML-authored application metadata from actual
ChemDraw application evidence. This module checks provenance and file hashes;
it cannot establish that a file was opened or saved by ChemDraw.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any, cast
from urllib.parse import unquote, urlsplit

from lxml import etree

from cdxml_om import CDXMLDocument, Point2D
from cdxml_om.core.errors import CDXMLError

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = REPOSITORY_ROOT / "tests/fixtures/chemdraw/manifest.json"
DEFAULT_EVIDENCE = REPOSITORY_ROOT / "tests/fixtures/chemdraw/application-evidence.json"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_GIT_REVISION = re.compile(r"^[0-9a-f]{40}$")
_FEATURE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")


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


def _read_json(path: Path) -> Any:
    try:
        with path.open(encoding="utf-8") as stream:
            return json.load(stream, object_pairs_hook=_reject_duplicate_keys)
    except (OSError, json.JSONDecodeError) as error:
        raise CorpusError(f"cannot read JSON file {path}: {error}") from error


def _mapping(value: object, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise CorpusError(f"{context} must be a JSON object")
    candidate = cast(dict[object, Any], value)
    if not all(isinstance(key, str) for key in candidate):
        raise CorpusError(f"{context} must use string keys")
    return cast(dict[str, Any], candidate)


def _exact_keys(value: dict[str, Any], expected: set[str], context: str) -> None:
    missing = expected - value.keys()
    extra = value.keys() - expected
    if missing or extra:
        parts: list[str] = []
        if missing:
            parts.append(f"missing {', '.join(sorted(missing))}")
        if extra:
            parts.append(f"unknown {', '.join(sorted(extra))}")
        raise CorpusError(f"{context}: {'; '.join(parts)}")


def _string(value: object, context: str, *, nullable: bool = False) -> str | None:
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not value.strip():
        raise CorpusError(
            f"{context} must be a non-empty string" + (" or null" if nullable else "")
        )
    return value


def _iso_date(value: object, context: str) -> str:
    text = _string(value, context)
    assert text is not None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise CorpusError(f"{context} must be an ISO date (YYYY-MM-DD)")
    try:
        date.fromisoformat(text)
    except ValueError as error:
        raise CorpusError(f"{context} must be an ISO date (YYYY-MM-DD)") from error
    return text


def _optional_contributor_date(value: object, context: str) -> str | None:
    """Validate a contributor-reported date, allowing explicit unknown as null.

    Acquisition and retrieval dates remain required. Only a source creation or
    export date supplied by a contributor can be unknown without blocking the
    fixture record.
    """
    if value is None:
        return None
    return _iso_date(value, context)


def _safe_repo_file(repository_root: Path, value: object, context: str) -> tuple[str, Path]:
    relative = _string(value, context)
    assert relative is not None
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


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_xml_root(path: Path) -> etree.Element:
    parser = etree.XMLParser(
        resolve_entities=False,
        load_dtd=False,
        no_network=True,
        recover=False,
        remove_blank_text=False,
        remove_comments=False,
        remove_pis=False,
        strip_cdata=False,
    )
    try:
        return etree.parse(str(path), parser).getroot()
    except (OSError, etree.XMLSyntaxError) as error:
        raise CorpusError(f"fixture is not safely parseable XML: {path}: {error}") from error


def _observed_features(root: etree.Element) -> set[str]:
    elements = [element for element in root.iter() if isinstance(element.tag, str)]
    observed: set[str] = set()
    if any(element.tag == "fragment" for element in elements):
        observed.add("molecule")
    if any(element.tag == "n" and element.get("NodeType") == "ElementList" for element in elements):
        observed.add("query-atom")
    if any(
        element.tag == "n" and element.get("Charge") not in {None, "0", "+0", "-0"}
        for element in elements
    ):
        observed.add("formal-charge")
    if any(element.tag == "n" and "ImplicitHydrogens" in element.attrib for element in elements):
        observed.add("implicit-hydrogen")
    if any(element.tag == "s" for element in elements):
        observed.add("rich-text")
    if any(element.tag == "graphic" for element in elements):
        observed.add("graphic")
    if any(
        element.tag == "fonttable" and any(child.tag == "font" for child in element)
        for element in elements
    ):
        observed.add("font-table")
    if any(
        element.tag == "colortable" and any(child.tag == "color" for child in element)
        for element in elements
    ):
        observed.add("color-table")
    return observed


def _validate_fixture(raw: object, index: int, repository_root: Path) -> CorpusFixture:
    context = f"fixtures[{index}]"
    entry = _mapping(raw, context)
    _exact_keys(
        entry,
        {
            "id",
            "file",
            "sha256",
            "application",
            "application_version",
            "platform",
            "application_metadata",
            "application_verification",
            "features",
            "feature_evidence",
            "provenance",
            "redistribution",
        },
        context,
    )

    fixture_id = _string(entry["id"], f"{context}.id")
    assert fixture_id is not None
    if not _FEATURE.fullmatch(fixture_id):
        raise CorpusError(f"{context}.id must be a lowercase hyphenated identifier")

    file, file_path = _safe_repo_file(repository_root, entry["file"], f"{context}.file")
    expected_hash = _string(entry["sha256"], f"{context}.sha256")
    assert expected_hash is not None
    if not _SHA256.fullmatch(expected_hash):
        raise CorpusError(f"{context}.sha256 must be a lowercase SHA-256 digest")
    actual_hash = _sha256(file_path)
    if actual_hash != expected_hash:
        raise CorpusError(
            f"{context}.sha256 mismatch for {file}: expected {expected_hash}, got {actual_hash}"
        )

    application = _string(entry["application"], f"{context}.application", nullable=True)
    application_version = _string(
        entry["application_version"], f"{context}.application_version", nullable=True
    )
    platform = _string(entry["platform"], f"{context}.platform", nullable=True)
    metadata = _mapping(entry["application_metadata"], f"{context}.application_metadata")
    _exact_keys(
        metadata,
        {"basis", "field", "independently_verified"},
        f"{context}.application_metadata",
    )
    basis = _string(metadata["basis"], f"{context}.application_metadata.basis")
    metadata_field = _string(
        metadata["field"], f"{context}.application_metadata.field", nullable=True
    )
    independently_verified = metadata["independently_verified"]
    if not isinstance(independently_verified, bool):
        raise CorpusError(f"{context}.application_metadata.independently_verified must be boolean")
    root = _safe_xml_root(file_path)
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

    verification = _mapping(
        entry["application_verification"], f"{context}.application_verification"
    )
    _exact_keys(verification, {"status", "evidence_ids"}, f"{context}.application_verification")
    verification_status = _string(
        verification["status"], f"{context}.application_verification.status"
    )
    if verification_status not in {"not-verified", "partial", "chemdraw-verified"}:
        raise CorpusError(f"{context}.application_verification.status is unsupported")
    raw_verification_ids = verification["evidence_ids"]
    if not isinstance(raw_verification_ids, list):
        raise CorpusError(f"{context}.application_verification.evidence_ids must be a list")
    verification_ids: list[str] = []
    for evidence_id in cast(list[object], raw_verification_ids):
        parsed_id = _string(evidence_id, f"{context}.application_verification.evidence_ids[]")
        assert parsed_id is not None
        if not _FEATURE.fullmatch(parsed_id) or parsed_id in verification_ids:
            raise CorpusError(
                f"{context}.application_verification.evidence_ids contains invalid or duplicate ids"
            )
        verification_ids.append(parsed_id)
    if verification_status == "not-verified" and verification_ids:
        raise CorpusError(f"{context} not-verified status cannot list evidence ids")
    if verification_status == "partial" and not verification_ids:
        raise CorpusError(f"{context} partial status requires at least one evidence id")
    if verification_status == "chemdraw-verified" and len(verification_ids) != 2:
        raise CorpusError(f"{context} chemdraw-verified status requires two evidence ids")

    raw_features = entry["features"]
    if not isinstance(raw_features, list) or not raw_features:
        raise CorpusError(f"{context}.features must be a non-empty list")
    features: list[str] = []
    for feature in cast(list[object], raw_features):
        name = _string(feature, f"{context}.features[]")
        assert name is not None
        if not _FEATURE.fullmatch(name):
            raise CorpusError(f"{context}.features contains invalid feature id {name!r}")
        if name in features:
            raise CorpusError(f"{context}.features contains duplicate feature {name!r}")
        features.append(name)
    elements = [element for element in root.iter() if isinstance(element.tag, str)]
    observed_features = _observed_features(root)
    known_features = {
        "molecule",
        "query-atom",
        "formal-charge",
        "implicit-hydrogen",
        "rich-text",
        "graphic",
        "font-table",
        "color-table",
    }
    claimed_known = set(features) & known_features
    if claimed_known != observed_features:
        raise CorpusError(
            f"{context}.features must include exactly the built-in XML observations; "
            f"missing={sorted(observed_features - claimed_known)}, "
            f"unobserved={sorted(claimed_known - observed_features)}"
        )
    curated_features = set(features) - known_features
    raw_feature_evidence = _mapping(entry["feature_evidence"], f"{context}.feature_evidence")
    if raw_feature_evidence.keys() != curated_features:
        raise CorpusError(
            f"{context}.feature_evidence keys must match curated feature labels "
            f"{sorted(curated_features)}"
        )
    for feature_name in sorted(curated_features):
        evidence_rows = raw_feature_evidence[feature_name]
        if not isinstance(evidence_rows, list) or not evidence_rows:
            raise CorpusError(f"{context}.feature_evidence.{feature_name} must be a non-empty list")
        for evidence_index, raw_evidence in enumerate(cast(list[object], evidence_rows)):
            evidence_context = f"{context}.feature_evidence.{feature_name}[{evidence_index}]"
            evidence = _mapping(raw_evidence, evidence_context)
            _exact_keys(evidence, {"tag", "attribute", "value", "description"}, evidence_context)
            tag = _string(evidence["tag"], f"{evidence_context}.tag")
            attribute = _string(
                evidence["attribute"], f"{evidence_context}.attribute", nullable=True
            )
            value = _string(evidence["value"], f"{evidence_context}.value", nullable=True)
            _string(evidence["description"], f"{evidence_context}.description")
            assert tag is not None
            if (attribute is None) != (value is None):
                raise CorpusError(
                    f"{evidence_context} attribute and value must both be set or null"
                )
            if not any(
                element.tag == tag and (attribute is None or element.get(attribute) == value)
                for element in elements
            ):
                raise CorpusError(f"{evidence_context} does not match any XML element")

    provenance = _mapping(entry["provenance"], f"{context}.provenance")
    origin = provenance.get("origin")
    if origin == "upstream-repository":
        _exact_keys(
            provenance,
            {"origin", "repository", "revision", "path", "url", "retrieved_on", "confidence"},
            f"{context}.provenance",
        )
        for key in ("repository", "path", "url"):
            _string(provenance[key], f"{context}.provenance.{key}")
        revision = _string(provenance["revision"], f"{context}.provenance.revision")
        assert revision is not None
        if not _GIT_REVISION.fullmatch(revision):
            raise CorpusError(f"{context}.provenance.revision must be a pinned 40-character commit")
        source_path = _string(provenance["path"], f"{context}.provenance.path")
        source_url = _string(provenance["url"], f"{context}.provenance.url")
        assert source_path is not None and source_url is not None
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
        _iso_date(provenance["retrieved_on"], f"{context}.provenance.retrieved_on")
        if provenance["confidence"] != "pinned-source-copy":
            raise CorpusError(f"{context}.provenance.confidence must be pinned-source-copy")
    elif origin == "chemdraw-export":
        _exact_keys(
            provenance,
            {"origin", "creator", "exported_on", "acquired_on", "source_description", "confidence"},
            f"{context}.provenance",
        )
        for key in ("creator", "source_description"):
            _string(provenance[key], f"{context}.provenance.{key}")
        if application is None:
            raise CorpusError(f"{context} ChemDraw export requires a known application name")
        _optional_contributor_date(provenance["exported_on"], f"{context}.provenance.exported_on")
        _iso_date(provenance["acquired_on"], f"{context}.provenance.acquired_on")
        if provenance["confidence"] != "contributor-reported-export":
            raise CorpusError(
                f"{context}.provenance.confidence must be contributor-reported-export"
            )
        if basis not in {"embedded-metadata", "contributor-attestation"}:
            raise CorpusError(
                f"{context} ChemDraw export needs a documented application metadata basis"
            )
    elif origin == "user-authored":
        _exact_keys(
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
            _string(provenance[key], f"{context}.provenance.{key}")
        _optional_contributor_date(provenance["authored_on"], f"{context}.provenance.authored_on")
        _iso_date(provenance["acquired_on"], f"{context}.provenance.acquired_on")
        rights_holder = _string(
            provenance["rights_holder"], f"{context}.provenance.rights_holder", nullable=True
        )
        rights_basis = _string(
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
    else:
        raise CorpusError(f"{context}.provenance.origin is unsupported: {origin!r}")

    redistribution = _mapping(entry["redistribution"], f"{context}.redistribution")
    _exact_keys(
        redistribution,
        {"status", "license", "notice_file", "basis"},
        f"{context}.redistribution",
    )
    status = _string(redistribution["status"], f"{context}.redistribution.status")
    if status not in {"permitted-under-source-project-license", "restricted", "unknown"}:
        raise CorpusError(f"{context}.redistribution.status is unsupported: {status!r}")
    _string(redistribution["basis"], f"{context}.redistribution.basis")
    license_name = _string(
        redistribution["license"], f"{context}.redistribution.license", nullable=True
    )
    notice = redistribution["notice_file"]
    if status == "permitted-under-source-project-license":
        if license_name is None:
            raise CorpusError(f"{context}.redistribution.license is required for permitted status")
        _safe_repo_file(repository_root, notice, f"{context}.redistribution.notice_file")
    elif license_name is not None or notice is not None:
        raise CorpusError(
            f"{context}.redistribution license and notice must be null unless status is permitted"
        )

    return CorpusFixture(
        fixture_id=fixture_id,
        file=file,
        sha256=expected_hash,
        application=application,
        application_version=application_version,
        platform=platform,
        features=tuple(features),
        application_metadata_basis=basis,
        independently_verified=independently_verified,
        verification_status=verification_status,
        verification_evidence_ids=tuple(verification_ids),
    )


def load_corpus(
    manifest_path: Path = DEFAULT_MANIFEST,
    *,
    repository_root: Path = REPOSITORY_ROOT,
    validate_application_evidence: bool = True,
) -> Corpus:
    """Load and fully validate the manifest, file hashes, and provenance."""
    resolved_root = repository_root.resolve()
    resolved_manifest = manifest_path.resolve()
    try:
        resolved_manifest.relative_to(resolved_root)
    except ValueError as error:
        raise CorpusError("manifest must be located inside the repository root") from error
    data = _mapping(_read_json(resolved_manifest), "manifest")
    _exact_keys(data, {"schema_version", "fixtures"}, "manifest")
    if data["schema_version"] != 1:
        raise CorpusError("manifest.schema_version must be 1")
    raw_fixtures = data["fixtures"]
    if not isinstance(raw_fixtures, list):
        raise CorpusError("manifest.fixtures must be a list")
    fixtures: list[CorpusFixture] = []
    ids: set[str] = set()
    files: set[str] = set()
    for index, raw in enumerate(cast(list[object], raw_fixtures)):
        fixture = _validate_fixture(raw, index, resolved_root)
        if fixture.fixture_id in ids:
            raise CorpusError(f"duplicate fixture id: {fixture.fixture_id}")
        if fixture.file in files:
            raise CorpusError(f"duplicate fixture path: {fixture.file}")
        ids.add(fixture.fixture_id)
        files.add(fixture.file)
        fixtures.append(fixture)
    corpus = Corpus(resolved_manifest, resolved_root, tuple(fixtures))
    if validate_application_evidence:
        validate_evidence(
            resolved_manifest.parent / "application-evidence.json",
            repository_root=resolved_root,
            corpus=corpus,
        )
    return corpus


def build_indexes(corpus: Corpus) -> tuple[dict[str, object], dict[str, object]]:
    """Build deterministic version and feature indexes from the canonical manifest."""
    versions: dict[str, list[str]] = {}
    features: dict[str, list[str]] = {}
    for fixture in corpus.fixtures:
        if fixture.application is None or fixture.application_version is None:
            version = "unknown"
        else:
            version = f"{fixture.application} {fixture.application_version}"
        versions.setdefault(version, []).append(fixture.fixture_id)
        for feature in fixture.features:
            features.setdefault(feature, []).append(fixture.fixture_id)
    version_index: dict[str, object] = {
        "schema_version": 1,
        "versions": {key: versions[key] for key in sorted(versions)},
    }
    feature_index: dict[str, object] = {
        "schema_version": 1,
        "features": {key: features[key] for key in sorted(features)},
    }
    return version_index, feature_index


def _encoded_json(value: Mapping[str, object]) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def update_indexes(corpus: Corpus, *, check_only: bool = False) -> None:
    version_index, feature_index = build_indexes(corpus)
    files = (
        (corpus.manifest_path.parent / "versions/index.json", version_index),
        (corpus.manifest_path.parent / "features/index.json", feature_index),
    )
    for path, contents in files:
        expected = _encoded_json(contents)
        if check_only:
            if not path.is_file() or path.read_bytes() != expected:
                raise CorpusError(f"generated index is stale: {path}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(expected)


def validate_evidence(
    evidence_path: Path = DEFAULT_EVIDENCE,
    *,
    repository_root: Path = REPOSITORY_ROOT,
    corpus: Corpus | None = None,
) -> int:
    """Validate application evidence records and the hashes of referenced artifacts."""
    root = repository_root.resolve()
    evidence_file = evidence_path.resolve()
    try:
        evidence_file.relative_to(root)
    except ValueError as error:
        raise CorpusError("evidence manifest must be located inside the repository root") from error
    if corpus is None:
        manifest_path = root / "tests/fixtures/chemdraw/manifest.json"
        corpus = load_corpus(
            manifest_path,
            repository_root=root,
            validate_application_evidence=False,
        )
    data = _mapping(_read_json(evidence_file), "application evidence")
    _exact_keys(data, {"schema_version", "evidence"}, "application evidence")
    if data["schema_version"] != 1:
        raise CorpusError("application evidence schema_version must be 1")
    entries = data["evidence"]
    if not isinstance(entries, list):
        raise CorpusError("application evidence.evidence must be a list")
    entries = cast(list[object], entries)
    seen: set[str] = set()
    fixture_by_id = {fixture.fixture_id: fixture for fixture in corpus.fixtures}
    records_by_fixture: dict[str, list[dict[str, Any]]] = {}
    for index, raw in enumerate(entries):
        context = f"evidence[{index}]"
        entry = _mapping(raw, context)
        _exact_keys(
            entry,
            {
                "id",
                "fixture_id",
                "scenario",
                "outcome",
                "application",
                "version",
                "platform",
                "date",
                "source_sha256",
                "candidate_manifest",
                "input_file",
                "input_sha256",
                "output_file",
                "output_sha256",
                "operation",
                "observation",
                "artifact",
            },
            context,
        )
        evidence_id = _string(entry["id"], f"{context}.id")
        assert evidence_id is not None
        if not _FEATURE.fullmatch(evidence_id) or evidence_id in seen:
            raise CorpusError(f"{context}.id is invalid or duplicated: {evidence_id!r}")
        seen.add(evidence_id)
        fixture_id = _string(entry["fixture_id"], f"{context}.fixture_id")
        assert fixture_id is not None
        fixture = fixture_by_id.get(fixture_id)
        if fixture is None:
            raise CorpusError(f"{context}.fixture_id does not identify a corpus manifest entry")
        if entry["scenario"] not in {"zero-edit-save-reopen", "controlled-edit-save-reopen"}:
            raise CorpusError(f"{context}.scenario is unsupported")
        if entry["outcome"] not in {"passed", "failed"}:
            raise CorpusError(f"{context}.outcome must be passed or failed")
        for key in ("application", "version", "platform", "operation", "observation"):
            _string(entry[key], f"{context}.{key}")
        _iso_date(entry["date"], f"{context}.date")
        source_hash = _string(entry["source_sha256"], f"{context}.source_sha256")
        assert source_hash is not None
        if source_hash != fixture.sha256:
            raise CorpusError(f"{context}.source_sha256 does not match fixture {fixture_id}")
        candidate_manifest_rel, candidate_manifest_path = _safe_repo_file(
            root, entry["candidate_manifest"], f"{context}.candidate_manifest"
        )
        input_rel, input_path = _safe_repo_file(root, entry["input_file"], f"{context}.input_file")
        _, output_path = _safe_repo_file(root, entry["output_file"], f"{context}.output_file")
        input_hash = _string(entry["input_sha256"], f"{context}.input_sha256")
        output_hash = _string(entry["output_sha256"], f"{context}.output_sha256")
        assert input_hash is not None and output_hash is not None
        if not _SHA256.fullmatch(input_hash) or _sha256(input_path) != input_hash:
            raise CorpusError(f"{context}.input_sha256 does not match input_file")
        if not _SHA256.fullmatch(output_hash) or _sha256(output_path) != output_hash:
            raise CorpusError(f"{context}.output_sha256 does not match output_file")

        candidate_data = _mapping(
            _read_json(candidate_manifest_path), f"{context}.candidate_manifest"
        )
        _exact_keys(
            candidate_data,
            {
                "schema_version",
                "fixture_id",
                "source_file",
                "source_sha256",
                "application_evidence",
                "candidates",
            },
            f"{context}.candidate_manifest",
        )
        if (
            candidate_data["schema_version"] != 1
            or candidate_data["fixture_id"] != fixture.fixture_id
            or candidate_data["source_file"] != fixture.file
            or candidate_data["source_sha256"] != fixture.sha256
            or candidate_data["application_evidence"] is not False
        ):
            raise CorpusError(
                f"{context}.candidate_manifest does not describe the linked source fixture"
            )
        if PurePosixPath(candidate_manifest_rel).parent != PurePosixPath(input_rel).parent:
            raise CorpusError(f"{context}.candidate_manifest must be beside its prepared input")
        raw_candidates = candidate_data["candidates"]
        if not isinstance(raw_candidates, list):
            raise CorpusError(f"{context}.candidate_manifest.candidates must be a list")
        matching_candidates: list[dict[str, Any]] = []
        for candidate in cast(list[object], raw_candidates):
            candidate_entry = _mapping(candidate, f"{context}.candidate_manifest.candidates[]")
            _exact_keys(candidate_entry, {"scenario", "file", "sha256", "operation"}, context)
            if candidate_entry["scenario"] == entry["scenario"]:
                matching_candidates.append(candidate_entry)
        if len(matching_candidates) != 1:
            raise CorpusError(f"{context} has no unique prepared candidate for its scenario")
        prepared = matching_candidates[0]
        if prepared["file"] != PurePosixPath(input_rel).name or prepared["sha256"] != input_hash:
            raise CorpusError(
                f"{context}.input_file is not the candidate recorded by candidate_manifest"
            )

        try:
            CDXMLDocument.from_file(input_path)
            CDXMLDocument.from_file(output_path)
        except (CDXMLError, OSError) as error:
            raise CorpusError(f"{context} input/output must both parse as CDXML") from error
        artifact = entry["artifact"]
        if artifact is not None:
            artifact_data = _mapping(artifact, f"{context}.artifact")
            _exact_keys(artifact_data, {"file", "sha256"}, f"{context}.artifact")
            _, artifact_path = _safe_repo_file(
                root, artifact_data["file"], f"{context}.artifact.file"
            )
            expected_hash = _string(artifact_data["sha256"], f"{context}.artifact.sha256")
            assert expected_hash is not None
            if not _SHA256.fullmatch(expected_hash) or _sha256(artifact_path) != expected_hash:
                raise CorpusError(f"{context}.artifact.sha256 does not match artifact.file")
        records_by_fixture.setdefault(fixture_id, []).append(entry)

    for fixture in corpus.fixtures:
        records = records_by_fixture.get(fixture.fixture_id, [])
        record_ids = {record["id"] for record in records}
        scenarios = {record["scenario"] for record in records}
        if record_ids != set(fixture.verification_evidence_ids):
            raise CorpusError(
                f"fixture {fixture.fixture_id} verification evidence IDs "
                "do not match validated records"
            )
        if fixture.verification_status == "not-verified":
            if records:
                raise CorpusError(
                    f"fixture {fixture.fixture_id} has evidence records but remains not-verified"
                )
            continue
        if any(str(record["application"]).casefold() != "chemdraw" for record in records):
            raise CorpusError(
                f"fixture {fixture.fixture_id} ChemDraw verification records must name ChemDraw"
            )
        outcomes = {record["outcome"] for record in records}
        all_scenarios = {"zero-edit-save-reopen", "controlled-edit-save-reopen"}
        if (
            fixture.verification_status == "partial"
            and scenarios == all_scenarios
            and outcomes == {"passed"}
        ):
            raise CorpusError(
                f"fixture {fixture.fixture_id} has both required scenarios and "
                "should be chemdraw-verified"
            )
        if fixture.verification_status == "chemdraw-verified" and (
            scenarios != all_scenarios or len(records) != 2 or outcomes != {"passed"}
        ):
            raise CorpusError(
                f"fixture {fixture.fixture_id} requires passing zero-edit and "
                "controlled-edit records"
            )
    return len(entries)


def prepare_candidates(
    corpus: Corpus,
    fixture_id: str,
    output_dir: Path,
    *,
    overwrite: bool = False,
) -> tuple[Path, Path, Path]:
    """Write zero-edit and controlled-edit candidates for an application check.

    The generated metadata explicitly labels these as candidates, not evidence.
    """
    fixture = next((item for item in corpus.fixtures if item.fixture_id == fixture_id), None)
    if fixture is None:
        raise CorpusError(f"unknown fixture id: {fixture_id}")
    source_path = corpus.repository_root / fixture.file
    output_dir.mkdir(parents=True, exist_ok=True)
    zero_path = output_dir / f"{fixture_id}.zero-edit.cdxml"
    controlled_path = output_dir / f"{fixture_id}.controlled-edit.cdxml"
    metadata_path = output_dir / f"{fixture_id}.candidates.json"
    targets = (zero_path, controlled_path, metadata_path)
    if not overwrite:
        existing = [str(path) for path in targets if path.exists()]
        if existing:
            raise CorpusError(f"candidate output already exists: {', '.join(existing)}")

    zero_document = CDXMLDocument.from_file(source_path)
    zero_bytes = zero_document.to_string().encode("utf-8")
    controlled_document = CDXMLDocument.from_file(source_path)
    try:
        node = controlled_document.pages[0].fragments[0].nodes[0]
        position = node.position
        if position is None:
            raise CorpusError("selected fixture's first node has no position for controlled edit")
        node.position = Point2D(position.x + 1.0, position.y)
    except (CDXMLError, IndexError, AttributeError, TypeError) as error:
        raise CorpusError("selected fixture has no editable first page/fragment/node") from error
    controlled_bytes = controlled_document.to_string().encode("utf-8")

    zero_path.write_bytes(zero_bytes)
    controlled_path.write_bytes(controlled_bytes)
    metadata = {
        "schema_version": 1,
        "fixture_id": fixture_id,
        "source_file": fixture.file,
        "source_sha256": fixture.sha256,
        "application_evidence": False,
        "candidates": [
            {
                "scenario": "zero-edit-save-reopen",
                "file": zero_path.name,
                "sha256": hashlib.sha256(zero_bytes).hexdigest(),
                "operation": "Parse with CDXML-OM and serialize without typed edits.",
            },
            {
                "scenario": "controlled-edit-save-reopen",
                "file": controlled_path.name,
                "sha256": hashlib.sha256(controlled_bytes).hexdigest(),
                "operation": "Move the first node 1.0 CDXML coordinate unit along +x.",
            },
        ],
    }
    metadata_path.write_bytes(_encoded_json(metadata))
    return zero_path, controlled_path, metadata_path


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser(
        "validate", help="validate manifest, hashes, indexes, and evidence"
    )
    validate_parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    validate_parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE)

    index_parser = subparsers.add_parser("index", help="regenerate version and feature indexes")
    index_parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    index_parser.add_argument(
        "--check", action="store_true", help="check generated indexes without writing"
    )

    evidence_parser = subparsers.add_parser(
        "validate-evidence", help="validate application evidence and hashes"
    )
    evidence_parser.add_argument("--file", type=Path, default=DEFAULT_EVIDENCE)
    evidence_parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)

    prepare_parser = subparsers.add_parser(
        "prepare-candidates", help="prepare zero-edit and controlled-edit ChemDraw candidates"
    )
    prepare_parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    prepare_parser.add_argument("--fixture", required=True)
    prepare_parser.add_argument("--output-dir", type=Path, required=True)
    prepare_parser.add_argument(
        "--force", action="store_true", help="replace candidate files with matching names"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command in {"validate", "validate-evidence"}:
            corpus = load_corpus(args.manifest, validate_application_evidence=False)
            evidence_path = args.evidence if args.command == "validate" else args.file
            count = validate_evidence(evidence_path, corpus=corpus)
            print(f"Valid application evidence records: {count}")
            print("The validator checks metadata and hashes; it cannot observe ChemDraw execution.")
            if args.command == "validate-evidence":
                return 0
            update_indexes(corpus, check_only=True)
            print(f"Valid corpus fixtures: {len(corpus.fixtures)}")
            if count == 0:
                print("No ChemDraw application verification evidence is registered.")
            return 0

        corpus = load_corpus(args.manifest)
        if args.command == "index":
            update_indexes(corpus, check_only=args.check)
            verb = "checked" if args.check else "updated"
            print(f"{verb} indexes for {len(corpus.fixtures)} corpus fixtures")
            return 0
        if args.command == "prepare-candidates":
            paths = prepare_candidates(corpus, args.fixture, args.output_dir, overwrite=args.force)
            print("Prepared candidate files (not application evidence):")
            for path in paths:
                print(path)
            return 0
        raise CorpusError(f"unsupported command: {args.command}")
    except (CorpusError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
