"""ChemDraw bundle integration, plus independent construction on any platform."""

from __future__ import annotations

import os
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest
from examples.chemdraw_samples.draw import build
from tests.roundtrip.logical_cases import assert_logical_pages
from tools.chemdraw_corpus import native, samples
from tools.chemdraw_corpus.artwork import render, snapshot
from tools.chemdraw_corpus.components import Components
from tools.chemdraw_corpus.creation import create_canvas
from tools.chemdraw_corpus.records import CorpusError
from tools.chemdraw_corpus.samples import check_directory, installed, inventory, rebuild_sample
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import (
    CDXMLDocument,
    Justification,
    ReferenceResolutionError,
    __version__,
)
from cdxml_om.canvas import Canvas
from cdxml_om.svg import SVGIssue

SAMPLES = inventory()
TOTALS = sum((Counter(row["elements"]) for row in SAMPLES.values()), Counter())


@pytest.fixture(scope="module")
def directory() -> Path:
    path = installed()
    if not path.exists() and "CHEMDRAW_SAMPLES" not in os.environ:
        pytest.skip("Set CHEMDRAW_SAMPLES to the ChemDraw 26 Samples directory")
    check_directory(path, SAMPLES)
    return path


@pytest.mark.parametrize("name", list(SAMPLES))
def test_installed_drawing_rebuilt_from_logical_components(directory: Path, name: str) -> None:
    result = rebuild_sample(directory / name, SAMPLES[name])
    assert result.handles["Page"] == 1
    assert result.elements == SAMPLES[name]["elements"]


def test_blank_canvas_creates_every_sample_component_and_reopens():
    assert (len(SAMPLES), TOTALS.total(), len(TOTALS)) == (36, 37240, 30)
    canvas = build()
    original = canvas.layout()
    assert_logical_pages(canvas)
    xml = original.to_cdxml()
    expected = Components.read(xml.encode())
    assert expected.counts.keys() == TOTALS.keys()
    assert expected.counts["page"] == 5  # a drawing sheet plus four table cells
    reopened = Canvas.from_string(xml, unit="pt")
    assert_logical_pages(reopened)
    assert not snapshot(render(original.to_document())).diagnostics
    for drawing in (canvas.rebuild(), reopened.rebuild()):
        data = drawing.to_cdxml().encode()
        assert not CDXMLDocument.from_string(data).validate().errors
        expected.compare(Components.read(data))
        assert svg_without_cdxml_ids(drawing.to_svg(strict=True)) == svg_without_cdxml_ids(
            original.to_svg(strict=True)
        )


def test_inventory_does_not_silently_accept_a_subset_or_changed_sample(tmp_path):
    name, row = next(iter(SAMPLES.items()))
    (tmp_path / name).write_bytes(b"<CDXML/>")
    with pytest.raises(CorpusError, match="missing"):
        check_directory(tmp_path, SAMPLES)
    with pytest.raises(CorpusError, match="SHA-256"):
        rebuild_sample(tmp_path / name, row)


@pytest.mark.parametrize(
    "old,new",
    [
        (b'B="2"', b'B="3"'),
        (b'color="2"', b'color="3"'),
        (b'font="9"', b'font="7"'),
        (b'<s font="9"', b'<s face="1" font="9"'),
        (b'<b B="2"', b'<b BeginAttach="2" B="2"'),
        (b"<t><s", b'<t Justification="Right"><s'),
        (b'r="1" g="0"', b'r="0.999" g="0"'),
        (b'p="15 18"', b'p="15 18.01"'),
        (b">01<", b">1<"),
        (b'<annotation Keyword="note"/>', b""),
        (b'<s font="9">01</s>', b'<s font="9">01</s><s>new</s>'),
    ],
)
def test_component_oracle_detects_semantic_changes_even_without_svg_ink(old, new):
    data = b"""<CDXML><fonttable><font id="9" name="Arial"/><font id="7" name="Times"/></fonttable>
    <colortable><color r="1" g="0" b="0"/><color r="0" g="1" b="0"/></colortable>
    <page><fragment><n id="2" p="15 18"/><n id="3" p="42 18"/>
    <b B="2" E="3" color="2"/></fragment><t><s font="9">01</s></t>
    <annotation Keyword="note"/></page></CDXML>"""
    expected = Components.read(data)
    expected.compare(
        Components.read(data.replace(b'id="2"', b'id="27"').replace(b'B="2"', b'B="27"'))
    )
    with pytest.raises(CorpusError):
        expected.compare(Components.read(data.replace(old, new)))


