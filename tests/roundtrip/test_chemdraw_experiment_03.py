"""Replay original Skydive reports separately from the Windows x64 application runs."""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any

import pytest
from lxml import etree
from tools.chemdraw_corpus import load_corpus, prepare_candidates
from tools.skydive.plan import digest, make_followup_plan
from tools.skydive.review import check

from cdxml_om import (
    Arrow,
    Bond,
    BondDisplay,
    BondOrder,
    CDXMLDocument,
    Graphic,
    Group,
    MutationError,
    OvalStyle,
    PlasmidMarker,
    Point2D,
    PositioningType,
    RectangleStyle,
)

BASE = Path(__file__).resolve().parents[1] / "fixtures/chemdraw"
RUN = BASE / "experiments/03"
PAIRS = RUN / "paired"
CHECKSUMS = json.loads((RUN / "checksums.json").read_bytes())
SAMPLES = ("21", "25", "37", "45", "46", "48", "49")
CORPUS = load_corpus()


def test_returned_followup_preserves_blocked_and_partial_observations() -> None:
    manifest = (RUN / "manifest.json").read_bytes()
    assert manifest == make_followup_plan().files["manifest.json"]
    assert digest(manifest) == CHECKSUMS["manifest_sha256"]
    for folder in ("collected", "observations", "reopen"):
        assert CHECKSUMS[folder] == {
            file.name: digest(file.read_bytes()) for file in (RUN / folder).iterdir()
        }
    review = check(RUN)
    assert not review["application_evidence"] and not review["unexpected_files"]
    assert review["summary"] == {"review": 6, "blocked": 4}
    rows = {row["task"]["id"]: row for row in review["tasks"]}
    for code in ("N23", "N24", "N47"):
        assert rows[code]["state"] == "blocked"
        assert not rows[code]["output_sha256"]
    assert rows["N45"]["state"] == "blocked"
    assert "blocked_with_output" in rows["N45"]["warnings"]
    assert "multi_attachment_present" in rows["N25"]["warnings"]
    assert not rows["N25"]["xml"]["target_hint_found"]
    assert len(rows["N37"]["xml"]["table_cell_atom_labels"]) == 4
    assert "table_cell_atom_labels" in rows["N37"]["warnings"]
    for number in SAMPLES:
        row = rows["N" + number]
        assert row["environment"]["application"] == "ChemDraw Professional"
        assert "creation_program_version_differs" in row["warnings"]
        assert not row["xml"]["errors"]
        if row["state"] == "review":
            assert {"rights_unconfirmed", "creator_unconfirmed"} <= set(row["warnings"])


