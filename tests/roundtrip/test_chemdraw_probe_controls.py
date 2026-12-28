"""Replay ChemDraw 25.5.0.5789 diagnostics, separate from the 104 corpus checks."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from lxml import etree
from tools.skydive.compare import inspect_output
from tools.skydive.plan import Task, digest, make_followup_plan
from tools.skydive.probes import probes

from cdxml_om import CDXMLDocument

BASE = Path(__file__).resolve().parents[1] / "fixtures/chemdraw/experiments/02/probes"
ROWS = json.loads((BASE / "observations.json").read_bytes())
RESULTS = {row["code"]: row for row in ROWS}
VARIANTS = json.loads((BASE / "variants.json").read_bytes())
CHANGED_ORDER = {"E81": "1.5", "E82": "ionic", "E83": "hydrogen", "E84": "threecenter"}


def _read(key: str, subdir: str = "saved") -> CDXMLDocument:
    return CDXMLDocument.from_file(BASE / subdir / f"{key}.cdxml")


def test_diagnostics_are_disjoint_from_the_original_observations() -> None:
    original = {key: digest(data) for key, _, data in probes()}
    assert len(original) == 60 and len(VARIANTS) == 23
    assert len(ROWS) == len(RESULTS) == 83
    assert set(RESULTS) == original.keys() | VARIANTS.keys()
    for folder in ("inputs", "saved"):
        assert {p.stem for p in (BASE / folder).glob("*.cdxml")} == set(RESULTS)
    unchanged = {k for k, sha in original.items() if sha == RESULTS[k]["input_sha256"]}
    assert unchanged == {"E08", "F11", "F12", "F13", "F14"}
    first_run = BASE.parents[1] / "01/saved"
    assert (
        sum(
            len(CDXMLDocument.from_file(first_run / f"{k}.cdxml").tree.xpath("//@Warning"))
            for k in original
        )
        == 149
    )
    assert {
        k: RESULTS[k]["after"]["warnings"] for k in original if RESULTS[k]["after"]["warnings"]
    } == {"E17": 2}


@pytest.mark.parametrize("key", sorted(RESULTS))
def test_probe_reopen_observations_and_xml(key: str) -> None:
    row = RESULTS[key]
    assert row["reopened"] is True and row["before"] == row["after"]
    assert row["application"] == "ChemDraw" and row["version"] == "25.5.0.5789"
    assert row["arch"] == "x64"
    for field, folder in (("input", "inputs"), ("output", "saved")):
        data = (BASE / folder / f"{key}.cdxml").read_bytes()
        assert digest(data) == row[field + "_sha256"]
        doc = CDXMLDocument.from_string(data)
        canonical = etree.tostring(doc.tree, method="c14n")
        for _ in range(2):
            assert not doc.validate().issues
            doc = CDXMLDocument.from_string(doc.to_string())
            assert etree.tostring(doc.tree, method="c14n") == canonical
    tree = doc.tree
    assert doc.root.creation_program == "ChemDraw 25.5.0.5789"
    assert len(tree.xpath("//@Warning")) == row["after"]["warnings"]
    if key.startswith("H"):
        assert f"retain-{key}" in _read(key, "inputs").to_string()
        assert f"retain-{key}" not in doc.to_string()
    if key in ("F05", "F06"):
        assert tree.xpath("/CDXML/page/t/@InterpretChemically") == ["no"]
        assert not tree.xpath("//n")
        assert tree.xpath("//t/s/text()") == (["H", "2", "O"] if key == "F05" else ["Ca", "2+"])


def test_bond_comparison_ignores_defaults_and_reports_silent_changes() -> None:
    for key in ("E17", "E71", "E72", "E73", *CHANGED_ORDER):
        warnings: list[str] = []
        report = inspect_output(
            Task(key, 0, "probe-save-reopen", ""),
            (BASE / "inputs" / f"{key}.cdxml").read_bytes(),
            (BASE / "saved" / f"{key}.cdxml").read_bytes(),
            warnings,
        )
        if key in CHANGED_ORDER:
            assert "bond_order_changed" in warnings
            assert all(
                pair == [CHANGED_ORDER[key], "1"]
                for pair in report["bond_changes"]["Order"].values()
            )
        elif key in {"E72", "E73"}:
            assert "chemdraw_warning" not in warnings and "bond_display_changed" in warnings
            original = "Dot" if key == "E72" else "DashDot"
            assert list(report["bond_changes"]["Display"].values()) == [[original, "Solid"]]
        else:
            assert "bond_changes" not in report
            assert ("chemdraw_warning" in warnings) == (key == "E17")


def test_bond_comparison_does_not_infer_a_match_after_id_or_endpoint_changes() -> None:
    original = (BASE / "inputs/E72.cdxml").read_bytes()
    for attr, value in (("id", "99"), ("B", "5")):
        changed = _read("E72")
        bond = changed.tree.xpath("//b")[0]
        assert bond.get(attr) != value
        bond.set(attr, value)
        result = inspect_output(
            Task("E72", 0, "probe-save-reopen", ""),
            original,
            changed.to_string().encode(),
            [],
        )
        assert "bond_changes" not in result


def test_reaction_roles_and_pluses_after_relayout() -> None:
    for key, reactants, products, pluses in (
        ("G02", 2, 2, 2),
        ("G03", 2, 1, 1),
        ("G72", 2, 2, 2),
        ("G73", 2, 1, 1),
        ("G74", 2, 2, 0),
        ("G75", 2, 1, 0),
        ("G76", 1, 1, 0),
        ("G77", 1, 1, 0),
        ("G78", 1, 1, 0),
    ):
        (step,) = RESULTS[key]["after"]["steps"]
        assert (step["Reactants"], step["Products"], step["Plusses"]) == (
            reactants,
            products,
            pluses,
        )
        tree = _read(key).tree
        assert not tree.xpath("//step/@ReactionStepPlusses")
        assert len(tree.xpath("//step/@ReactionStepReactants")[0].split()) == reactants
        assert len(tree.xpath("//step/@ReactionStepProducts")[0].split()) == products
    for key in ("G05", "G79", "G80"):
        tree = _read(key).tree
        assert tree.xpath("//scheme/step/@ReactionStepAtomMap") == ["3 9 5 11"]
        assert tree.xpath("/CDXML/page/step[not(@ReactionStepReactants)]")


def test_sheet_counts_alone_do_not_prove_non_overlapping_content() -> None:
    for key in ("G13", "G14", "G15", "G81", "G82", "G83"):
        width = 2 if key in {"G13", "G15"} else 3
        assert RESULTS[key]["after"]["pages"] == [width, 1]
        tree = _read(key).tree
        assert tree.xpath("/CDXML/page/@WidthPages") == [str(width)]
        for query in ("/CDXML/page/t/@p", "/CDXML/page/fragment/n/@p"):
            sheets = {int(float(p.split()[0]) // 540) for p in tree.xpath(query)}
            assert sheets == ({0} if key == "G83" else set(range(width)))


def test_table_draft_is_flagged_and_adjusted_copy_keeps_the_four_cells() -> None:
    task = next(t for t in make_followup_plan().tasks if t.id == "N37")
    for path, small in (("table-draft.cdxml", True), ("saved/G84.cdxml", False)):
        warnings: list[str] = []
        result = inspect_output(task, None, (BASE / path).read_bytes(), warnings)
        assert result["target_hint_found"]
        assert ("table_cell_smaller_than_text" in warnings) == small
    assert _read("G84").tree.xpath("//table/page/t/s/text()") == list("ABCD")
    assert RESULTS["G84"]["after"]["tables"] == 1