# A self-contained fixture for machines without the application. The arrow
# points forward to a graphic and a bond, and palette indices must change.
_OFFLINE = b"""<CDXML BoldWidth="2">
<colortable><color r="0" g="1" b="0"/><color r="1" g="0" b="0"/></colortable>
<fonttable><font id="5" name="Arial"/></fonttable>
<page id="11" BoundingBox="0 0 130 90"><arrow id="20" ArrowSource="12" ArrowTarget="16"
  Tail3D="13 22 0" Head3D="33 30 0" ArrowheadHead="Full" HeadSize="1000"/>
<graphic id="12" BoundingBox="10 15 22 20" GraphicType="Rectangle" RectangleType="Plain"
  Center3D="16 17.5 0" MajorAxisEnd3D="22 17.5 0" MinorAxisEnd3D="16 20 0"/>
<fragment id="13"><n id="14" p="40 41" ShowPerspective="yes" highlightColor="3"
  BondLength="18" BoldWidth="1.5"/><n id="15" p="65 41"/>
  <b id="16" B="14" E="15" ShowPerspective="no" highlightColor="2"/></fragment>
<t id="17" p="9 68" LineHeight="12.375" CaptionLineHeight="10.25" Justification="Full"
  WordWrapWidth="85.125"><s font="5" size="10">Abc</s></t></page></CDXML>"""


def test_offline_creations_keep_cross_kind_links_palette_and_fractional_text_fields():
    source = CDXMLDocument.from_string(_OFFLINE)
    original = Components.read(_OFFLINE)
    baseline = snapshot(render(source))
    assert original.references == 4
    for board in (create_canvas(source), Canvas.from_string(_OFFLINE, unit="pt")):
        assert_logical_pages(board)
        drawing = board.rebuild()
        original.compare(Components.read(drawing.to_cdxml().encode()))
        fresh = drawing.to_document()
        assert not fresh.validate().errors
        assert snapshot(render(fresh)) == baseline
        page = fresh.pages[0]
        arrow = page.arrows[0]
        link = page.fragments[0].bonds[0]
        assert arrow.arrow_source is page.graphics[0] and arrow.arrow_target is link
        assert link.highlight_color_resource.g == 1 and link.begin.highlight_color_resource.r == 1
        assert link.show_perspective is False and link.begin.show_perspective is True
        assert link.begin.bold_width == 1.5
        caption = page.texts[0]
        assert caption.justification is Justification.FULL
        assert (caption.line_height, caption.caption_line_height, caption.word_wrap_width) == (
            12.375,
            10.25,
            85.125,
        )
        fresh.rename_id(link, 901)
        reopened = CDXMLDocument.from_string(fresh.to_string())
        assert reopened.pages[0].arrows[0].arrow_target.id == 901


@pytest.mark.parametrize("other", ["objecttag", "n", "b"])
def test_bond_endpoint_can_disambiguate_only_object_tag_number_collisions(other):
    data = f"""<CDXML><page><fragment><n id="2" p="1 10"/><n id="3" p="9 10"/>
        <b id="4" B="2" E="3"/><{other} id="2"/></fragment></page></CDXML>""".encode()
    doc = CDXMLDocument.from_string(data)
    fragment = doc.pages[0].fragments[0]
    assert {"duplicate-id", "ambiguous-reference"} <= {
        issue.code for issue in doc.validate().errors
    }
    if other == "objecttag":
        assert fragment.bonds[0].begin is fragment.nodes[0]
        assert Components.read(data).references == 2
    else:
        with pytest.raises(ReferenceResolutionError):
            _ = fragment.bonds[0].begin
        with pytest.raises(CorpusError, match="expected one target"):
            Components.read(data)


