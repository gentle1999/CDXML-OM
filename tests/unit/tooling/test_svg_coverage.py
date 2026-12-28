"""Executable SVG claims and integrity checks for the retained native comparisons."""

from __future__ import annotations

import base64
import json
import re
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest
from lxml import etree, html
from tests.paths import FIXTURES, ROOT
from tests.unit.svg.support import NS, by_id
from tools.chemdraw_corpus import load_corpus
from tools.chemdraw_corpus.records import read_json
from tools.svg_compare import artwork_bytes
from tools.svg_coverage.__main__ import main
from tools.svg_coverage.browser import _record
from tools.svg_coverage.drawings import render
from tools.svg_coverage.edits import check_edit
from tools.svg_coverage.evidence import Crop, Pixels, validate
from tools.svg_coverage.features import FEATURES, Feature
from tools.svg_coverage.matrix import Matrix, Status, check_feature, evaluate
from tools.svg_coverage.regions import REGIONS
from tools.svg_coverage.report import markdown, report, update_docs
from tools.svg_coverage.samples import BASELINE, REFERENCES, Sample, samples

from cdxml_om import CDXMLDocument, CDXMLElement
from cdxml_om.svg import SVGIssue


@pytest.fixture(scope="module")
def groups() -> dict[str, tuple[Sample, ...]]:
    return samples()


@pytest.fixture(scope="module")
def matrix() -> Matrix:
    return evaluate(read_json(BASELINE))


@pytest.mark.parametrize("feature", FEATURES, ids=lambda f: f.key)
def test_svg_feature(feature: Feature, groups: dict[str, tuple[Sample, ...]]) -> None:
    """Run one row in isolation, even while other SVGs await remeasurement."""
    cases = groups[feature.samples]
    drawings = [render(sample) for sample in cases]
    for drawing in drawings:
        check_feature(feature, drawing)
    if len(drawings) == 2:
        check_edit(*drawings)


def test_all_topics_have_a_claim_and_both_documents_are_current(matrix: Matrix) -> None:
    checklist = (ROOT / "docs/zh-CN/chemdraw-manual-checklist.md").read_text(encoding="utf-8")
    topics = set(re.findall(r"^\| (?:首批|后续) \| `([a-z0-9-]+)` \|", checklist, re.M))
    ids = {r.feature.key for r in matrix.rows}
    assert len(topics) == 60 and topics <= ids
    assert len(ids) == len(matrix.rows) == 85
    assert len(matrix.drawings) == 107
    assert matrix.measurements.pages.keys() == matrix.drawings.keys()
    assert matrix.measurements.regions.keys() == REGIONS.keys() == ids
    # Three checks share the same B29/C29 edit pair.
    assert len({r.feature.samples for r in matrix.rows if len(r.samples) == 2}) == 39
    assert Counter(r.status for r in matrix.rows) == {Status.PASSED: 85}
    assert sum(bool(r.control and r.control.color) for r in REGIONS.values()) == 2
    update_docs(matrix, check=True)


@pytest.mark.parametrize("folder", ["docs", "docs/zh-CN"])
def test_gallery_shows_each_native_image_once_and_keeps_edits_together(
    folder: str, matrix: Matrix
) -> None:
    page = ROOT / folder / "svg-coverage.md"
    generated = page.read_text("utf-8").split("<!-- svg-coverage:start -->")[1]
    generated = generated.split("<!-- svg-coverage:end -->")[0]
    images = re.compile(r"!\[[^\]]+\]\(([^)]+\.png)\)")
    rows = [images.findall(line) for line in generated.splitlines()]
    assert Counter((page.parent / path).resolve() for row in rows for path in row) == Counter(
        drawing.sample.reference for drawing in matrix.drawings.values()
    )
    pairs = {tuple(s.name for s in row.samples) for row in matrix.rows if len(row.samples) == 2}
    assert pairs <= {tuple(Path(path).stem for path in row) for row in rows}


