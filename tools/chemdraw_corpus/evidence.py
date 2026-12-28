"""Link application results to checked input files, outputs and prepared candidates."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, cast

from cdxml_om import CDXMLDocument
from cdxml_om.core.errors import CDXMLError

from .manifest import read_manifest
from .records import (
    DEFAULT_EVIDENCE,
    FEATURE,
    REPOSITORY_ROOT,
    CheckedFile,
    Corpus,
    CorpusError,
    CorpusFixture,
    exact_keys,
    iso_date,
    mapping,
    read_json,
    safe_repo_file,
    string,
)


@dataclass(frozen=True, slots=True)
class Evidence:
    id: str
    application: str
    scenario: str
    outcome: str


def _check_candidate(
    entry: dict[str, Any],
    context: str,
    root: Path,
    fixture: CorpusFixture,
    prepared_input: CheckedFile,
) -> None:
    candidate_manifest_rel, candidate_manifest_path = safe_repo_file(
        root, entry["candidate_manifest"], f"{context}.candidate_manifest"
    )
    candidate_data = mapping(read_json(candidate_manifest_path), f"{context}.candidate_manifest")
    exact_keys(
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
    if (
        PurePosixPath(candidate_manifest_rel).parent
        != PurePosixPath(prepared_input.relative).parent
    ):
        raise CorpusError(f"{context}.candidate_manifest must be beside its prepared input")
    raw_candidates = candidate_data["candidates"]
    if not isinstance(raw_candidates, list):
        raise CorpusError(f"{context}.candidate_manifest.candidates must be a list")
    matching_candidates: list[dict[str, Any]] = []
    for candidate in cast(list[object], raw_candidates):
        candidate_entry = mapping(candidate, f"{context}.candidate_manifest.candidates[]")
        exact_keys(candidate_entry, {"scenario", "file", "sha256", "operation"}, context)
        if candidate_entry["scenario"] == entry["scenario"]:
            matching_candidates.append(candidate_entry)
    if len(matching_candidates) != 1:
        raise CorpusError(f"{context} has no unique prepared candidate for its scenario")
    prepared = matching_candidates[0]
    if (
        prepared["file"] != PurePosixPath(prepared_input.relative).name
        or prepared["sha256"] != prepared_input.digest
    ):
        raise CorpusError(
            f"{context}.input_file is not the candidate recorded by candidate_manifest"
        )


def _check_files(entry: dict[str, Any], context: str, root: Path, fixture: CorpusFixture) -> None:
    source = CheckedFile.read(root, entry, context, file_key="input_file", hash_key="input_sha256")
    output = CheckedFile.read(
        root, entry, context, file_key="output_file", hash_key="output_sha256"
    )
    _check_candidate(entry, context, root, fixture, source)
    try:
        CDXMLDocument.from_file(source.path)
        CDXMLDocument.from_file(output.path)
    except (CDXMLError, OSError) as error:
        raise CorpusError(f"{context} input/output must both parse as CDXML") from error
    artifact = entry["artifact"]
    if artifact is not None:
        artifact_data = mapping(artifact, f"{context}.artifact")
        exact_keys(artifact_data, {"file", "sha256"}, f"{context}.artifact")
        CheckedFile.read(root, artifact_data, f"{context}.artifact")


def _check_record(
    raw: object, index: int, root: Path, fixture_by_id: dict[str, CorpusFixture], seen: set[str]
) -> tuple[str, Evidence]:
    context = f"evidence[{index}]"
    entry = mapping(raw, context)
    exact_keys(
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
    evidence_id = string(entry["id"], f"{context}.id")
    if not FEATURE.fullmatch(evidence_id) or evidence_id in seen:
        raise CorpusError(f"{context}.id is invalid or duplicated: {evidence_id!r}")
    seen.add(evidence_id)
    fixture_id = string(entry["fixture_id"], f"{context}.fixture_id")
    fixture = fixture_by_id.get(fixture_id)
    if fixture is None:
        raise CorpusError(f"{context}.fixture_id does not identify a corpus manifest entry")
    if entry["scenario"] not in {"zero-edit-save-reopen", "controlled-edit-save-reopen"}:
        raise CorpusError(f"{context}.scenario is unsupported")
    if entry["outcome"] not in {"passed", "failed"}:
        raise CorpusError(f"{context}.outcome must be passed or failed")
    for key in ("application", "version", "platform", "operation", "observation"):
        string(entry[key], f"{context}.{key}")
    iso_date(entry["date"], f"{context}.date")
    source_hash = string(entry["source_sha256"], f"{context}.source_sha256")
    if source_hash != fixture.sha256:
        raise CorpusError(f"{context}.source_sha256 does not match fixture {fixture_id}")
    _check_files(entry, context, root, fixture)
    return fixture_id, Evidence(
        evidence_id, entry["application"], entry["scenario"], entry["outcome"]
    )


def _check_scenarios(fixture: CorpusFixture, records: list[Evidence]) -> None:
    record_ids = {record.id for record in records}
    scenarios = {record.scenario for record in records}
    if record_ids != set(fixture.verification_evidence_ids):
        raise CorpusError(
            f"fixture {fixture.fixture_id} verification evidence IDs do not match validated records"
        )
    if fixture.verification_status == "not-verified":
        if records:
            raise CorpusError(
                f"fixture {fixture.fixture_id} has evidence records but remains not-verified"
            )
        return
    if any(str(record.application).casefold() != "chemdraw" for record in records):
        raise CorpusError(
            f"fixture {fixture.fixture_id} ChemDraw verification records must name ChemDraw"
        )
    outcomes = {record.outcome for record in records}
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
            f"fixture {fixture.fixture_id} requires passing zero-edit and controlled-edit records"
        )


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
        corpus = read_manifest(manifest_path, root)
    data = mapping(read_json(evidence_file), "application evidence")
    exact_keys(data, {"schema_version", "evidence"}, "application evidence")
    if data["schema_version"] != 1:
        raise CorpusError("application evidence schema_version must be 1")
    entries = data["evidence"]
    if not isinstance(entries, list):
        raise CorpusError("application evidence.evidence must be a list")
    entries = cast(list[object], entries)
    seen: set[str] = set()
    fixture_by_id = {fixture.fixture_id: fixture for fixture in corpus.fixtures}
    records_by_fixture: dict[str, list[Evidence]] = {}
    for index, raw in enumerate(entries):
        fixture_id, record = _check_record(raw, index, root, fixture_by_id, seen)
        records_by_fixture.setdefault(fixture_id, []).append(record)
    for fixture in corpus.fixtures:
        _check_scenarios(fixture, records_by_fixture.get(fixture.fixture_id, []))
    return len(entries)