def test_internal_svg_comparison_catches_paint_text_path_viewport_and_issue_changes():
    original = render(CDXMLDocument.from_string(_OFFLINE))
    baseline = snapshot(original)
    svg = original.page.svg
    for old, new in (
        ('data-cdxml-id="12"', 'data-cdxml-id="88"'),
        (f"CDXML-OM {__version__}", "CDXML-OM 1.2.3"),
        ('stroke="#000000"', 'stroke="#123456"'),
        ('viewBox="0 0 130 90"', 'viewBox="1 2 130 90"'),
        (">Abc<", ">Abd<"),
        ('d="M ', 'd="M 10 5 L '),
    ):
        assert old in svg
        changed = replace(original.page, svg=svg.replace(old, new))
        actual = snapshot(replace(original, page=changed))
        if old.startswith(("data-cdxml-id", "CDXML-OM")):
            baseline.compare(actual, "identity")
        else:
            with pytest.raises(CorpusError, match="SVG"):
                baseline.compare(actual, "changed")
    clipped = replace(original.content, svg=original.content.svg.replace(">Abc<", ">Ab<"))
    with pytest.raises(CorpusError, match="content_sha256"):
        baseline.compare(snapshot(replace(original, content=clipped)), "changed")
    issues = (SVGIssue("b", "16", "coincident endpoints"),)
    with pytest.raises(CorpusError, match="diagnostics"):
        baseline.compare(
            snapshot(
                replace(
                    original,
                    page=replace(original.page, issues=issues),
                    content=replace(original.content, issues=issues),
                )
            ),
            "changed",
        )


def test_cli_contract_from_a_local_fixture_without_chemdraw(tmp_path, monkeypatch):
    import json

    folder = tmp_path / "samples"
    folder.mkdir()
    name = "Offline test.cdxml"
    path = folder / name
    path.write_bytes(_OFFLINE)
    row = {
        "sha256": sha256(_OFFLINE).hexdigest(),
        "elements": dict(Components.read(_OFFLINE).counts),
    }
    monkeypatch.setattr(samples, "inventory", lambda: {name: row})
    with pytest.raises(CorpusError, match="outside"):
        samples.run(folder, folder / "created")
    out = tmp_path / "output"
    assert samples.run(folder, out, structure_only=True) == 0
    report = json.loads((out / "report.json").read_text())
    assert report["strict_svg"] == 1 and report["samples"][name]["references"] == 4
    assert name in (out / "index.html").read_text()
    assert report["native"] == {} and report["comparison"]["reference"] is None
    assert report["comparison"]["source_color_space"] == "mac-generic-rgb"
    assert not (out / "reference").exists()
    for subdir in ("", "content", "created"):
        svg = (out / subdir / path.with_suffix(".svg").name).read_text()
        assert "#ff2600" in svg and "#00f900" in svg
    for subdir in ("", "created"):
        assert not CDXMLDocument.from_file(out / subdir / name).validate().errors
    assert path.read_bytes() == _OFFLINE


def test_all_samples_have_a_pinned_native_reference_and_fixed_crop():
    hashes = {name: row["sha256"] for name, row in SAMPLES.items()}
    refs = native.references(hashes)
    assert len(refs) == 36 and len({r.image.sha256 for r in refs.values()}) == 36
    assert {r.image.version for r in refs.values()} == {"26.1.0.6801"}
    for ref in refs.values():
        assert ref.image.source_sha256 != ref.image.sha256
        assert (ref.frame.right - ref.frame.left) / 0.24 == pytest.approx(ref.image.width)
        assert (ref.frame.bottom - ref.frame.top) / 0.24 == pytest.approx(ref.image.height)
        assert len(ref.limits.tile_changes) == 64
        assert 0 < ref.limits.changed_pixels < ref.image.width * ref.image.height


def test_native_capture_is_required_without_explicit_structural_mode(tmp_path):
    hashes = {name: row["sha256"] for name, row in SAMPLES.items()}
    with pytest.raises(CorpusError, match="--export-native"):
        native.verify_capture(tmp_path, native.references(hashes))
    hashes[next(iter(hashes))] = "a" * 64
    with pytest.raises(CorpusError, match="metadata"):
        native.references(hashes)