def _verify_objects(code: str, doc: CDXMLDocument, state: dict[str, Any]) -> None:
    tree = doc.tree
    changed, number = code[0] == "C", code[1:]
    assert state["warnings"] == (3 if number in {"25", "37"} else 0)
    assert (state["width"], state["height"]) == (4, 4)
    if number == "21":
        assert len(tree.xpath("//b[@Order='1.5' and @Display='Dash' and @Display2='Dash']")) == 6
        assert [b["order"] for b in state["bonds"]] == [128] * 6
    elif number == "25":
        (point,) = tree.xpath("//n[@NodeType='MultiAttachment']")
        assert point.get("Attachments").split() == tree.xpath("//n[@Element='5']/@id")
        assert tree.xpath("//b[@B='43' and @E=$end and @CrossingBonds='39']", end=point.get("id"))
        assert tree.xpath("//n[@Element='1' and @id='43']")
        assert tree.xpath("//b[@B='36' and @E='38' and @CrossingBonds='48']")
        assert not tree.xpath("//b/@Order")
        assert [a["id"] for a in state["atoms"] if a["multi"]] == [40]
        assert [b["order"] for b in state["bonds"]] == [1, 1]
    elif number == "37":
        assert state["details"]["table"] == {"rows": 2, "columns": 2, "cells": 4}
        assert tree.xpath("//table/page/fragment/n/t/s/text()") == list("ABCD")
        assert len(tree.xpath("//table/page/fragment/n[@Warning]")) == 3
    elif number == "45":
        (group,) = tree.xpath("//bracketedgroup[@BracketUsage='SRU' and @SRULabel='n']")
        inner = set(group.get("BracketedObjectIDs").split())
        assert inner == {"36", "38"}
        assert state["details"]["bracket"]["label"] == "n"
        assert state["details"]["bracket"]["atoms"] == 2
        assert len(group.findall("bracketattachment")) == 2
        for child in group.findall("bracketattachment"):
            assert tree.xpath(
                "//graphic[@GraphicType='Bracket' and @id=$id]", id=child.get("GraphicID")
            )
            (crossing,) = child.findall("crossingbond")
            (bond,) = tree.xpath("//b[@id=$id]", id=crossing.get("BondID"))
            assert {bond.get("B"), bond.get("E")} & inner == {crossing.get("InnerAtomID")}
    elif number == "46":
        assert tree.xpath("//tlcplate/tlclane/tlcspot[@ShowRf='yes']/@Rf") == ["0.589054", "0.15"]
        assert tree.xpath("//tlcspot/@color") == ["4" if changed else "0", "0"]
        assert state["details"]["spots"] == [
            {"rf": 0.589054, "color": "255" if changed else "0"},
            {"rf": 0.15, "color": "0"},
        ]
    elif number == "48":
        assert tree.xpath("//bioshape/@BioShapeType") == ["1SubstrateEnzyme", "Receptor"]
        (arrow,) = tree.xpath("//arrow[@id=//graphic/@SupersededBy]")
        assert arrow.get("Head3D") == "317 131.25 0"
        assert arrow.get("Tail3D") == "129.75 131.25 0"
        assert arrow.get("color", "0") == ("4" if changed else "0")
        assert state["arrows"][0]["color"] == ("255" if changed else "0")
    else:
        assert number == "49"
        assert next(iter(doc.find(Graphic))).oval_type is OvalStyle.CIRCLE
        (marker,) = doc.find(PlasmidMarker)
        assert len(marker.arrows) == 1
        assert state["details"]["map"] == {"bp": 1000000, "markers": 1, "regions": 1}
        assert tree.xpath("//plasmidmarker[@Value='10000']/t/s/text()") == ["M1"]
        assert tree.xpath("//plasmidregion[@RegionStart='250000' and @RegionEnd='400000']")
        assert tree.xpath("//plasmidmap/annotation[@Keyword='Name' and @Content='R1']")
        assert tree.xpath("//page/t[@Warning]/s/text()") == [
            "Region R1!" if changed else "Region R1"
        ]


@pytest.mark.parametrize("number", SAMPLES)
def test_skydive_acquisition_and_two_independent_save_reopens(number: str, tmp_path: Path) -> None:
    pair = json.loads((PAIRS / "inputs" / f"pair-{number}.candidates.json").read_bytes())
    original = json.loads((RUN / "reopen" / f"N{number}.json").read_bytes())
    assert original["input_sha256"] == original["output_sha256"] == pair["source_sha256"]
    assert original["reopened"] and original["before"] == original["after"]
    paths = prepare_candidates(CORPUS, pair["fixture_id"], tmp_path)
    for path, row in zip(paths[:2], pair["candidates"], strict=True):
        code = Path(row["file"]).stem
        candidate = PAIRS / "inputs" / row["file"]
        assert path.read_bytes() == candidate.read_bytes()
        trace = json.loads((PAIRS / "observations" / f"{code}.json").read_bytes())
        saved = PAIRS / "saved" / row["file"]
        assert trace["code"] == code and trace["reopened"]
        assert trace["input_sha256"] == digest(path.read_bytes()) == row["sha256"]
        assert trace["output_sha256"] == digest(saved.read_bytes())
        assert trace["before"] == trace["after"]
        doc = CDXMLDocument.from_file(saved)
        assert not doc.validate().issues
        _verify_objects(code, doc, trace["after"])
        for lhs, rhs in zip(
            CDXMLDocument.from_file(candidate).tree.iter("n"), doc.tree.iter("n"), strict=True
        ):
            assert list(map(float, lhs.attrib["p"].split())) == list(
                map(float, rhs.attrib["p"].split())
            )
        before = etree.tostring(doc.tree, method="c14n")
        for _ in range(2):
            doc = CDXMLDocument.from_string(doc.to_string())
            assert etree.tostring(doc.tree, method="c14n") == before


