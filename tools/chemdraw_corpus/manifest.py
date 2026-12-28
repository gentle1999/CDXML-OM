"""Read source fixture records independently of application test results."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

from lxml import etree

from .attribution import application_metadata, check_attribution
from .features import check_features
from .records import (
    FEATURE,
    SHA256,
    Corpus,
    CorpusError,
    CorpusFixture,
    exact_keys,
    mapping,
    read_json,
    safe_repo_file,
    sha256,
    string,
)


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


def _verification(entry: dict[str, Any], context: str) -> tuple[str, tuple[str, ...]]:
    verification = mapping(entry["application_verification"], f"{context}.application_verification")
    exact_keys(verification, {"status", "evidence_ids"}, f"{context}.application_verification")
    verification_status = string(
        verification["status"], f"{context}.application_verification.status"
    )
    if verification_status not in {"not-verified", "partial", "chemdraw-verified"}:
        raise CorpusError(f"{context}.application_verification.status is unsupported")
    raw_verification_ids = verification["evidence_ids"]
    if not isinstance(raw_verification_ids, list):
        raise CorpusError(f"{context}.application_verification.evidence_ids must be a list")
    verification_ids: list[str] = []
    for evidence_id in cast(list[object], raw_verification_ids):
        parsed_id = string(evidence_id, f"{context}.application_verification.evidence_ids[]")
        if not FEATURE.fullmatch(parsed_id) or parsed_id in verification_ids:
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

    return verification_status, tuple(verification_ids)


def _validate_fixture(raw: object, index: int, repository_root: Path) -> CorpusFixture:
    context = f"fixtures[{index}]"
    entry = mapping(raw, context)
    exact_keys(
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

    fixture_id = string(entry["id"], f"{context}.id")
    if not FEATURE.fullmatch(fixture_id):
        raise CorpusError(f"{context}.id must be a lowercase hyphenated identifier")

    file, file_path = safe_repo_file(repository_root, entry["file"], f"{context}.file")
    expected_hash = string(entry["sha256"], f"{context}.sha256")
    if not SHA256.fullmatch(expected_hash):
        raise CorpusError(f"{context}.sha256 must be a lowercase SHA-256 digest")
    actual_hash = sha256(file_path)
    if actual_hash != expected_hash:
        raise CorpusError(
            f"{context}.sha256 mismatch for {file}: expected {expected_hash}, got {actual_hash}"
        )

    root = _safe_xml_root(file_path)
    metadata = application_metadata(entry, context, root)
    status, ids = _verification(entry, context)
    features = check_features(entry, context, root)
    check_attribution(entry, context, metadata, repository_root, root, actual_hash)
    return CorpusFixture(
        fixture_id=fixture_id,
        file=file,
        sha256=expected_hash,
        application=metadata.name,
        application_version=metadata.version,
        platform=metadata.platform,
        features=features,
        application_metadata_basis=metadata.basis,
        independently_verified=metadata.independently_verified,
        verification_status=status,
        verification_evidence_ids=ids,
    )


def read_manifest(manifest_path: Path, repository_root: Path) -> Corpus:
    resolved_root = repository_root.resolve()
    resolved_manifest = manifest_path.resolve()
    try:
        resolved_manifest.relative_to(resolved_root)
    except ValueError as error:
        raise CorpusError("manifest must be located inside the repository root") from error
    data = mapping(read_json(resolved_manifest), "manifest")
    exact_keys(data, {"schema_version", "fixtures"}, "manifest")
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
    return Corpus(resolved_manifest, resolved_root, tuple(fixtures))