def test_every_retained_page_and_crop_stays_within_two_pixels(matrix: Matrix) -> None:
    scores = matrix.measurements
    for name, page in scores.pages.items():
        assert (page.missed, page.extra) == (0, 0), name
    for key, crop in scores.regions.items():
        assert (crop.actual.missed, crop.actual.extra) == (0, 0), key
    summary = json.loads(json.dumps(report(matrix)))["page_summary"]
    assert summary["references"] == summary["within_tolerance"] == 107
    assert summary["pixels"]["near"] == 1
    # Pool foreground counts over distinct pages. The two large drawings
    # each contribute once, regardless of the number of feature rows.
    ref, svg, shared = (
        sum(getattr(page, key) for page in scores.pages.values())
        for key in ("ref", "svg", "shared")
    )
    assert summary["pixels"]["ref"] == ref
    assert summary["pixels"]["svg"] == svg
    assert summary["pixels"]["shared"] == shared
    assert summary["pixels"]["exact"] == 2 * shared / (ref + svg)
    assert summary["identical_foreground"] == sum(p.exact == 1 for p in scores.pages.values())


def test_report_exposes_outliers_even_when_the_page_score_rounds_to_100(matrix: Matrix) -> None:
    pages = dict(matrix.measurements.pages)
    pages["FigS27"] = replace(pages["FigS27"], missed=1, extra=2)
    assert f"{pages['FigS27'].near:.2%}" == "100.00%"
    revised = replace(matrix, measurements=replace(matrix.measurements, pages=pages))
    for zh in (True, False):
        text = markdown(revised, zh=zh)
        assert "106/107" in text and "| FigS27 | 1 | 2 |" in text
    summary = json.loads(json.dumps(report(revised)))["page_summary"]
    assert summary["within_tolerance"] == 106
    assert summary["pixels"]["missed"] == 1 and summary["pixels"]["extra"] == 2


def test_project_png_joins_the_verified_source_drawing(matrix: Matrix) -> None:
    source_hashes = {ROOT / f.file: f.sha256 for f in load_corpus().fixtures}
    known = set()
    for name in matrix.measurements.pages:
        sample = matrix.drawings[name].sample
        png = sample.pair().reference
        if name.startswith("Fig"):
            assert png == sample.source.with_suffix(".png")
            continue
        known.add(png)
        folder = sample.source.parent.parent
        if name.startswith("mol-"):
            assert sample.source == FIXTURES / "chemdraw/manual/molecules" / f"{name}.cdxml"
            assert sha256(sample.source.read_bytes()).hexdigest() == source_hashes[sample.source]
            continue
        if name == "SDK":
            assert (
                sample.source
                == ROOT / "examples/render_samples/probe_spectrum_sdk_required_fields.cdxml"
            )
            digest = sha256(sample.source.read_bytes()).hexdigest()
            readme = sample.source.with_name("README.md").read_text(encoding="utf-8")
            assert f"`{sample.source.name}` | `{digest}`" in readme
            continue
        if name.startswith("N"):
            if name == "N25":
                assert sample.source.name == "bond-three-center.cdxml"
            observed = read_json(folder / "reopen" / f"{name}.json")
        elif name in ("E82", "E83", "E84"):
            (observed,) = (r for r in read_json(folder / "observations.json") if r["code"] == name)
        else:
            assert sample.source.stem == name
            observed = read_json(folder / "observations" / f"{name}.json")
        assert observed["code"] == png.stem == name
        assert observed["version"] == "25.5.0.5789" and observed["reopened"]
        digest = "output_sha256"
        if name in ("E82", "D82", "E83", "E84", "D84"):
            assert sample.source == folder / "inputs" / f"{name}.cdxml"
            assert observed["input_sha256"] != observed["output_sha256"]
            digest = "input_sha256"
        assert observed[digest] == sha256(sample.source.read_bytes()).hexdigest()
    assert known == set(REFERENCES.glob("*.png"))


def test_manual_molecules_have_independent_png_and_local_evidence(matrix: Matrix) -> None:
    manual = FIXTURES / "chemdraw/manual/molecules"
    names = {p.stem for p in manual.glob("*.cdxml")}
    assert len(names) == 11
    for name in names:
        drawing = matrix.drawings[name]
        assert drawing.sample.reference == REFERENCES / f"{name}.png"
        assert matrix.measurements.pages[name].near > 0.99
        assert REGIONS[name].sample == name
        crop = matrix.measurements.regions[name]
        assert crop.actual.near >= 0.97 and crop.sensitive(color=False)


