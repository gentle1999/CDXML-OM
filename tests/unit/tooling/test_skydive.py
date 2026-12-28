"""Synthetic pack returns for tooling tests only. No application evidence."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

import pytest
from lxml import etree
from tests.paths import FIXTURES
from tools.skydive.__main__ import main
from tools.skydive.pack import build
from tools.skydive.plan import CREATE, READ_ONLY, digest, make_followup_plan, make_plan
from tools.skydive.review import check
from tools.skydive.targets import TARGETS

from cdxml_om import CDXMLDocument, Point2D


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    path = tmp_path / "Run"
    build(path)
    return path


def test_matrix_preserves_pilots_numbering_and_checklist() -> None:
    plan = make_plan()
    assert Counter(t.id[0] for t in plan.tasks) == dict(
        A=13, B=13, C=13, D=7, E=20, F=15, G=15, H=10, N=49
    )
    batches = plan.batches()
    assert list(batches) == list(range(1, 22))
    assert all(5 <= len(tasks) <= 10 for tasks in batches.values())
    assert [t.id for t in batches[1]] == ["B01", "C01", "B02", "C02", "B03", "C03"]
    assert batches[6][-1].id == "D04" and "vector too long" in batches[6][-1].checkpoint
    assert len([t for t in plan.tasks if t.scenario == READ_ONLY and not t.output]) == 20
    assert len([t for t in plan.tasks if t.output.startswith("saved/")]) == 86
    assert len({t.output for t in plan.tasks if t.scenario == CREATE and not t.input}) == 49
    assert {Path(t.output).stem.split("-")[0] for t in batches[15] + batches[16]} == {
        "stereo",
        "reaction",
        "document",
    }
    assert "assets\\tile.png" in next(t.example for t in plan.tasks if t.id == "N40")
    assert len({t.input_sha256 for t in plan.tasks if t.input}) == 106
    for task in plan.tasks:
        if task.input:
            data = plan.files[task.input]
            assert digest(data) == task.input_sha256
            document = CDXMLDocument.from_string(data)
            assert not document.validate().errors
            if task.id[0] in "EFGH":
                assert document.root.creation_program is None


def test_pairs_match_sidecars_and_only_move_one_node() -> None:
    plan = make_plan()
    by_id = {t.id: t for t in plan.tasks}
    for n in range(1, 14):
        a, b, c = (by_id[f"{group}{n:02}"] for group in "ABC")
        assert a.source_sha256 == a.input_sha256 == b.source_sha256 == c.source_sha256
        assert b.candidate_manifest == c.candidate_manifest
        meta = json.loads(plan.files[b.candidate_manifest])
        assert meta["application_evidence"] is False
        assert meta["fixture_id"] == a.fixture_id == b.fixture_id == c.fixture_id
        for task, record in zip((b, c), meta["candidates"], strict=True):
            assert task.scenario == record["scenario"]
            assert task.input == "inputs/" + record["file"]
            assert task.input_sha256 == record["sha256"]
        doc = CDXMLDocument.from_string(plan.files[b.input])
        doc.auto_layout = False
        node = doc.pages[0].fragments[0].nodes[0]
        node.position = Point2D(node.position.x + 1, node.position.y)
        assert doc.to_string().encode() == plan.files[c.input]


def test_probes_are_structural_not_just_captions() -> None:
    plan = make_plan()

    def read(key: str) -> etree._Element:
        return etree.fromstring(plan.files[f"inputs/{key}.cdxml"])

    assert read("E06").xpath("//n[@Element='7' and @Charge='1']")
    assert read("E08").xpath("count(//fragment)") == 2 and not read("E08").xpath("//b")
    assert read("E09").xpath("//n[@Isotope='13']")
    assert read("E13").xpath("//b[@Order='3']")
    assert read("E20").xpath("count(//b)") == 4
    assert read("F05").xpath("//s[@face='32']/text()") == ["2"]
    assert read("F09").xpath("//s/@color") == ["4", "6", "8"]
    assert read("F12").xpath("//graphic/@GraphicType") == ["Oval"]
    assert read("G03").xpath("//step/@ReactionStepPlusses") == read("G03").xpath("//graphic/@id")
    assert len(read("G05").xpath("//step/@ReactionStepAtomMap")[0].split()) == 4
    assert len(read("G06").xpath("//step")) == 2
    assert read("G10").xpath("//group/group/fragment")
    assert len(read("G14").xpath("/CDXML/page")) == 3
    for i in range(1, 11):
        name = f"H{i:02}"
        assert f"retain-{name}".encode() in plan.files[f"inputs/{name}.cdxml"]


def test_zip_is_portable_reproducible_and_does_not_overwrite(folder: Path, tmp_path: Path) -> None:
    archive = folder.with_suffix(".zip")
    assert build(tmp_path / "second").read_bytes() == archive.read_bytes()
    with ZipFile(archive) as z:
        assert z.testzip() is None
        assert set(z.namelist()) >= {
            "START.txt",
            "index.html",
            "tasks.csv",
            "manifest.json",
            "saved/",
            "collected/",
            "assets/tile.png",
            "LICENSE",
            "RDKit-LICENSE.txt",
        }
        for member in z.namelist():
            if not member.endswith("/"):
                assert z.read(member) == (folder / member).read_bytes()
            if member.startswith(("batches/", "observations/")):
                assert z.read(member).startswith(b"\xef\xbb\xbf")
                assert b"\r\n" in z.read(member)
        z.extractall(tmp_path / "unpacked")
    assert check(tmp_path / "unpacked")["summary"] == {"pending": 155}
    with (folder / "tasks.csv").open(encoding="utf-8-sig", newline="") as stream:
        entries = list(csv.DictReader(stream))
    assert entries == [
        {k: str(v) for k, v in task.items()}
        for task in json.loads((folder / "manifest.json").read_bytes())["tasks"]
    ]
    html = etree.HTML((folder / "index.html").read_text(encoding="utf-8"))
    assert len(html.xpath("//tbody/tr")) == 155
    assert len(html.xpath("//details")) == 21
    assert all((folder / link).is_file() for link in html.xpath("//a/@href"))
    with pytest.raises(FileExistsError):
        build(folder)


def _record(folder: Path, batch: int, states: dict[str, str]) -> None:
    path = folder / f"observations/{batch:02}-results.txt"
    text = path.read_text(encoding="utf-8-sig")
    for k, v in dict(
        date="2026-10-06",
        application="ChemDraw",
        version="test-only",
        build="test",
        platform="Windows",
    ).items():
        text = text.replace(k + "=\n", f"{k}={v}\n")
    for key, state in states.items():
        text = text.replace(f"{key} | pending |", f"{key} | {state} | synthetic test only")
    path.write_text(text, encoding="utf-8-sig")


def test_review_only_accepts_observed_application_names(folder: Path) -> None:
    _record(folder, 2, {"A01": "opened"})
    path = folder / "observations/02-results.txt"
    template = path.read_text(encoding="utf-8-sig")
    for app, accepted in (("ChemDraw Professional", True), ("ChemDraw Mock", False)):
        path.write_text(
            template.replace("application=ChemDraw", f"application={app}"), encoding="utf-8-sig"
        )
        rows = check(folder, batch=2)["tasks"]
        row = next(item for item in rows if item["task"]["id"] == "A01")
        assert ("missing_or_invalid_environment" not in row["errors"]) == accepted
        assert row["environment"]["application"] == app


def test_review_distinguishes_observations_from_proof(folder: Path) -> None:
    _record(folder, 1, {"B01": "reopened", "C01": "reopened", "B02": "failed", "C02": "blocked"})
    _record(folder, 2, {"A01": "opened"})
    source = (folder / "inputs/B01.cdxml").read_bytes()
    (folder / "saved/B01.cdxml").write_bytes(source + b"\n")
    (folder / "saved/C01.cdxml").write_bytes(source)
    result = check(folder)
    assert result["summary"] == dict(recorded=2, review=1, pending=150, failed=1, blocked=1)
    assert result["application_evidence"] is False
    original, edited = result["tasks"][:2]
    assert original["xml"]["first_node"]["delta"] == [0, 0]
    assert edited["xml"]["first_node"]["delta"] == [-1, 0]
    assert "identical_to_other_input:B01" in edited["warnings"]
    assert "position_changed_or_id_unmatched" in edited["warnings"]
    assert check(folder, batch=2)["summary"] == {"recorded": 1, "pending": 6}


def test_review_checks_tampering_missing_malformed_and_unrecorded_outputs(folder: Path) -> None:
    _record(folder, 1, {"B01": "reopened", "C01": "reopened", "B02": "opened"})
    (folder / "inputs/B01.cdxml").write_bytes(b"<CDXML/>")
    (folder / "inputs/pair-01.candidates.json").write_bytes(b"{}")
    (folder / "saved/C01.cdxml").write_bytes(b"not XML")
    (folder / "saved/C02.cdxml").write_bytes(b"<CDXML/>")
    (folder / "saved/mistake.cdxml.cdxml").touch()
    result = check(folder, batch=1)
    assert result["unexpected_files"] == ["saved/mistake.cdxml.cdxml"]
    assert result["summary"] == {"invalid": 4, "pending": 2}
    b1, c1, b2, c2 = result["tasks"][:4]
    assert set(b1["errors"]) == {
        "input_changed_or_missing",
        "candidate_manifest_changed_or_missing",
        "missing_output",
    }
    assert any(msg.startswith("invalid_cdxml") for msg in c1["errors"])
    assert "invalid_status" in b2["errors"]
    assert "output_without_observation" in c2["errors"]
    assert "no_page" in c2["warnings"]


def test_lost_extensions_and_changed_bond_are_reported(folder: Path) -> None:
    _record(folder, 14, {"H08": "reopened", "H09": "reopened", "H10": "reopened"})
    for key in ("H08", "H09", "H10"):
        data = (folder / f"inputs/{key}.cdxml").read_bytes()
        (folder / f"saved/{key}.cdxml").write_bytes(data.replace(b"retain-", b"lost-"))
    for row in check(folder, batch=14)["tasks"][-3:]:
        assert "extension_marker_missing" in row["warnings"]
        assert len(row["xml"]["changes"]) == 1
    _record(folder, 8, {"E13": "reopened"})
    data = (folder / "inputs/E13.cdxml").read_bytes()
    (folder / "saved/E13.cdxml").write_bytes(data.replace(b'Order="3"', b'Order="2"'))
    result = check(folder, batch=8)["tasks"][2]
    assert "content_or_resources_changed" in result["warnings"]
    assert result["xml"]["changes"]["/CDXML/page/fragment/b/@Order"] == ["3", "2"]


def test_collected_source_needs_origin_and_rights_review(folder: Path) -> None:
    _record(folder, 15, {"N01": "reopened"})
    data = (folder / "inputs/E14.cdxml").read_bytes()
    (folder / "collected/stereo-wedge-bond.cdxml").write_bytes(data)
    row = check(folder, batch=15)["tasks"][0]
    assert row["state"] == "review"
    assert {
        "rights_unconfirmed",
        "creator_unconfirmed",
        "check_export_origin",
        "identical_to_other_input:E14",
    } <= set(row["warnings"])
    assert row["xml"]["xml_fields"]["/CDXML/page/fragment/b/@Display"] == "WedgeBegin"


def test_check_rejects_duplicate_rows_unsafe_paths_and_external_manifest(folder: Path) -> None:
    observation = folder / "observations/01-results.txt"
    observation.write_text(observation.read_text(encoding="utf-8-sig") + "B01 | pending |\n")
    with pytest.raises(ValueError, match="duplicate task row"):
        check(folder, batch=1)
    (folder / "saved/B04.cdxml").symlink_to(folder / "inputs/B01.cdxml")
    with pytest.raises(ValueError, match="symbolic link"):
        check(folder, batch=4)
    (folder / "manifest.json").write_text('{"tasks":[{"input":"../../elsewhere"}]}')
    with pytest.raises(ValueError, match="modified manifest"):
        check(folder)


def test_check_cli_writes_new_reports_and_leaves_files_in_place(tmp_path: Path) -> None:
    folder = tmp_path / "new"
    report = tmp_path / "result.json"
    assert main(["build", "--output", str(folder)]) == 0
    args = ["check", str(folder), "--batch", "1", "--report", str(report)]
    assert main(args) == 0
    assert json.loads(report.read_bytes())["summary"] == {"pending": 6}
    assert main(args) == 2
    (folder / "saved/B01.cdxml").write_bytes(b"not XML")
    assert main(["check", str(folder), "--batch", "1"]) == 1
    assert (folder / "saved/B01.cdxml").read_bytes() == b"not XML"
    assert main(["check", str(folder), "--batch", "22"]) == 2


def test_acquisition_indicators_match_the_real_checklist_and_reject_blank_pages() -> None:
    plan = make_plan()
    cases = {t.id: Path(t.output).stem for t in plan.tasks if t.scenario == CREATE}
    assert set(cases.values()) == set(TARGETS)
    blank = etree.fromstring(b"<CDXML><page/></CDXML>")
    for stem, expression in TARGETS.items():
        assert not blank.xpath(f"boolean({expression})"), stem
    examples = dict(
        N01="E14",
        N02="E15",
        N05="G01",
        N06="G02",
        N07="G03",
        N08="G14",
        N09="G10",
        N10="F05",
        N11="F07",
        N12="F09",
        N26="E16",
        N28="G06",
        N30="G04",
        N31="G05",
        N44="G15",
    )
    for case, probe in examples.items():
        data = etree.fromstring(plan.files[f"inputs/{probe}.cdxml"])
        assert data.xpath(f"boolean({TARGETS[cases[case]]})"), case
    drawn_plus = etree.fromstring(b"<CDXML><page><t><s>+</s></t><arrow/></page></CDXML>")
    assert not drawn_plus.xpath(TARGETS["reaction-pluses-and-arrows"])


def test_returned_experiment_replays_with_the_original_plan(folder: Path) -> None:
    """Keep the data behind the review reproducible without duplicating A and D."""
    import shutil

    archive = FIXTURES / "chemdraw/experiments/01"
    hashes = json.loads((archive / "checksums.json").read_bytes())
    assert digest((folder / "manifest.json").read_bytes()) == hashes["task_manifest_sha256"]
    for name, checksum in hashes["observations"].items():
        assert digest((archive / name).read_bytes()) == checksum
    for name in ("inputs", "observations", "saved"):
        shutil.copytree(archive / name, folder / name, dirs_exist_ok=True)
    report = check(folder)
    assert report["summary"] == {"recorded": 20, "review": 86, "pending": 49}
    assert not report["unexpected_files"]
    rows = {row["task"]["id"]: row for row in report["tasks"] if row["status"] != "pending"}
    assert set(rows) == set(hashes["tasks"])
    for key, row in rows.items():
        assert row["input_sha256"] == hashes["tasks"][key]["input_sha256"]
        assert row["output_sha256"] == (hashes["tasks"][key]["output_sha256"] or "")
        assert not row["errors"]
        if row["output_sha256"]:
            assert "creation_program_version_differs" in row["warnings"]
            assert not row["xml"]["errors"]
    assert sum("chemdraw_warning" in r["warnings"] for r in rows.values()) == 53
    assert sum(len(r["xml"].get("application_warnings", {})) for r in rows.values()) == 149
    for flag, expected in (
        ("page_count_changed", {"G13", "G14", "G15"}),
        ("reaction_role_counts_changed", {"G02", "G03", "G05"}),
        ("check_text_converted_to_atom_label", {"F05", "F06"}),
        ("extension_marker_missing", {f"H{n:02}" for n in range(1, 11)}),
    ):
        assert {k for k, r in rows.items() if flag in r["warnings"]} == expected
    assert rows["G02"]["xml"]["reaction_roles"]["output"][0]["ReactionStepProducts"] == 1
    assert "ReactionStepPlusses" not in rows["G03"]["xml"]["reaction_roles"]["output"][0]
    for i in range(1, 14):
        b = rows[f"B{i:02}"]["xml"]["first_node"]
        c = rows[f"C{i:02}"]["xml"]["first_node"]
        assert b["id"] == c["id"]
        assert b["delta"] == c["delta"] == [0, 0]
        assert c["output"] == pytest.approx([b["output"][0] + 1, b["output"][1]])


def test_followup_only_contains_cases_missing_after_experiment_02(tmp_path: Path) -> None:
    plan = make_followup_plan()
    original = make_plan()
    fixtures = FIXTURES / "chemdraw"
    sources = {
        Path(f["file"]).stem
        for f in json.loads((fixtures / "manifest.json").read_bytes())["fixtures"]
        if f["provenance"]["origin"] == "chemdraw-export"
        and Path(f["file"]).relative_to("tests/fixtures/chemdraw").parts[0]
        in {"manual", "automated"}
    }
    missing = {
        t.id: t
        for t in original.tasks
        if t.scenario == CREATE and Path(t.output).stem not in sources
    }
    assert (
        [t.id for t in plan.tasks]
        == list(missing)
        == ["N21", "N23", "N24", "N25", "N37", "N45", "N46", "N47", "N48", "N49"]
    )
    assert list(plan.batches()) == [18, 20, 21]
    for t in plan.tasks:
        assert (t.batch, t.output) == (missing[t.id].batch, missing[t.id].output)
        assert t.example.startswith(missing[t.id].example)
        assert not t.input
    folder = tmp_path / "remaining"
    assert main(["build", "--remaining", "--output", str(folder)]) == 0
    archive = folder.with_suffix(".zip")
    assert build(tmp_path / "copy", remaining=True).read_bytes() == archive.read_bytes()
    with ZipFile(archive) as z:
        assert z.testzip() is None
        assert not any(n.startswith(("inputs/", "assets/")) for n in z.namelist())
        assert z.read("manifest.json") == plan.files["manifest.json"]
        html = etree.HTML(z.read("index.html").decode())
        assert html.xpath("//tbody/tr/th/text()") == list(missing)
        assert html.xpath("//details[@open]/@id") == ["b20"]
        assert all(link in z.namelist() for link in html.xpath("//a/@href"))
        assert "B01" not in z.read("START.txt").decode("utf-8-sig")
        z.extractall(tmp_path / "copy-from-zip")
    assert check(tmp_path / "copy-from-zip")["summary"] == {"pending": 10}
    assert check(folder, batch=20)["summary"] == {"pending": 1}
    with pytest.raises(ValueError, match="unknown batch"):
        check(folder, batch=1)
    (folder / "saved").rmdir()
    _record(folder, 18, {"N21": "blocked"})
    assert check(folder)["summary"] == {"pending": 9, "blocked": 1}
    (folder / "manifest.json").write_bytes(plan.files["manifest.json"].replace(b"N21", b"N20"))
    with pytest.raises(ValueError, match="modified manifest"):
        check(folder)


def test_followup_flags_table_with_cells_too_small_for_labels(tmp_path: Path) -> None:
    folder = tmp_path / "table"
    build(folder, remaining=True)
    _record(folder, 20, {"N37": "reopened"})
    path = folder / "collected/document-tables.cdxml"
    cells = "".join(
        f'<page BoundsInParent="10 20 10.05 20.05"><t BoundingBox="1 2 8 15">'
        f"<s>{value}</s></t></page>"
        for value in "ABCD"
    )
    doc = f"<CDXML><page><table>{cells}</table></page></CDXML>"
    path.write_text(doc)
    row = check(folder, batch=20)["tasks"][0]
    assert row["xml"]["target_hint_found"]
    assert len(row["xml"]["undersized_cells"]) == 4
    assert "table_cell_smaller_than_text" in row["warnings"]
    path.write_text(doc.replace("10.05 20.05", "50 60"))
    assert "table_cell_smaller_than_text" not in check(folder, batch=20)["tasks"][0]["warnings"]
    path.write_text("<CDXML><page><table/></page></CDXML>")
    assert "target_indicator_missing" in check(folder, batch=20)["tasks"][0]["warnings"]
