"""Offline replay of the native Windows acquisition and two application checks."""

from __future__ import annotations

import hashlib
import json
import shutil
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from lxml import etree
from tools.chemdraw_corpus import CorpusError, load_corpus, prepare_candidates
from tools.skydive.plan import make_plan
from tools.skydive.targets import TARGETS

from cdxml_om import BoundingBox, CDXMLDocument, Graphic, Node

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "tests/fixtures/chemdraw"
RUN = BASE / "experiments/02"
CORPUS = load_corpus()
SOURCES = {
    Path(r["provenance"]["reopen_record"]).stem[1:]: r
    for r in json.loads((BASE / "manifest.json").read_bytes())["fixtures"]
    if r["provenance"]["confidence"] == "automated-export"
}
EVIDENCE = {
    row["id"]: row
    for row in json.loads((BASE / "application-evidence.json").read_bytes())["evidence"]
}
COLOR_EDITS = {"12": "bonds", "29": "arrows", "35": "graphics", "36": "curves"}


def _reopened(seq: str) -> dict[str, Any]:
    trace = json.loads((RUN / "observations" / f"{seq}.json").read_bytes())
    evidence = EVIDENCE["experiment-02-" + seq.lower()]
    assert trace["code"] == seq and trace["reopened"] is True
    assert evidence["outcome"] == "passed" and trace["observed_at"][:10] == evidence["date"]
    for key in ("input_sha256", "output_sha256", "application", "platform", "version"):
        assert trace[key] == evidence[key]
    before, after = trace["before"], trace["after"]
    assert before["warnings"] == 0
    # ChemDraw rebuilds the arrow/legacy-graphic bridge on each save. Compare
    # the state without transient IDs and check the actual links separately.
    for state in (before, after):
        for arrow in state["arrows"]:
            del arrow["id"]
    assert before == after
    return after


def _check_saved(seq: str, state: dict[str, Any]) -> None:
    original = CDXMLDocument.from_file(RUN / "inputs" / f"{seq}.cdxml").tree
    saved = CDXMLDocument.from_file(RUN / "saved" / f"{seq}.cdxml")
    assert not saved.validate().issues
    assert saved.root.creation_program == "ChemDraw 25.5.0.5789"
    first = etree.tostring(saved.tree, method="c14n")
    for _ in range(2):
        saved = CDXMLDocument.from_string(saved.to_string())
        assert etree.tostring(saved.tree, method="c14n") == first
    tree = saved.tree
    # Validate serialized state independently of what the COM object model saw.
    for tag, attrs in (
        (
            "n",
            "id Element Charge NumHydrogens AS EnhancedStereoType "
            "EnhancedStereoGroupNum BondOrdering",
        ),
        ("b", "id B E Order Display BS CrossingBonds"),
        (
            "step",
            "ReactionStepReactants ReactionStepProducts ReactionStepAtomMap "
            "ReactionStepObjectsAboveArrow ReactionStepObjectsBelowArrow",
        ),
        ("embeddedobject", "PNG"),
        ("curve", "CurvePoints color"),
        ("arrow", "ArrowheadHead ArrowheadTail color"),
        ("annotation", "Keyword Content"),
        ("objecttag", "Name Value"),
        ("page", "WidthPages HeightPages"),
    ):
        for left, right in zip(original.iter(tag), tree.iter(tag), strict=True):
            assert [left.get(a) for a in attrs.split()] == [right.get(a) for a in attrs.split()]
            if tag in {"n", "embeddedobject"}:
                key = "p" if tag == "n" else "BoundingBox"
                assert list(map(float, left.attrib[key].split())) == list(
                    map(float, right.attrib[key].split())
                )
    for step, counts in zip(tree.xpath("//scheme/step"), state["steps"], strict=True):
        for key, role in (
            ("reactants", "Reactants"),
            ("products", "Products"),
            ("above", "ObjectsAboveArrow"),
            ("below", "ObjectsBelowArrow"),
        ):
            assert len(step.get("ReactionStep" + role, "").split()) == counts[key]
        (graphic,) = tree.xpath("//graphic[@id=$id]", id=step.attrib["ReactionStepArrows"])
        assert len(tree.xpath("//arrow[@id=$id]", id=graphic.attrib["SupersededBy"])) == 1


@pytest.mark.parametrize("number", sorted(SOURCES))
def test_native_candidates_and_application_results(number: str, tmp_path: Path) -> None:
    fixture = SOURCES[number]
    path = ROOT / fixture["file"]
    source = CDXMLDocument.from_file(path)
    assert not source.validate().issues
    assert source.tree.xpath(f"boolean({TARGETS[path.stem]})")
    edit = {"11": "font", "12": "color"}.get(number, "auto")
    zero, controlled, _ = prepare_candidates(CORPUS, fixture["id"], tmp_path, edit=edit)
    states = []
    for prefix, candidate in (("B", zero), ("C", controlled)):
        seq = prefix + number
        assert candidate.read_bytes() == (RUN / "inputs" / f"{seq}.cdxml").read_bytes()
        state = _reopened(seq)
        _check_saved(seq, state)
        states.append(state)
    expected, actual = states
    if number in {"10", "41"}:
        expected["captions"][0]["text"] += "!"
    elif number == "11":
        assert expected["captions"][0]["styles"][0]["family"] == "Arial"
        expected["captions"][0]["styles"][0]["family"] = "Times New Roman"
    elif number in COLOR_EDITS:
        obj = expected[COLOR_EDITS[number]][0]
        assert obj["color"] != 255
        obj["color"] = 255  # Native COLORREF red, independent of CDXML color index.
    elif number == "40":
        for side in ("left", "right"):
            expected["pictures"][0][side] += 1
    else:
        expected["atoms"][0]["x"] += 1
    assert expected == actual


