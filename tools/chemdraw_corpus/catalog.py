"""Join the fixture manifest and application evidence and derive lookup indexes."""

from __future__ import annotations

from pathlib import Path

from .evidence import validate_evidence
from .manifest import read_manifest
from .records import DEFAULT_MANIFEST, REPOSITORY_ROOT, Corpus, CorpusError, encoded_json


def load_corpus(
    manifest_path: Path = DEFAULT_MANIFEST,
    *,
    repository_root: Path = REPOSITORY_ROOT,
    validate_application_evidence: bool = True,
) -> Corpus:
    """Load and fully validate the manifest, file hashes, and provenance."""
    corpus = read_manifest(manifest_path, repository_root)
    if validate_application_evidence:
        validate_evidence(
            corpus.manifest_path.parent / "application-evidence.json",
            repository_root=corpus.repository_root,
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


def update_indexes(corpus: Corpus, *, check_only: bool = False) -> None:
    version_index, feature_index = build_indexes(corpus)
    files = (
        (corpus.manifest_path.parent / "versions/index.json", version_index),
        (corpus.manifest_path.parent / "features/index.json", feature_index),
    )
    for path, contents in files:
        expected = encoded_json(contents)
        if check_only:
            if not path.is_file() or path.read_bytes() != expected:
                raise CorpusError(f"generated index is stale: {path}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(expected)
