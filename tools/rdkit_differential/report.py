"""Run graph comparisons for a registered fixture or a selected corpus."""

from __future__ import annotations

from pathlib import Path

from cdxml_om import CDXMLDocument
from tools.chemdraw_corpus import Corpus, CorpusError, CorpusFixture

from .comparison import DEFAULT_COORDINATE_TOLERANCE, compare_graph_extractions
from .rdkit import RDKitUnavailable, extract_rdkit_graphs, rdkit_modules
from .source import extract_cdxml_graphs


def compare_fixture(
    fixture: CorpusFixture,
    repository_root: Path,
    *,
    coordinate_tolerance: float = DEFAULT_COORDINATE_TOLERANCE,
) -> dict[str, object]:
    """Run one optional RDKit parse and compare its supported graph subset."""
    fixture_path = repository_root / fixture.file
    record: dict[str, object] = {
        "fixture_id": fixture.fixture_id,
        "file": fixture.file,
        "sha256": fixture.sha256,
        "source_application_claim": {
            "application": fixture.application,
            "version": fixture.application_version,
            "platform": fixture.platform,
            "metadata_basis": fixture.application_metadata_basis,
            "independently_verified": fixture.independently_verified,
        },
    }
    try:
        source = extract_cdxml_graphs(CDXMLDocument.from_file(fixture_path))
        target, version = extract_rdkit_graphs(fixture_path)
        record["rdkit_version"] = version
        record.update(
            compare_graph_extractions(source, target, coordinate_tolerance=coordinate_tolerance)
        )
    except RDKitUnavailable:
        raise
    except Exception as error:
        record.update(
            {
                "outcome": "inconclusive",
                "counts": {},
                "findings": [],
                "warnings": [
                    {
                        "code": "comparison-error",
                        "message": f"{type(error).__name__}: {error}",
                    }
                ],
                "graph_pairs": [],
            }
        )
    return record


def run_differential(
    corpus: Corpus,
    *,
    fixture_ids: tuple[str, ...] = (),
    coordinate_tolerance: float = DEFAULT_COORDINATE_TOLERANCE,
) -> dict[str, object]:
    """Run all or selected registered corpus files and return a JSON-ready report."""
    selected = set(fixture_ids)
    by_id = {fixture.fixture_id: fixture for fixture in corpus.fixtures}
    missing = selected - by_id.keys()
    if missing:
        raise CorpusError(f"unknown corpus fixture IDs: {', '.join(sorted(missing))}")
    fixtures = (
        [by_id[fixture_id] for fixture_id in fixture_ids] if fixture_ids else list(corpus.fixtures)
    )
    _, version = rdkit_modules()
    reports = [
        compare_fixture(
            fixture,
            corpus.repository_root,
            coordinate_tolerance=coordinate_tolerance,
        )
        for fixture in fixtures
    ]
    return {
        "schema_version": 1,
        "tool": "cdxml-om-rdkit-differential",
        "rdkit_version": version,
        "comparison_scope": [
            "atomic numbers",
            "formal charges",
            "isotopes",
            "common covalent bond orders",
            "atom/bond topology",
            "connected components",
            "2D coordinate shape up to rotation, reflection, translation, and uniform scale",
        ],
        "not_compared": [
            "stereochemistry",
            "reaction roles and atom maps",
            "query atoms and bonds",
            "implicit-hydrogen and valence semantics",
            "rich text, graphics, resources, and other document presentation objects",
        ],
        "coordinate_relative_rms_tolerance": coordinate_tolerance,
        "fixtures": reports,
    }