@pytest.mark.parametrize(
    ("key", "codes", "size", "sheets"),
    [
        ("document-multiple-pages", ["B08", "C08"], (9524, 414), 3),
        ("document-multipage-resource-references", ["B44", "C44"], (4799, 605), 2),
    ],
)
def test_single_logical_page_includes_the_last_print_sheet(
    matrix: Matrix, key: str, codes: list[str], size: tuple[int, int], sheets: int
) -> None:
    row = next(row for row in matrix.rows if row.feature.key == key)
    assert [s.name for s in row.samples] == codes
    for sample in row.samples:
        assert sample.raster_size == size
        (page,) = matrix.drawings[sample.name].source.findall("page")
        assert page.get("WidthPages") == str(sheets)
        assert matrix.measurements.pages[sample.name].near > 0.999
    assert REGIONS[key].box[0] > size[0] * (sheets - 1) / sheets
    assert row.status == Status.PASSED


def test_e83_control_is_the_independent_d83_input_with_explicit_dashes(matrix: Matrix) -> None:
    sample = matrix.drawings["E83"].sample
    control = REGIONS["bond-hydrogen"].control
    dashed = CDXMLDocument.from_file(FIXTURES / "chemdraw/experiments/03/controls/inputs/D83.cdxml")
    assert control and control.svg(sample) == dashed.to_svg(
        strict=True, raster_size=sample.raster_size
    )
    crop = matrix.measurements.regions["bond-hydrogen"]
    assert crop.actual.near == 1 and crop.actual.exact > 0.99
    assert crop.control and crop.control.missed > 0 and crop.control.extra == 0


def test_each_pass_has_a_sensitive_control_from_the_same_sample(matrix: Matrix) -> None:
    for row in matrix.rows:
        region = REGIONS[row.feature.key]
        assert region.control and region.sample in {s.name for s in row.samples}
        crop = matrix.measurements.regions[row.feature.key]
        assert crop.sensitive(color=region.control.color)


def test_scoped_verdicts_do_not_leak_to_similar_objects(monkeypatch) -> None:
    data = read_json(BASELINE)
    missing = {"bond-crossed", "energy-dashed-crossing"}
    for key in missing:
        region = REGIONS[key]
        monkeypatch.setitem(REGIONS, key, replace(region, control=None))
        raw = data["pages"][region.sample]["regions"][key]
        del raw["control"], raw["control_svg"]
    rows = evaluate(data).rows
    assert {r.feature.key for r in rows if r.status == Status.COMPARED} == missing
    assert all(r.status == Status.PASSED for r in rows if r.feature.key not in missing)


def test_control_must_fail_even_if_its_svg_digest_is_different() -> None:
    data = read_json(BASELINE)
    entry = data["pages"]["FigS31"]["regions"]["energy-dashed-crossing"]
    entry["control"] = entry["pixels"]
    with pytest.raises(ValueError, match="energy-dashed-crossing: negative control"):
        evaluate(data)


def _negative(matrix: Matrix, key: str) -> etree.Element:
    region = REGIONS[key]
    drawing = matrix.drawings[region.sample]
    assert region.control
    result = etree.fromstring(
        region.control.svg(drawing.sample, frame=drawing.result.bounds).encode()
    )
    assert result.attrib == drawing.svg.attrib
    return result


def test_reusing_the_original_viewport_reproduces_every_unedited_svg(
    matrix: Matrix, monkeypatch
) -> None:
    def unexpected(*args, **kwargs):
        pytest.fail("renderer bypassed the object model")

    monkeypatch.setattr(CDXMLDocument, "to_string", unexpected)
    monkeypatch.setattr(CDXMLDocument, "tree", property(unexpected))
    monkeypatch.setattr(CDXMLElement, "raw_element", property(unexpected))
    monkeypatch.setattr(CDXMLElement, "raw_attributes", property(unexpected))
    for name, drawing in matrix.drawings.items():
        doc = CDXMLDocument.from_file(drawing.sample.source)
        replay = doc.to_svg(
            frame=drawing.result.bounds,
            padding=0,
            strict=True,
            raster_size=drawing.sample.raster_size,
        )
        assert replay == drawing.result.svg, name