@pytest.mark.parametrize("code", sorted(CHECKSUMS["controls"]))
def test_compatibility_controls_are_separate_from_acquisition(code: str) -> None:
    folder = RUN / "controls"
    source = (folder / "inputs" / f"{code}.cdxml").read_bytes()
    saved = (folder / "saved" / f"{code}.cdxml").read_bytes()
    log = (folder / "observations" / f"{code}.json").read_bytes()
    assert CHECKSUMS["controls"][code] == dict(
        input=digest(source), saved=digest(saved), observation=digest(log)
    )
    record = json.loads(log)
    assert record["input_sha256"] == digest(source) and record["output_sha256"] == digest(saved)
    assert record["reopened"] and record["code"] == code
    doc = CDXMLDocument.from_string(saved)
    assert not doc.validate().issues
    if code.startswith("A"):
        initial = CDXMLDocument.from_string(source)
        mask = int(code[-1])
        for b in initial.tree.iter("b"):
            assert b.get("Order") == "1.5"
            assert b.get("Display") == ("Dash" if mask & 1 else None)
            assert b.get("Display2") == ("Dash" if mask & 2 else None)
        expected = "1.5" if mask & 2 else "1"
        assert [b.get("Order", "1") for b in doc.tree.iter("b")] == [expected] * 6
        assert [b["order"] for b in record["after"]["bonds"]] == [128 if mask & 2 else 1] * 6
    elif code.startswith("D"):
        assert not doc.tree.xpath("//b/@Order")
    elif code.startswith("H"):
        original = etree.fromstring(source).xpath('//b[@id="10"]')[0]
        assert original.get("Display2") == "DottedHydrogen"
        assert original.get("Order") == ("hydrogen" if code == "H01" else None)
        assert original.get("Display") == (None if code in {"H03", "H04"} else "Dash")
        (link,) = (b for b in doc.find(Bond) if b.id == 10)
        assert isinstance(link.parent, Group) == (code in {"H02", "H03"})
        assert link.begin.id == 5 and link.end.id == 7
        assert link.display == BondDisplay.DASH
        assert link.display2 == BondDisplay.DOTTED_HYDROGEN
        assert link.order == BondOrder.SINGLE and link.raw_element.get("Order") is None
        assert record["before"] == record["after"]
        assert not record["after"]["warnings"]
        assert record["after"]["bonds"][1]["order"] == 1
    elif code in {"R00", "R01"}:
        initial = CDXMLDocument.from_string(source)
        rectangles = [g for g in initial.find(Graphic) if g.rectangle_type is not None]
        assert [g.rectangle_type for g in rectangles] == (
            [RectangleStyle.FILLED] * 2 if code == "R01" else [8] * 2
        )
        expected = "Filled" if code == "R01" else "Plain"
        assert doc.tree.xpath("//graphic/@RectangleType") == [expected] * 2
        rectangles[0].rectangle_type = RectangleStyle.FILLED
        roundtrip = CDXMLDocument.from_string(initial.to_string())
        assert next(iter(roundtrip.find(Graphic))).rectangle_type is RectangleStyle.FILLED
    elif code == "R02":
        assert record["before"] == record["after"]
        assert record["after"]["arrows"] == 3 and not record["after"]["warnings"]
        for drawing in (CDXMLDocument.from_string(source), doc):
            styles = [g.rectangle_type for g in drawing.find(Graphic) if g.rectangle_type]
            assert styles == [
                RectangleStyle.ROUND_EDGE,
                RectangleStyle.DASHED,
                RectangleStyle.ROUND_EDGE_DASHED,
            ]
            angles = [a.angular_size for a in drawing.find(Arrow)]
            assert angles == [62.5, -87.6, 120]
            assert [type(value) for value in angles] == [float, float, int]
        assert [g.angular_size for g in doc.find(Graphic) if g.angular_size is not None] == [
            90,
            -90,
            120,
        ]
        assert doc.tree.xpath("//graphic/@SupersededBy") == doc.tree.xpath("//arrow/@id")
    elif code == "T37":
        assert not doc.tree.xpath("//table//n")
        assert doc.tree.xpath("//table/page/t[@InterpretChemically='no']/s/text()") == list("ABCD")
        assert not record["after"]["warnings"]
    else:
        assert code == "T49"
        assert doc.tree.xpath("//page/t[@InterpretChemically='no']/s/text()") == ["Region R1"]
        assert not doc.tree.xpath("//page/t/@Warning")


def test_dotted_hydrogen_numeric_value_matches_the_same_chemdraw_binary_control() -> None:
    folder = RUN / "controls/binary"
    data = (folder / "H02.cdx").read_bytes()
    log = (folder / "H02.json").read_bytes()
    assert CHECKSUMS["binary"] == {"H02.cdx": digest(data), "H02.json": digest(log)}
    record = json.loads(log)
    assert record["input_sha256"] == CHECKSUMS["controls"]["H02"]["input"]
    assert record["reopened"] and record["output_sha256"] == digest(data)
    # These offsets belong only to this hash-pinned binary. COM reports Display2 as 0.
    assert data.startswith(b"VjCD0100")
    assert struct.unpack_from("<HI", data, 1560) == (0x8005, 10)
    assert struct.unpack_from("<HHH", data, 1588) == (0x0601, 2, BondDisplay.DASH)
    assert struct.unpack_from("<HHH", data, 1594) == (0x0602, 2, BondDisplay.DOTTED_HYDROGEN)
    assert BondDisplay.DOTTED_HYDROGEN.value == 19