def test_automation_preserves_native_labels_and_sheet_layouts() -> None:
    for name, owner, attr, letters in (("03", "n", "AS", "RS"), ("04", "b", "BS", "EZ")):
        tree = CDXMLDocument.from_file(RUN / "saved" / f"C{name}.cdxml").tree
        for letter in letters:
            assert tree.xpath(
                f"//{owner}[@{attr}=$letter]/objecttag[@Name='stereo']/t/s/text()",
                letter=letter,
            ) == [f"({letter})"]
    for seq, wide in (("C08", 3), ("C44", 2)):
        state = _reopened(seq)
        assert (state["width_pages"], state["height_pages"]) == (wide, 1)
        tree = CDXMLDocument.from_file(RUN / "saved" / f"{seq}.cdxml").tree
        # Distinguish sheets sharing one XML canvas from overlapping page objects.
        xs = tree.xpath("/CDXML/page/fragment/n/@p|/CDXML/page/t/@p|/CDXML/page/graphic/@Center3D")
        assert {int(float(pos.split()[0]) // 540) for pos in xs} == set(range(wide))
    assert _reopened("C06")["steps"] == [dict(reactants=2, products=2, pluses=2, above=0, below=0)]
    assert _reopened("C07")["steps"] == [dict(reactants=2, products=1, pluses=1, above=0, below=0)]
    runs = _reopened("C10")["captions"][0]["styles"]
    assert [(r["start"], r["face"]) for r in runs] == [(0, 0), (1, 32), (2, 0), (4, 3)]


def test_reopen_record_cannot_be_substituted_for_another_export(tmp_path: Path) -> None:
    entry = deepcopy(SOURCES["01"])
    entry["application_verification"] = {"status": "not-verified", "evidence_ids": []}
    entry["provenance"]["reopen_record"] = SOURCES["02"]["provenance"]["reopen_record"]
    for rel in (entry["file"], entry["provenance"]["reopen_record"], "LICENSE"):
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, path)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(dict(schema_version=1, fixtures=[entry])), encoding="utf-8")
    with pytest.raises(CorpusError, match="automation record"):
        load_corpus(manifest, repository_root=tmp_path, validate_application_evidence=False)


def test_missing_edit_target_never_writes_partial_candidates(tmp_path: Path) -> None:
    with pytest.raises(CorpusError, match="no suitable target"):
        prepare_candidates(CORPUS, SOURCES["40"]["id"], tmp_path, edit="font")
    assert not list(tmp_path.iterdir())


def test_diagnostic_controls_reproduce_original_and_adjusted_inputs() -> None:
    plan = make_plan()
    base = RUN / "controls"
    controls = json.loads((base / "checksums.json").read_bytes())["controls"]
    assert {r["code"] for r in controls} == {g + str(i) for g in "BC" for i in range(90, 98)}
    for row in controls:
        code = row["code"]
        case = int(code[1:])
        changed = code.startswith("C")
        data = plan.files[f"inputs/{row['experiment_01_input']}.cdxml"]
        doc = CDXMLDocument.from_string(data)
        if case in (96, 97):
            symbol = doc.get(Graphic, 32)
            assert symbol and symbol.bounding_box == BoundingBox(158, 249, 158, 259)
            symbol.bounding_box = BoundingBox(147, 249, 147, 259)
        if changed:
            if case in (90, 91, 96, 97):
                node = doc.get(Node, 26)
                assert node is not None
                node.show_atom_query = False
            elif case in (92, 95):
                for atom in doc.pages[0].fragments[0].nodes:
                    atom.num_hydrogens = {6: 3, 7: 2, 8: 1}[atom.element]
                    run = atom.texts[0].runs[0]
                    run.content = {6: "CH3", 7: "NH2", 8: "OH"}[atom.element]
                    run.face = 96
            else:
                doc.pages[0].texts[0].interpret_chemically = False
        if changed or case in (96, 97):
            data = doc.to_string().encode()
        assert hashlib.sha256(data).hexdigest() == row["input_sha256"]
        output = (base / f"{code}.cdxml").read_bytes()
        assert hashlib.sha256(output).hexdigest() == row["output_sha256"]
        assert row["reopened"] is True
        saved = CDXMLDocument.from_string(output)
        assert not saved.validate().issues
        tree = saved.tree
        if case in (90, 91, 96, 97):
            (center,) = tree.xpath("//n[@id='26']")
            assert center.get("Charge") == "-1" and center.get("NumHydrogens") == "1"
            assert center.xpath("t/s/text()") == ["CH"]
            assert center.xpath("objecttag[@Name='query']/t/s/text()") == ([] if changed else ["H"])
            assert saved.get(Graphic, 32).bounding_box == doc.get(Graphic, 32).bounding_box
        elif case in (92, 95):
            assert len(tree.xpath("//@Warning")) == row["after_warnings"] == (0 if changed else 2)
            if case == 95:
                assert b"retain-H01" in data and b"retain-H01" not in output
        else:
            assert bool(tree.xpath("/CDXML/page/t")) == changed
            assert bool(tree.xpath("//n")) != changed