@pytest.mark.parametrize(
    "key,edited",
    [
        ("document-multiple-pages", 14648),
        ("document-nested-groups", 14641),
        ("document-graphics", 14629),
        ("document-molecule-reaction-integration", 14641),
        ("reaction-arrow-types", 14638),
        ("reaction-equilibrium-left", 14638),
        ("reaction-equilibrium-right", 14638),
    ],
)
def test_outer_mark_control_keeps_the_other_pens_and_baselines(
    matrix: Matrix, key: str, edited: int
) -> None:
    def unchanged(svg: etree.Element) -> list[bytes]:
        return [etree.tostring(g) for g in svg if g.get("data-cdxml-id") != str(edited)]

    original = matrix.drawings[REGIONS[key].sample].svg
    assert unchanged(original)
    assert unchanged(_negative(matrix, key)) == unchanged(original)


def test_curve_control_preserves_the_second_segment_and_both_pen_widths(matrix: Matrix) -> None:
    original = matrix.drawings["B36"].svg
    variant = _negative(matrix, "document-curves")
    (before,) = by_id(original, 14629)
    (after,) = by_id(variant, 14629)
    first = "C 85 133 96 140 109 110"
    line = "C 82 110 109 110 109 110"
    assert first in before.attrib["d"]
    assert dict(after.attrib) == {**before.attrib, "d": before.attrib["d"].replace(first, line)}
    assert etree.tostring(by_id(original, 14630)) == etree.tostring(by_id(variant, 14630))


@pytest.mark.parametrize("key", ["document-curves", "document-graphics", "reaction-arrow-types"])
def test_changing_an_outer_mark_keeps_the_original_viewport(matrix: Matrix, key: str) -> None:
    region = REGIONS[key]
    assert region.control
    sample = matrix.drawings[region.sample].sample
    assert region.control.svg(sample).encode() == etree.tostring(_negative(matrix, key))


@pytest.mark.parametrize(
    "key,expected",
    [
        ("reaction-atom-mapping", ["1", "2"]),
        ("document-annotations", ["Ring A"]),
        ("document-object-tags", ["ring6"]),
    ],
)
def test_invisible_metadata_controls_only_add_visible_ink(
    matrix: Matrix, key: str, expected: list[str]
) -> None:
    positive = matrix.drawings[REGIONS[key].sample].svg
    negative = _negative(matrix, key)
    assert Counter(negative.itertext()) == Counter(positive.itertext()) + Counter(expected)
    crop = matrix.measurements.regions[key]
    assert crop.actual.ref > 0 and crop.actual.near == 1
    assert crop.control and crop.control.missed == 0 and crop.control.extra > 0
    assert crop.control.shared == crop.actual.shared


def test_edited_controls_isolate_the_font_and_bitmap_position(matrix: Matrix) -> None:
    font = _negative(matrix, "document-font-table")
    assert etree.tostring(font) == etree.tostring(matrix.drawings["B11"].svg)
    reverted = _negative(matrix, "document-embedded-image")
    current = matrix.drawings["C40"].svg
    assert reverted.get("viewBox") != matrix.drawings["B40"].svg.get("viewBox")
    old, new = (by_id(svg, 2)[0] for svg in (reverted, current))
    assert float(new.attrib["x"]) - float(old.attrib["x"]) == 1
    assert {**old.attrib, "x": new.attrib["x"]} == dict(new.attrib)


def test_s27_legacy_arrow_cannot_paint_the_missing_replacement_head(matrix: Matrix) -> None:
    actual = matrix.drawings["FigS27"].svg
    negative = _negative(matrix, "energy-superseded")
    assert [el.tag for el in by_id(actual, 104212)] == [NS + "line", NS + "path"]
    assert [el.tag for el in by_id(negative, 104212)] == [NS + "line"]
    assert not negative.findall(".//*[@data-cdxml-id='104137']")
    crop = matrix.measurements.regions["energy-superseded"]
    assert crop.control and crop.control.missed and not crop.control.extra


@pytest.mark.parametrize(
    "key,lower,upper",
    [
        ("document-crossing-bonds", 14633, 14638),
        ("energy-crossing", 82027, 82173),
        ("energy-dashed-crossing", 85948, 85952),
    ],
)
def test_gap_control_only_joins_the_lower_stroke(
    matrix: Matrix, key: str, lower: int, upper: int
) -> None:
    actual = matrix.drawings[REGIONS[key].sample].svg
    negative = _negative(matrix, key)
    assert etree.tostring(by_id(negative, upper)) == etree.tostring(by_id(actual, upper))
    (joined,) = by_id(negative, lower)
    assert joined.tag == NS + "line"
    if key == "energy-dashed-crossing":
        assert joined.get("stroke-dasharray") == by_id(actual, lower)[0].get("stroke-dasharray")
    crop = matrix.measurements.regions[key]
    assert crop.actual.near == 1 and crop.control
    assert not crop.control.missed and crop.control.extra > 0