def test_group_bond_can_connect_nodes_in_two_fragments_and_retain_references() -> None:
    doc = CDXMLDocument.from_string("<CDXML><page><group/></page></CDXML>")
    (group,) = doc.find(Group)
    donor = group.fragments.create().nodes.create(element=1)
    acceptor = group.fragments.create().nodes.create(element=8)
    link = group.bonds.create(
        begin=donor, end=acceptor, display=BondDisplay.DASH, display2=BondDisplay.DOTTED_HYDROGEN
    )
    assert link.parent is group
    loaded = CDXMLDocument.from_string(doc.to_string())
    assert not loaded.validate().issues
    (reloaded,) = loaded.find(Group)
    assert reloaded.bonds[0].begin is reloaded.fragments[0].nodes[0]
    assert reloaded.bonds[0].end is reloaded.fragments[1].nodes[0]
    assert reloaded.bonds[0].raw_element.get("Display2") == "DottedHydrogen"


def test_arc_angles_and_rectangle_styles_are_independent_of_legacy_graphics() -> None:
    doc = CDXMLDocument.from_file(RUN / "controls/saved/R02.cdxml")
    arc = next(iter(doc.find(Arrow)))
    rectangle = next(iter(doc.find(Graphic)))
    for bad in (True, float("nan"), float("inf"), "42", "invalid"):
        with pytest.raises(MutationError):
            arc.angular_size = bad
    assert arc.angular_size == 62.5
    with pytest.raises(MutationError):
        rectangle.rectangle_type = "RoundEdge Unknown"
    rectangle.rectangle_type = RectangleStyle.ROUND_EDGE_DASHED
    arc.angular_size = -32.75
    reloaded = CDXMLDocument.from_string(doc.to_string())
    assert not reloaded.validate().issues
    assert reloaded.tree.xpath("//graphic/@AngularSize") == ["90", "-90", "120"]
    assert reloaded.tree.xpath("//arrow/@AngularSize") == ["-32.75", "-87.6", "120"]
    assert next(iter(reloaded.find(Graphic))).rectangle_type is RectangleStyle.ROUND_EDGE_DASHED
    assert next(iter(reloaded.find(Arrow))).angular_size == -32.75


def test_n49_marker_position_is_a_typed_editable_point() -> None:
    doc = CDXMLDocument.from_file(RUN / "collected/advanced-plasmid-map.cdxml")
    original = doc.to_string()
    marker = doc.get(PlasmidMarker, 2)
    assert marker is not None
    assert marker.positioning_type is PositioningType.OFFSET
    assert marker.positioning_offset == Point2D(9.49, -150.82)
    assert marker.marker_offset == 1620
    assert doc.to_string() == original
    marker.positioning_offset = (-5.25, 24)
    reloaded = CDXMLDocument.from_string(doc.to_string())
    (changed,) = reloaded.find(PlasmidMarker)
    assert changed.positioning_offset == Point2D(-5.25, 24)
    assert changed.positioning_type is PositioningType.OFFSET
    assert not reloaded.validate().issues


def test_observed_marker_arrow_can_be_created_and_edited() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><plasmidmap><plasmidmarker Name="marker"/>'
        '</plasmidmap><graphic GraphicType="Oval" OvalType=""/></page></CDXML>'
    )
    (marker,) = doc.find(PlasmidMarker)
    (oval,) = doc.find(Graphic)
    assert oval.oval_type is OvalStyle.EMPTY
    oval.oval_type = OvalStyle.CIRCLE
    arrow = marker.arrows.create()
    assert arrow.parent is marker
    roundtrip = CDXMLDocument.from_string(doc.to_string())
    assert not roundtrip.validate().issues
    assert roundtrip.tree.xpath("//plasmidmarker/arrow")
    assert roundtrip.tree.xpath("//graphic/@OvalType") == ["Circle"]


def test_observed_plasmid_extension_does_not_relax_other_content_or_styles() -> None:
    doc = CDXMLDocument.from_string(
        "<CDXML><page><plasmidmap><arrow/></plasmidmap>"
        '<graphic GraphicType="Oval" OvalType="Other"/></page></CDXML>'
    )
    assert {issue.code for issue in doc.validate().errors} == {
        "invalid-parent",
        "invalid-child-choice",
        "invalid-value",
    }
