"""Manifest, preservation, mutation, and evidence checks for the external corpus."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from lxml import etree
from tools.chemdraw_corpus import (
    CorpusError,
    load_corpus,
    main,
    prepare_candidates,
    update_indexes,
    validate_evidence,
)

from cdxml_om import CDXMLDocument, Point2D

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "tests/fixtures/chemdraw/manifest.json"
EVIDENCE = ROOT / "tests/fixtures/chemdraw/application-evidence.json"
CORPUS = load_corpus(MANIFEST, repository_root=ROOT)


def _safe_tree(source: bytes) -> etree._ElementTree:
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
    return etree.parse(BytesIO(source), parser)


def _fingerprint(
    element: etree._Element, *, ignore_first_node_position: bool = False
) -> tuple[object, ...]:
    if isinstance(element, etree._Comment):
        tag = "#comment"
    elif isinstance(element, etree._ProcessingInstruction):
        tag = f"#pi:{element.target}"
    elif isinstance(element, etree._Entity):
        tag = f"#entity:{element.name}"
    else:
        tag = element.tag
    attributes = dict(element.attrib)
    if ignore_first_node_position and tag == "n" and attributes.get("id") == "22":
        attributes.pop("p", None)
    return (
        tag,
        tuple(sorted(attributes.items())),
        element.text,
        element.tail,
        tuple(
            _fingerprint(child, ignore_first_node_position=ignore_first_node_position)
            for child in element
        ),
    )


def _document_fingerprint(
    tree: etree._ElementTree, *, ignore_first_node_position: bool = False
) -> tuple[object, ...]:
    info = tree.docinfo
    dtd = info.internalDTD
    entities = (
        ()
        if dtd is None
        else tuple(
            sorted(
                (
                    entity.name,
                    entity.content,
                    entity.orig,
                    entity.system_url,
                )
                for entity in dtd.iterentities()
            )
        )
    )
    preceding: list[tuple[object, ...]] = []
    sibling = tree.getroot().getprevious()
    while sibling is not None:
        preceding.append(_fingerprint(sibling))
        sibling = sibling.getprevious()
    preceding.reverse()
    following: list[tuple[object, ...]] = []
    sibling = tree.getroot().getnext()
    while sibling is not None:
        following.append(_fingerprint(sibling))
        sibling = sibling.getnext()
    doctype = (info.doctype, info.root_name, info.public_id, info.system_url, entities)
    return (
        doctype,
        tuple(preceding),
        _fingerprint(tree.getroot(), ignore_first_node_position=ignore_first_node_position),
        tuple(following),
    )


def test_structural_fingerprint_includes_entity_names_and_top_level_nodes() -> None:
    first = _safe_tree(
        b'<?before first?><!DOCTYPE CDXML [<!ENTITY one "same">]>'
        b"<CDXML>&one;</CDXML><!--after--><?after first?>"
    )
    other_entity = _safe_tree(
        b'<?before first?><!DOCTYPE CDXML [<!ENTITY two "same">]>'
        b"<CDXML>&two;</CDXML><!--after--><?after first?>"
    )
    other_pi = _safe_tree(
        b'<?before second?><!DOCTYPE CDXML [<!ENTITY one "same">]>'
        b"<CDXML>&one;</CDXML><!--after--><?after first?>"
    )
    other_post_node = _safe_tree(
        b'<?before first?><!DOCTYPE CDXML [<!ENTITY one "same">]>'
        b"<CDXML>&one;</CDXML><!--changed--><?after first?>"
    )
    assert _fingerprint(first.getroot()) != _fingerprint(other_entity.getroot())
    assert _document_fingerprint(first) != _document_fingerprint(other_pi)
    assert _document_fingerprint(first) != _document_fingerprint(other_post_node)


@pytest.mark.parametrize("fixture", CORPUS.fixtures, ids=lambda fixture: fixture.fixture_id)
def test_every_registered_source_fixture_survives_two_structural_round_trips(fixture: Any) -> None:
    source_path = ROOT / fixture.file
    source_tree = _safe_tree(source_path.read_bytes())
    source_fingerprint = _document_fingerprint(source_tree)

    document = CDXMLDocument.from_file(source_path)
    first_output = document.to_string()
    reparsed = CDXMLDocument.from_string(first_output)
    second_output = reparsed.to_string()

    first_tree = _safe_tree(first_output.encode("utf-8"))
    second_tree = _safe_tree(second_output.encode("utf-8"))
    assert _document_fingerprint(first_tree) == source_fingerprint
    assert _document_fingerprint(second_tree) == source_fingerprint


def test_source_application_metadata_is_not_independent_chemdraw_verification() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    entries = {entry["id"]: entry for entry in manifest["fixtures"]}
    for fixture_id in ("atom-query", "mol1"):
        entry = entries[fixture_id]
        assert entry["application"] == "ChemDraw"
        assert entry["application_version"] == "6.0.1"
        assert entry["platform"] is None
        assert entry["application_metadata"] == {
            "basis": "embedded-metadata",
            "field": "CreationProgram",
            "independently_verified": False,
        }
    assert validate_evidence(EVIDENCE, repository_root=ROOT) == sum(
        len(fixture.verification_evidence_ids) for fixture in CORPUS.fixtures
    )


def test_embedded_metadata_alone_leaves_a_fixture_unverified(tmp_path: Path) -> None:
    root, path, _ = _temporary_manifest(tmp_path)
    corpus = load_corpus(path, repository_root=root)
    fixture = corpus.fixtures[0]
    assert fixture.application_metadata_basis == "embedded-metadata"
    assert fixture.independently_verified is False
    assert fixture.verification_status == "not-verified"
    assert validate_evidence(path.with_name("application-evidence.json"), repository_root=root) == 0


def test_controlled_typed_edit_reloads_and_preserves_other_source_structure() -> None:
    source_path = ROOT / "tests/fixtures/corpus/mol1.cdxml"
    source_tree = _safe_tree(source_path.read_bytes())
    source_root = source_tree.getroot()
    original_position = source_root.xpath(".//n[@id='22']")[0].get("p")
    assert original_position == "131.35 270"

    document = CDXMLDocument.from_file(source_path)
    document.auto_layout = False  # Exercise the single-coordinate edit mode.
    node = document.pages[0].fragments[0].nodes[0]
    position = node.position
    assert position == Point2D(131.35, 270.0)
    node.position = Point2D(position.x + 1.0, position.y)

    changed = document.to_string()
    restored = CDXMLDocument.from_string(changed)
    restored_node = restored.pages[0].fragments[0].nodes[0]
    assert restored_node.position == Point2D(132.35, 270.0)

    changed_tree = _safe_tree(restored.to_string().encode("utf-8"))
    assert _document_fingerprint(
        changed_tree, ignore_first_node_position=True
    ) == _document_fingerprint(source_tree, ignore_first_node_position=True)


def test_candidate_preparation_writes_two_non_evidence_files(tmp_path: Path) -> None:
    zero_edit, controlled_edit, metadata_path = prepare_candidates(
        CORPUS, "mol1", tmp_path / "prepared"
    )
    assert zero_edit.is_file()
    assert controlled_edit.is_file()
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert metadata["application_evidence"] is False
    assert [candidate["scenario"] for candidate in metadata["candidates"]] == [
        "zero-edit-save-reopen",
        "controlled-edit-save-reopen",
    ]
    assert metadata["candidates"][0]["sha256"] == hashlib.sha256(zero_edit.read_bytes()).hexdigest()
    assert (
        metadata["candidates"][1]["sha256"]
        == hashlib.sha256(controlled_edit.read_bytes()).hexdigest()
    )
    with pytest.raises(CorpusError, match="already exists"):
        prepare_candidates(CORPUS, "mol1", tmp_path / "prepared")


def _temporary_manifest(tmp_path: Path) -> tuple[Path, Path, dict[str, Any]]:
    root = tmp_path / "repository"
    root.mkdir(parents=True)
    (root / "tests/fixtures/corpus").mkdir(parents=True)
    shutil.copy2(
        ROOT / "tests/fixtures/corpus/atom-query.cdxml",
        root / "tests/fixtures/corpus/atom-query.cdxml",
    )
    shutil.copy2(
        ROOT / "tests/fixtures/corpus/RDKit-LICENSE.txt",
        root / "tests/fixtures/corpus/RDKit-LICENSE.txt",
    )
    (root / "tests/fixtures/chemdraw").mkdir(parents=True)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    entry = next(f for f in manifest["fixtures"] if f["id"] == "atom-query")
    entry["application_verification"] = {"status": "not-verified", "evidence_ids": []}
    manifest["fixtures"] = [entry]
    path = root / "tests/fixtures/chemdraw/manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    (root / "tests/fixtures/chemdraw/application-evidence.json").write_text(
        json.dumps({"schema_version": 1, "evidence": []}), encoding="utf-8"
    )
    return root, path, manifest


def test_manifest_rejects_path_traversal(tmp_path: Path) -> None:
    root, path, manifest = _temporary_manifest(tmp_path)
    manifest["fixtures"][0]["file"] = "../../README.md"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(CorpusError, match="without traversal"):
        load_corpus(path, repository_root=root, validate_application_evidence=False)


def test_manifest_rejects_tampered_fixture_hash(tmp_path: Path) -> None:
    root, path, _ = _temporary_manifest(tmp_path)
    fixture = root / "tests/fixtures/corpus/atom-query.cdxml"
    fixture.write_bytes(fixture.read_bytes() + b" ")
    with pytest.raises(CorpusError, match="sha256 mismatch"):
        load_corpus(path, repository_root=root, validate_application_evidence=False)


def test_manifest_allows_curated_features_with_xml_anchors(tmp_path: Path) -> None:
    root, path, manifest = _temporary_manifest(tmp_path)
    entry = manifest["fixtures"][0]
    entry["features"].append("element-list-attribute")
    entry["feature_evidence"] = {
        "element-list-attribute": [
            {
                "tag": "n",
                "attribute": "ElementList",
                "value": "6 7",
                "description": "The node carries an element-list attribute.",
            }
        ]
    }
    path.write_text(json.dumps(manifest), encoding="utf-8")
    corpus = load_corpus(path, repository_root=root, validate_application_evidence=False)
    assert "element-list-attribute" in corpus.fixtures[0].features

    entry["feature_evidence"]["element-list-attribute"][0]["value"] = "8 9"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(CorpusError, match="does not match any XML element"):
        load_corpus(path, repository_root=root, validate_application_evidence=False)


def test_manifest_requires_pinned_provenance_and_consistent_application_claim(
    tmp_path: Path,
) -> None:
    root, path, manifest = _temporary_manifest(tmp_path)
    del manifest["fixtures"][0]["provenance"]["revision"]
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(CorpusError, match="missing revision"):
        load_corpus(path, repository_root=root, validate_application_evidence=False)

    root, path, manifest = _temporary_manifest(tmp_path / "claim-mismatch")
    manifest["fixtures"][0]["application_version"] = "6.0.2"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(CorpusError, match="does not match root CreationProgram"):
        load_corpus(path, repository_root=root, validate_application_evidence=False)


def test_manifest_accepts_export_and_user_authored_provenance_without_faking_source_claims(
    tmp_path: Path,
) -> None:
    root, path, manifest = _temporary_manifest(tmp_path)
    authored_path = root / "tests/fixtures/corpus/authored.cdxml"
    authored_path.write_text(
        '<CDXML><page id="1"><fragment id="2"><n id="3" p="0 0"/></fragment></page></CDXML>',
        encoding="utf-8",
    )
    entry = manifest["fixtures"][0]
    entry["file"] = "tests/fixtures/corpus/authored.cdxml"
    entry["sha256"] = hashlib.sha256(authored_path.read_bytes()).hexdigest()
    entry["application"] = None
    entry["application_version"] = None
    entry["platform"] = None
    entry["application_metadata"] = {
        "basis": "unknown",
        "field": None,
        "independently_verified": False,
    }
    entry["features"] = ["molecule"]
    entry["provenance"] = {
        "origin": "user-authored",
        "creator": "Test contributor",
        "authored_on": "2026-10-05",
        "acquired_on": "2026-10-05",
        "source_description": "Temporary test-only authored document.",
        "rights_holder": None,
        "rights_basis": None,
        "confidence": "contributor-reported-authorship",
    }
    entry["redistribution"] = {
        "status": "unknown",
        "license": None,
        "notice_file": None,
        "basis": "Temporary test record; redistribution status not asserted.",
    }
    path.write_text(json.dumps(manifest), encoding="utf-8")
    authored = load_corpus(path, repository_root=root, validate_application_evidence=False)
    assert authored.fixtures[0].application is None

    entry["application"] = "ChemDraw"
    entry["application_version"] = "25.5.0.5789"
    entry["platform"] = "Windows"
    entry["application_metadata"] = {
        "basis": "contributor-attestation",
        "field": None,
        "independently_verified": False,
    }
    entry["provenance"] = {
        "origin": "chemdraw-export",
        "creator": "Test contributor",
        "exported_on": "2026-10-05",
        "acquired_on": "2026-10-05",
        "source_description": "Temporary test-only export record.",
        "confidence": "contributor-reported-export",
    }
    path.write_text(json.dumps(manifest), encoding="utf-8")
    exported = load_corpus(path, repository_root=root, validate_application_evidence=False)
    assert exported.fixtures[0].application_version == "25.5.0.5789"


def test_contributor_source_date_may_be_explicitly_unknown_but_other_dates_stay_strict(
    tmp_path: Path,
) -> None:
    root, path, manifest = _temporary_manifest(tmp_path / "exported")
    entry = manifest["fixtures"][0]
    entry["provenance"] = {
        "origin": "chemdraw-export",
        "creator": "Test contributor",
        "exported_on": None,
        "acquired_on": "2026-10-06",
        "source_description": "A contributor-reported export with unknown save date.",
        "confidence": "contributor-reported-export",
    }
    entry["application"] = "ChemDraw"
    entry["application_version"] = "6.0.1"
    entry["platform"] = None
    entry["application_metadata"] = {
        "basis": "embedded-metadata",
        "field": "CreationProgram",
        "independently_verified": False,
    }
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert load_corpus(path, repository_root=root, validate_application_evidence=False)

    entry["provenance"]["exported_on"] = "unknown"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(CorpusError, match="exported_on must be an ISO date"):
        load_corpus(path, repository_root=root, validate_application_evidence=False)

    root, path, manifest = _temporary_manifest(tmp_path / "authored")
    entry = manifest["fixtures"][0]
    authored_path = root / "tests/fixtures/corpus/authored-date-unknown.cdxml"
    authored_path.write_text(
        '<CDXML><page id="1"><fragment id="2"><n id="3" p="0 0"/></fragment></page></CDXML>',
        encoding="utf-8",
    )
    entry["file"] = "tests/fixtures/corpus/authored-date-unknown.cdxml"
    entry["sha256"] = hashlib.sha256(authored_path.read_bytes()).hexdigest()
    entry["application"] = None
    entry["application_version"] = None
    entry["platform"] = None
    entry["application_metadata"] = {
        "basis": "unknown",
        "field": None,
        "independently_verified": False,
    }
    entry["features"] = ["molecule"]
    entry["feature_evidence"] = {}
    entry["provenance"] = {
        "origin": "user-authored",
        "creator": "Test contributor",
        "authored_on": None,
        "acquired_on": "2026-10-06",
        "source_description": "Test-authored file with unknown authored date.",
        "rights_holder": None,
        "rights_basis": None,
        "confidence": "contributor-reported-authorship",
    }
    entry["redistribution"] = {
        "status": "unknown",
        "license": None,
        "notice_file": None,
        "basis": "Temporary test-only source; redistribution is not asserted.",
    }
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert load_corpus(path, repository_root=root, validate_application_evidence=False)

    entry["provenance"]["authored_on"] = "yesterday"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(CorpusError, match="authored_on must be an ISO date"):
        load_corpus(path, repository_root=root, validate_application_evidence=False)

    root, path, manifest = _temporary_manifest(tmp_path / "upstream")
    entry = manifest["fixtures"][0]
    entry["provenance"]["retrieved_on"] = None
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(CorpusError, match="retrieved_on must be a non-empty string"):
        load_corpus(path, repository_root=root, validate_application_evidence=False)


def _write_test_evidence(tmp_path: Path) -> tuple[Path, Path, Any]:
    root, manifest_path, _ = _temporary_manifest(tmp_path)
    corpus = load_corpus(manifest_path, repository_root=root, validate_application_evidence=False)
    candidate_dir = root / "tests/fixtures/chemdraw/application"
    zero_edit, _, candidate_manifest = prepare_candidates(corpus, "atom-query", candidate_dir)
    input_relative = zero_edit.relative_to(root).as_posix()
    output_path = candidate_dir / "saved-by-test.cdxml"
    output_path.write_bytes(zero_edit.read_bytes())
    output_relative = output_path.relative_to(root).as_posix()
    candidate_manifest_relative = candidate_manifest.relative_to(root).as_posix()
    source_hash = corpus.fixtures[0].sha256
    input_hash = hashlib.sha256(zero_edit.read_bytes()).hexdigest()
    output_hash = hashlib.sha256(output_path.read_bytes()).hexdigest()
    record = {
        "id": "test-record",
        "fixture_id": "atom-query",
        "scenario": "zero-edit-save-reopen",
        "outcome": "passed",
        "application": "ChemDraw",
        "version": "1.2.3",
        "platform": "Example OS",
        "date": "2026-10-05",
        "source_sha256": source_hash,
        "candidate_manifest": candidate_manifest_relative,
        "input_file": input_relative,
        "input_sha256": input_hash,
        "output_file": output_relative,
        "output_sha256": output_hash,
        "operation": "test-only fixture record",
        "observation": "test-only fixture record, not ChemDraw evidence",
        "artifact": None,
    }
    evidence_path = root / "application-evidence.json"
    evidence_path.write_text(
        json.dumps({"schema_version": 1, "evidence": [record]}), encoding="utf-8"
    )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["fixtures"][0]["application_verification"] = {
        "status": "partial",
        "evidence_ids": ["test-record"],
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    corpus = load_corpus(manifest_path, repository_root=root, validate_application_evidence=False)
    return root, evidence_path, corpus


def test_evidence_validator_checks_required_metadata_and_all_hashes(tmp_path: Path) -> None:
    root, evidence_path, corpus = _write_test_evidence(tmp_path)
    payload = json.loads(evidence_path.read_text(encoding="utf-8"))
    assert payload["evidence"][0]["input_sha256"] != payload["evidence"][0]["source_sha256"]
    assert validate_evidence(evidence_path, repository_root=root, corpus=corpus) == 1

    (root / "tests/fixtures/chemdraw/application/saved-by-test.cdxml").write_bytes(b"changed")
    with pytest.raises(CorpusError, match="output_sha256"):
        validate_evidence(evidence_path, repository_root=root, corpus=corpus)


def test_evidence_validator_parses_output_xml_even_when_hash_is_updated(tmp_path: Path) -> None:
    root, evidence_path, corpus = _write_test_evidence(tmp_path)
    output_path = root / "tests/fixtures/chemdraw/application/saved-by-test.cdxml"
    output_path.write_text("<not-CDXML/>", encoding="utf-8")
    payload = json.loads(evidence_path.read_text(encoding="utf-8"))
    payload["evidence"][0]["output_sha256"] = hashlib.sha256(output_path.read_bytes()).hexdigest()
    evidence_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(CorpusError, match="must both parse as CDXML"):
        validate_evidence(evidence_path, repository_root=root, corpus=corpus)


def test_evidence_validator_rejects_path_traversal_and_missing_platform(tmp_path: Path) -> None:
    root, evidence_path, corpus = _write_test_evidence(tmp_path)
    payload = json.loads(evidence_path.read_text(encoding="utf-8"))
    payload["evidence"][0]["input_file"] = "../../etc/passwd"
    evidence_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(CorpusError, match="without traversal"):
        validate_evidence(evidence_path, repository_root=root, corpus=corpus)

    root, evidence_path, corpus = _write_test_evidence(tmp_path / "missing-platform")
    payload = json.loads(evidence_path.read_text(encoding="utf-8"))
    del payload["evidence"][0]["platform"]
    evidence_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(CorpusError, match="missing platform"):
        validate_evidence(evidence_path, repository_root=root, corpus=corpus)


def test_checked_in_version_and_feature_indexes_match_manifest() -> None:
    update_indexes(CORPUS, check_only=True)


def test_validate_cli_uses_custom_evidence_with_the_selected_manifest() -> None:
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        suffix=".json",
        prefix=".corpus-evidence-test-",
        dir=MANIFEST.parent,
        delete=False,
    ) as stream:
        stream.write('{"schema_version": 1, "evidence": null}')
        evidence_path = Path(stream.name)
    try:
        result = main(["validate", "--manifest", str(MANIFEST), "--evidence", str(evidence_path)])
        assert result == 2
    finally:
        evidence_path.unlink()


def test_independent_application_claim_requires_two_crosslinked_records(tmp_path: Path) -> None:
    root, manifest_path, manifest = _temporary_manifest(tmp_path)
    corpus = load_corpus(manifest_path, repository_root=root, validate_application_evidence=False)
    candidate_dir = root / "tests/fixtures/chemdraw/application"
    zero_path, controlled_path, candidate_manifest = prepare_candidates(
        corpus, "atom-query", candidate_dir
    )
    source_hash = corpus.fixtures[0].sha256
    evidence_entries: list[dict[str, object]] = []
    for evidence_id, scenario, candidate_path in (
        ("zero-save", "zero-edit-save-reopen", zero_path),
        ("controlled-save", "controlled-edit-save-reopen", controlled_path),
    ):
        output_path = candidate_dir / f"{evidence_id}.output.cdxml"
        output_path.write_bytes(candidate_path.read_bytes())
        input_relative = candidate_path.relative_to(root).as_posix()
        output_relative = output_path.relative_to(root).as_posix()
        evidence_entries.append(
            {
                "id": evidence_id,
                "fixture_id": "atom-query",
                "scenario": scenario,
                "outcome": "passed",
                "application": "ChemDraw",
                "version": "25.5.0.5789",
                "platform": "Windows",
                "date": "2026-10-05",
                "source_sha256": source_hash,
                "candidate_manifest": candidate_manifest.relative_to(root).as_posix(),
                "input_file": input_relative,
                "input_sha256": hashlib.sha256(candidate_path.read_bytes()).hexdigest(),
                "output_file": output_relative,
                "output_sha256": hashlib.sha256(output_path.read_bytes()).hexdigest(),
                "operation": "test-only synthetic record; no application was run",
                "observation": "test-only synthetic record; no application was run",
                "artifact": None,
            }
        )
    evidence_path = root / "tests/fixtures/chemdraw/application-evidence.json"
    evidence_path.write_text(
        json.dumps({"schema_version": 1, "evidence": evidence_entries}), encoding="utf-8"
    )
    manifest_entry = manifest["fixtures"][0]
    manifest_entry["application_metadata"] = {
        "basis": "embedded-metadata",
        "field": "CreationProgram",
        "independently_verified": False,
    }
    manifest_entry["application_verification"] = {
        "status": "chemdraw-verified",
        "evidence_ids": ["zero-save", "controlled-save"],
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    verified_corpus = load_corpus(manifest_path, repository_root=root)
    assert verified_corpus.fixtures[0].verification_status == "chemdraw-verified"
    assert validate_evidence(evidence_path, repository_root=root, corpus=verified_corpus) == 2

    evidence_entries[1]["outcome"] = "failed"
    evidence_path.write_text(
        json.dumps({"schema_version": 1, "evidence": evidence_entries}), encoding="utf-8"
    )
    with pytest.raises(CorpusError, match="requires passing"):
        load_corpus(manifest_path, repository_root=root)

    evidence_entries[1]["outcome"] = "passed"
    evidence_path.write_text(
        json.dumps({"schema_version": 1, "evidence": evidence_entries}), encoding="utf-8"
    )
    manifest_entry["application_verification"] = {
        "status": "partial",
        "evidence_ids": ["zero-save"],
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(CorpusError, match="verification evidence IDs do not match"):
        load_corpus(manifest_path, repository_root=root)


EXPERIMENT_01 = MANIFEST.parent / "experiments/01"
EXPERIMENT_CHECKSUMS = json.loads((EXPERIMENT_01 / "checksums.json").read_bytes())


@pytest.mark.parametrize(
    "case", [k for k, v in EXPERIMENT_CHECKSUMS["tasks"].items() if v["output_sha256"]]
)
def test_experiment_saved_files_validate_and_retain_the_complete_tree(case: str) -> None:
    path = EXPERIMENT_01 / "saved" / f"{case}.cdxml"
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == EXPERIMENT_CHECKSUMS["tasks"][case]["output_sha256"]
    initial = _document_fingerprint(_safe_tree(data))
    for _ in range(2):
        doc = CDXMLDocument.from_string(data)
        assert not doc.validate().issues
        assert doc.root.creation_program == "ChemDraw 25.5.0.5789"
        data = doc.to_string().encode()
        assert _document_fingerprint(_safe_tree(data)) == initial


def test_experiment_pairs_preserve_connectivity_and_flag_the_extra_query_label() -> None:
    records = json.loads(EVIDENCE.read_bytes())["evidence"]
    by_id = {row["id"]: row for row in records}
    for num in range(1, 14):
        for scenario in "bc":
            record = by_id[f"experiment-01-{scenario}{num:02}"]
            source = _safe_tree((ROOT / record["input_file"]).read_bytes())
            output = _safe_tree((ROOT / record["output_file"]).read_bytes())
            assert record["version"] == "25.5.0.5789"
            assert record["outcome"] == ("failed" if num == 13 else "passed")
            for tag, attributes in (
                (
                    "n",
                    "id Element Charge Isotope NumHydrogens ImplicitHydrogens Radical "
                    "NodeType ElementList GenericNickname",
                ),
                ("b", "id B E Order Display"),
                ("represent", "attribute object"),
            ):
                for a, b in zip(source.iter(tag), output.iter(tag), strict=True):
                    assert all(a.get(k) == b.get(k) for k in attributes.split())
                    if tag == "n":
                        assert list(map(float, a.attrib["p"].split())) == list(
                            map(float, b.attrib["p"].split())
                        )
                        assert a.xpath("t/s/text()") == b.xpath("t/s/text()")
            for a, b in zip(source.iter("fragment"), output.iter("fragment"), strict=True):
                assert a.xpath("n/@id | b/@id") == b.xpath("n/@id | b/@id")
            if num == 13:
                query = "//n[@id='26']/objecttag[@Name='query']/t/s/text()"
                assert not source.xpath(query)
                assert output.xpath(query) == ["H"]