@pytest.mark.parametrize(
    "key",
    [
        "bond-aromatic",
        "bond-aromatic-inner",
        "bond-aromatic-both",
        "bond-dotted-hydrogen",
        "energy-dashed-frame",
        "energy-dashed-bond",
    ],
)
def test_strokes_require_a_visible_change_of_pattern(matrix: Matrix, key: str) -> None:
    row = next(row for row in matrix.rows if row.feature.key == key)
    assert row.status == Status.PASSED
    crop = matrix.measurements.regions[key]
    assert crop.actual.near >= 0.99 and crop.actual.exact > 0.85
    assert crop.control and crop.control.near < 0.7


@pytest.mark.parametrize(
    "key",
    [
        "energy-dashed-frame",
        "energy-dashed-frame-side",
        "energy-dashed-frame-right",
        "energy-dashed-frame-top",
    ],
)
def test_s31_frame_edges_match_independently(matrix: Matrix, key: str) -> None:
    row = next(row for row in matrix.rows if row.feature.key == key)
    assert row.status == Status.PASSED
    crop = matrix.measurements.regions[key]
    assert crop.actual.near == 1
    assert crop.actual.exact > 0.9
    if key in {"energy-dashed-frame-side", "energy-dashed-frame-right"}:
        assert crop.actual.exact > 0.97
    assert crop.control and crop.actual.near - crop.control.near > 0.25


@pytest.mark.parametrize(
    "key", ["reaction-arrow-types", "reaction-equilibrium-left", "reaction-equilibrium-right"]
)
def test_b29_pair_and_each_half_head_detect_local_defects(matrix: Matrix, key: str) -> None:
    row = next(row for row in matrix.rows if row.feature.key == key)
    assert row.status == Status.PASSED and [s.name for s in row.samples] == ["B29", "C29"]
    assert matrix.measurements.pages["B29"] == matrix.measurements.pages["C29"]
    crop = matrix.measurements.regions[key]
    assert crop.actual.near == 1 and crop.actual.exact > 0.995
    assert crop.control and crop.control.near < 0.8


@pytest.mark.parametrize(
    "key", ["document-nested-groups", "document-graphics", "document-molecule-reaction-integration"]
)
def test_outer_rectangles_are_visible_in_their_original_crops(matrix: Matrix, key: str) -> None:
    row = next(row for row in matrix.rows if row.feature.key == key)
    assert row.status == Status.PASSED
    crop = matrix.measurements.regions[key]
    assert crop.actual.near > 0.99 and crop.actual.exact > 0.95
    assert crop.control and crop.control.svg == 0


def test_n25_region_excludes_labels_and_the_bond_to_the_attachment(matrix: Matrix) -> None:
    key = "bond-multi-attachment"
    crop = matrix.measurements.regions[key]
    assert crop.actual.ref == 25 and crop.actual.near == 1
    assert crop.actual.exact > 0.85
    assert crop.control and crop.control.svg == 0 and crop.control.missed == 25
    # The reference has two components of 3 and 22 pixels. Losing even
    # the smaller one must fail the regional threshold.
    data = read_json(BASELINE)
    data["pages"]["N25"]["regions"][key]["pixels"] = {
        "ref": 25,
        "svg": 22,
        "shared": 22,
        "missed": 3,
        "extra": 0,
        "changed": 0,
    }
    degraded = evaluate(data)
    row = next(r for r in degraded.rows if r.feature.key == key)
    assert row.status == Status.DEVIATION


