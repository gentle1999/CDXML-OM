"""Round-trip and controlled-edit checks for contributor-provided CDXML files."""

from __future__ import annotations

import hashlib
import json
from io import BytesIO
from pathlib import Path

import pytest
from lxml import etree

from cdxml_om import CDXMLDocument, Node, Point2D
from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated.schema_registry import OBJECT_BY_XML_TAG

ROOT = Path(__file__).resolve().parents[2]
MANUAL_DIR = ROOT / "tests/fixtures/chemdraw/manual/molecules"
MANUAL_FILES = tuple(sorted(MANUAL_DIR.glob("*.cdxml")))
REVIEWED_BASELINE_CASES = frozenset(
    {
        "mol-basic-branched",
        "mol-basic-linear",
        "mol-formal-charge-zwitterion",
        "mol-hydrogen-modes",
        "mol-isotope-13c",
        "mol-nickname-ethyl",
        "mol-organic-multi-fragment",
        "mol-query-atom-element-list",
        "mol-query-atom-wildcard",
        "mol-radical-methyl",
        "mol-salt-multi-fragment",
    }
)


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


def _element_fingerprint(
    element: etree._Element,
    *,
    ignored_position_node_ids: frozenset[str] = frozenset(),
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
    if tag == "n" and attributes.get("id") in ignored_position_node_ids:
        attributes.pop("p", None)
    return (
        tag,
        tuple(sorted(attributes.items())),
        element.text,
        element.tail,
        tuple(
            _element_fingerprint(
                child,
                ignored_position_node_ids=ignored_position_node_ids,
            )
            for child in element
        ),
    )


def _document_fingerprint(
    tree: etree._ElementTree,
    *,
    ignored_position_node_ids: frozenset[str] = frozenset(),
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
        preceding.append(_element_fingerprint(sibling))
        sibling = sibling.getprevious()
    preceding.reverse()
    following: list[tuple[object, ...]] = []
    sibling = tree.getroot().getnext()
    while sibling is not None:
        following.append(_element_fingerprint(sibling))
        sibling = sibling.getnext()
    doctype = (info.doctype, info.root_name, info.public_id, info.system_url, entities)
    return (
        doctype,
        tuple(preceding),
        _element_fingerprint(
            tree.getroot(),
            ignored_position_node_ids=ignored_position_node_ids,
        ),
        tuple(following),
    )


def _issue_signature(document: CDXMLDocument) -> tuple[tuple[str, str, str | None, str], ...]:
    return tuple(
        sorted(
            [
                (
                    issue.category,
                    issue.code,
                    issue.property_id,
                    issue.message,
                )
                for issue in document.validate().issues
            ],
            key=repr,
        )
    )


def _reference_signature(document: CDXMLDocument) -> tuple[tuple[object, ...], ...]:
    wrappers = {
        wrapper
        for model_type in set(OBJECT_BY_XML_TAG.values())
        for wrapper in document.find(model_type)
    }
    metadata_by_model = {
        OBJECT_BY_XML_TAG[metadata.xml_tag]: metadata
        for metadata in OBJECT_METADATA.values()
        if metadata.xml_tag in OBJECT_BY_XML_TAG
    }
    references: list[tuple[object, ...]] = []
    for target in wrappers:
        metadata = metadata_by_model.get(type(target))
        if metadata is None or metadata.id_scope != "document":
            continue
        target_id = getattr(target, "id", None)
        if target_id is None:
            continue
        for reference in document.references_to(target):
            source_id = getattr(reference.source, "id", None)
            references.append(
                (
                    target_id,
                    reference.source.raw_element.tag,
                    source_id,
                    reference.property_id,
                    reference.target_id,
                )
            )
    return tuple(sorted(references, key=repr))


def _positioned_nodes(document: CDXMLDocument) -> list[Node]:
    return [node for node in document.find(Node) if node.position is not None]


@pytest.mark.parametrize("source_path", MANUAL_FILES, ids=lambda path: path.stem)
def test_manual_molecule_round_trips_twice_without_changing_source(
    source_path: Path,
) -> None:
    source_bytes = source_path.read_bytes()
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    source_tree = _safe_tree(source_bytes)
    source_fingerprint = _document_fingerprint(source_tree)

    first_document = CDXMLDocument.from_file(source_path)
    initial_issues = _issue_signature(first_document)
    initial_references = _reference_signature(first_document)
    first_output = first_document.to_string()
    reparsed_once = CDXMLDocument.from_string(first_output)
    second_output = reparsed_once.to_string()
    reparsed_twice = CDXMLDocument.from_string(second_output)

    first_fingerprint = _document_fingerprint(_safe_tree(first_output.encode("utf-8")))
    second_fingerprint = _document_fingerprint(_safe_tree(second_output.encode("utf-8")))
    assert first_fingerprint == source_fingerprint
    assert second_fingerprint == source_fingerprint
    assert _issue_signature(reparsed_once) == initial_issues
    assert _issue_signature(reparsed_twice) == initial_issues
    assert _reference_signature(reparsed_once) == initial_references
    assert _reference_signature(reparsed_twice) == initial_references
    assert hashlib.sha256(source_path.read_bytes()).hexdigest() == source_hash


@pytest.mark.parametrize("source_path", MANUAL_FILES, ids=lambda path: path.stem)
def test_manual_molecule_position_edit_changes_only_that_position(
    source_path: Path,
) -> None:
    source_bytes = source_path.read_bytes()
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    source_tree = _safe_tree(source_bytes)
    original = CDXMLDocument.from_file(source_path)
    original.auto_layout = False  # Isolate the source-field fidelity contract.
    candidates = _positioned_nodes(original)
    assert candidates, f"{source_path.name} has no positioned node for controlled edit"
    node = candidates[0]
    node_id = node.id
    assert node_id is not None
    old_position = node.position
    assert old_position is not None
    before_references = _reference_signature(original)
    before_issues = _issue_signature(original)

    node.position = Point2D(old_position.x + 1.0, old_position.y)
    changed = original.to_string()
    restored = CDXMLDocument.from_string(changed)
    restored_node = restored.get(Node, node_id)
    assert restored_node is not None
    new_position = restored_node.position
    assert new_position == Point2D(old_position.x + 1.0, old_position.y)

    ignored_id = frozenset({str(node_id)})
    changed_tree = _safe_tree(restored.to_string().encode("utf-8"))
    assert _document_fingerprint(
        changed_tree,
        ignored_position_node_ids=ignored_id,
    ) == _document_fingerprint(
        source_tree,
        ignored_position_node_ids=ignored_id,
    )
    assert _reference_signature(restored) == before_references
    assert _issue_signature(restored) == before_issues
    assert hashlib.sha256(source_path.read_bytes()).hexdigest() == source_hash


def test_reviewed_manual_baseline_has_only_modeled_element_tags() -> None:
    known_tags = set(OBJECT_BY_XML_TAG)
    for case_id in REVIEWED_BASELINE_CASES:
        path = MANUAL_DIR / f"{case_id}.cdxml"
        assert path.is_file()
        tree = _safe_tree(path.read_bytes())
        unknown = {
            element.tag
            for element in tree.getroot().iter()
            if isinstance(element.tag, str) and element.tag not in known_tags
        }
        assert not unknown, f"{case_id} uses unmodeled XML element tags: {sorted(unknown)}"


def test_intake_review_references_every_manual_molecule_file() -> None:
    report_path = ROOT / "tests/fixtures/chemdraw/manual/intake-review.md"
    assert report_path.is_file()
    report = report_path.read_text(encoding="utf-8")
    manifest = json.loads((ROOT / "tests/fixtures/chemdraw/manifest.json").read_text())
    manual_ids = {
        entry["id"]
        for entry in manifest["fixtures"]
        if entry["file"].startswith("tests/fixtures/chemdraw/manual/molecules/")
    }
    for source_path in MANUAL_FILES:
        assert source_path.stem in report
    for fixture_id in manual_ids:
        assert fixture_id in report


def test_prime_label_setting_is_modeled_without_changing_any_manual_drawing() -> None:
    for source_path in MANUAL_FILES:
        document = CDXMLDocument.from_file(source_path)
        before = document.to_string()
        assert document.root.show_prime_labels is False
        assert document.to_string() == before