def test_explicit_three_center_probes_distinguish_missing_and_solid_strokes(matrix: Matrix) -> None:
    solid, dashed = "bond-three-center", "bond-three-center-dashed"
    assert REGIONS[solid].box == REGIONS[dashed].box
    rows = {row.feature.key: row.feature for row in matrix.rows}
    for key, name in [(solid, "E84"), (dashed, "D84")]:
        drawing = matrix.drawings[name]
        assert not drawing.result.issues and matrix.measurements.pages[name].near == 1
        crop = matrix.measurements.regions[key]
        assert crop.actual.near == 1 and crop.actual.exact > 0.97
        assert crop.control and crop.control.near < 0.8
        other = matrix.drawings["D84" if name == "E84" else "E84"]
        with pytest.raises(ValueError, match="SVG assertion"):
            check_feature(rows[key], replace(drawing, svg=other.svg))
    # Changing only the display on D84 must recover the complete E84 drawing.
    control = REGIONS[dashed].control
    assert control is not None
    assert control.svg(matrix.drawings["D84"].sample) == matrix.drawings["E84"].result.svg


@pytest.mark.parametrize(
    ("name", "keys"),
    [
        ("E82", ["bond-ionic"]),
        ("D82", ["bond-ionic-dashed"]),
        ("N37", ["document-tables", "document-table-grid"]),
        ("N46", ["advanced-tlc-plate"]),
        ("SDK", ["advanced-spectrum"]),
        ("N48", ["advanced-bio-shape-pathway", "advanced-bio-receptor"]),
        ("N49", ["advanced-plasmid-map", "advanced-plasmid-marker"]),
    ],
)
def test_each_visible_part_has_independent_evidence(
    matrix: Matrix, name: str, keys: list[str]
) -> None:
    assert matrix.measurements.pages[name].near > 0.99
    assert not matrix.drawings[name].result.issues
    for key in keys:
        row = next(r for r in matrix.rows if r.feature.key == key)
        assert row.status == Status.PASSED and REGIONS[key].sample == name
        crop = matrix.measurements.regions[key]
        assert crop.actual.near > 0.99 and crop.actual.exact > 0.85
        assert crop.control and crop.control.near < 0.8
        control = REGIONS[key].control
        assert control is not None
        if name in ("E82", "D82"):
            other = matrix.drawings["D82" if name == "E82" else "E82"]
            assert control.svg(matrix.drawings[name].sample) == other.result.svg
        if name == "N48":
            assert crop.control.svg == 0


@pytest.mark.parametrize("name", ["N37", "N46"])
def test_opaque_panels_require_the_same_foreground_mode_in_every_report(
    matrix: Matrix, name: str
) -> None:
    drawing = matrix.drawings[name]
    assert drawing.sample.pair().payload()["onWhite"] is True
    raw = read_json(BASELINE)
    del raw["pages"][name]["on_white"]
    with pytest.raises(ValueError, match="stale foreground mode"):
        validate(raw, matrix.drawings)


@pytest.mark.parametrize("name", ["B29", "FigS31", "N37", "N46"])
def test_shared_control_is_measured_once_and_keeps_each_crop(matrix: Matrix, name: str) -> None:
    """Replay the captured responses without requiring Playwright."""
    expected = read_json(BASELINE)["pages"][name]
    crops = {tuple(crop["box"]): crop for crop in expected["regions"].values()}
    seen = set()

    def measure(request):
        assert request["onWhite"] == expected.get("on_white", False)
        source = base64.b64decode(request["svg"]).decode()
        assert "xmp:CreatorTool" in source
        digest = sha256(artwork_bytes(source)).hexdigest()
        assert digest not in seen
        seen.add(digest)
        entries = [crops[box] for box in request["boxes"]]
        if request["full"]:
            assert digest == expected["svg"]
            return {"result": expected["pixels"], "regions": [e["pixels"] for e in entries]}
        assert all(e["control_svg"] == digest for e in entries)
        return {"regions": [e["control"] for e in entries]}

    assert _record(matrix.drawings[name], measure) == expected
    assert seen == {expected["svg"]} | {
        c["control_svg"] for c in crops.values() if "control_svg" in c
    }


@pytest.mark.parametrize("key", ["document-color-table", "document-multipage-resource-references"])
def test_color_is_not_a_foreground_score(matrix: Matrix, key: str) -> None:
    crop = matrix.measurements.regions[key]
    assert crop.control
    assert crop.actual.exact == crop.control.exact and crop.actual.near == crop.control.near
    assert not crop.sensitive(color=False) and crop.sensitive(color=True)
    assert not Crop(crop.actual, crop.actual).sensitive(color=True)
    assert not Crop(crop.actual, replace(crop.control, shared=0, changed=0)).sensitive(color=True)
    assert not Crop(crop.actual, None).sensitive(color=False)


def test_diagnostic_identity_and_visible_claims_are_required(matrix: Matrix) -> None:
    rows = {r.feature.key: r.feature for r in matrix.rows}
    feature = rows["advanced-bio-shape-pathway"]
    drawing = matrix.drawings["N48"]
    assert not drawing.result.issues
    issues = tuple(SVGIssue("bioshape", i, "unsupported page object") for i in ("36", "37"))
    skipped = replace(drawing, result=replace(drawing.result, issues=issues))
    with pytest.raises(ValueError, match="unexpected diagnostics"):
        check_feature(feature, skipped)
    diagnostic = replace(feature, diagnostic="bioshape")
    check_feature(diagnostic, skipped)
    for bad in [(), issues[:1], tuple(replace(i, object_id="1") for i in issues)]:
        with pytest.raises(ValueError, match="unexpected diagnostics"):
            check_feature(diagnostic, replace(drawing, result=replace(drawing.result, issues=bad)))
    with pytest.raises(ValueError, match="CDXML assertion"):
        check_feature(rows["bond-three-center"], matrix.drawings["N25"])
    with pytest.raises(ValueError, match="SVG assertion"):
        check_feature(
            rows["stereo-wedge-bond"],
            replace(matrix.drawings["B01"], svg=matrix.drawings["B02"].svg),
        )
    with pytest.raises(ValueError, match="SVG assertion"):
        check_feature(
            rows["stereo-hash-bond"],
            replace(matrix.drawings["B02"], svg=matrix.drawings["B01"].svg),
        )
    with pytest.raises(ValueError, match="SVG edit"):
        check_edit(matrix.drawings["B01"], matrix.drawings["B01"])


@pytest.mark.parametrize("field", ["png", "cdxml", "svg"])
def test_stale_evidence_cannot_award_a_pass(matrix: Matrix, field: str) -> None:
    raw = read_json(BASELINE)
    raw["pages"]["B01"][field] = "0" * 64
    with pytest.raises(ValueError, match=f"B01: stale {field}"):
        validate(raw, matrix.drawings)


@pytest.mark.parametrize(
    ("field", "bad", "message"),
    [
        ("box", [0, 0, 1, 1], "box"),
        ("control_svg", "0" * 64, "negative control"),
        ("pixels", {}, "missing"),
    ],
)
def test_stale_or_incomplete_region_is_rejected(matrix: Matrix, field, bad, message) -> None:
    raw = read_json(BASELINE)
    raw["pages"]["B01"]["regions"]["stereo-wedge-bond"][field] = bad
    with pytest.raises(ValueError, match=message):
        validate(raw, matrix.drawings)


def test_mismatched_records_do_not_fall_back_to_page_evidence(matrix: Matrix) -> None:
    raw = read_json(BASELINE)
    raw["pages"]["B01"]["regions"].clear()
    with pytest.raises(ValueError, match="missing stereo-wedge-bond"):
        validate(raw, matrix.drawings)
    del raw["pages"]["B01"]
    with pytest.raises(ValueError, match="missing B01"):
        validate(raw, matrix.drawings)
    raw["algorithms"].clear()
    with pytest.raises(ValueError, match="algorithm"):
        validate(raw, matrix.drawings)


def test_impossible_counts_and_empty_control() -> None:
    good = {"ref": 2, "svg": 2, "shared": 1, "missed": 1, "extra": 0, "changed": 1}
    p = Pixels.parse(good, "region", 4, local=True)
    assert p.near == pytest.approx(2 / 3) and p.exact == 0.5
    for invalid in ({"ref": 0}, {"shared": 2}, {"changed": 2}, {"extra": -1}, {"ref": True}):
        with pytest.raises(ValueError, match="pixel count"):
            Pixels.parse({**good, **invalid}, "region", 4, local=True)
    blank = Pixels(2, 0, 0, 2, 0)
    assert blank.near == blank.exact == 0


def test_offline_report_with_attribution(tmp_path: Path, monkeypatch, matrix: Matrix) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["check"]) == 0
    assert main(["compare", "C12", "FigS27", "N25", "-o", "three.html"]) == 0
    output = tmp_path / "three.html"
    document = html.fromstring(output.read_text(encoding="utf-8"))
    small, figure, attachment = json.loads(document.get_element_by_id("data").text)
    assert small["name"] == "C12" and figure["name"] == "FigS27"
    assert not any(p["controls"] for p in (small, figure, attachment))
    assert attachment["name"] == "N25"
    assert attachment["regions"][0]["box"] == list(REGIONS["bond-multi-attachment"].box)
    assert small["regions"] == [
        {"label": small["label"], "box": list(REGIONS["document-color-table"].box), "color": True}
    ]
    assert {tuple(r["box"]) for r in figure["regions"]} == {
        region.box for region in REGIONS.values() if region.sample == "FigS27"
    }
    assert "CC BY 4.0" in figure["credit"] and "10.1002/anie.4646822" in figure["credit"]
    root = etree.fromstring(base64.b64decode(figure["svg"]))
    assert root[0].text == figure["credit"]
    candidate = json.loads(json.dumps(report(matrix)))
    assert candidate["counts"]["deviation"] == 0
    assert "changed" not in candidate["samples"]["C12"]["page"]
    assert not candidate["samples"]["N48"]["issues"]
    assert candidate["counts"]["unsupported"] == 0
    assert {name for name, s in candidate["samples"].items() if s["on_white"]} == {"N37", "N46"}
    assert all(s["page"] and s["reference"] for s in candidate["samples"].values())
    assert all(not Path(s["source"]).is_absolute() for s in candidate["samples"].values())


def test_optional_gallery_shares_edits_and_replays_the_measured_svg(tmp_path: Path) -> None:
    out = tmp_path / "controls.html"
    assert main(["compare", "--controls", "C12", "B29", "C29", "FigS31", "-o", str(out)]) == 0
    markup = html.fromstring(out.read_text(encoding="utf-8"))
    pages = json.loads(markup.get_element_by_id("data").text)
    assert [p["name"] for p in pages] == ["C12", "B29", "C29", "FigS31"]
    assert [len(p["controls"]) for p in pages] == [1, 2, 0, 5]
    expected = read_json(BASELINE)["pages"]
    for page in pages:
        regions = page["regions"]
        indices = [i for control in page["controls"] for i in control["regions"]]
        assert sorted(indices) == list(range(len(regions)))
        crops = {tuple(c["box"]): c for c in expected[page["name"]]["regions"].values()}
        for control in page["controls"]:
            svg = etree.fromstring(base64.b64decode(control["svg"]))
            assert svg[0].tag == NS + "desc" and "负对照" in svg[0].text
            assert page["credit"] in svg[0].text and control["label"] in svg[0].text
            # The gallery carries both the original credit and the generating software.
            svg.remove(svg[0])
            assert svg.find(NS + "metadata") is not None
            digest = sha256(artwork_bytes(etree.tostring(svg, encoding="unicode"))).hexdigest()
            for i in control["regions"]:
                assert digest == crops[tuple(regions[i]["box"])]["control_svg"]


def test_outputs_do_not_overwrite_inputs_or_require_a_browser_to_fail(tmp_path: Path) -> None:
    out = tmp_path / "bad.html"
    with pytest.raises(SystemExit):
        main(["compare", "unknown", "-o", str(out)])
    assert not out.exists()
    before = BASELINE.read_bytes()
    with pytest.raises(SystemExit):
        main(["measure", "-o", str(BASELINE)])
    assert BASELINE.read_bytes() == before


def test_pixel_evidence_excludes_only_the_current_program_credit() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><t id="4" p="40 20"><s>Sample</s></t></page></CDXML>'
    )
    svg = doc.to_svg(strict=True)
    expected = etree.fromstring(svg.encode())
    (metadata,) = expected.findall(NS + "metadata")
    expected.remove(metadata)
    raw = etree.tostring(expected, encoding="UTF-8")
    assert artwork_bytes(svg) == raw
    assert artwork_bytes(raw.decode()) == raw
    for edit in (
        svg.replace("CDXML-OM", "Different"),
        svg.replace("</metadata>", "<other/></metadata>"),
        svg.replace('rdf:about=""', 'rdf:about="other"'),
        svg.replace("</rdf:RDF>", "Extra</rdf:RDF>"),
    ):
        assert edit != svg and artwork_bytes(edit) == edit.encode()
    for edit in (
        svg.replace("Sample", "Changed"),
        svg.replace('data-cdxml-id="4"', 'data-cdxml-id="5"'),
    ):
        assert artwork_bytes(edit) != raw
