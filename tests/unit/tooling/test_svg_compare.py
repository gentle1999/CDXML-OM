from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest
from lxml import etree
from lxml.html import fromstring
from tests.unit.svg.support import NS, SAVED
from tools.svg_compare import svg_without_cdxml_ids
from tools.svg_compare.__main__ import main
from tools.svg_compare.report import Focus, Negative, Pair, write_report

from cdxml_om import CDXMLDocument


def test_chemdraw_save_renumbers_an_arrow_but_moving_a_node_changes_the_drawing() -> None:
    def render(path: Path) -> str:
        document = CDXMLDocument.from_file(path)
        assert not document.validate().errors
        return document.to_svg(strict=True)

    original = render(SAVED.parent / "inputs/B30.cdxml")
    saved = render(SAVED / "B30.cdxml")
    moved = render(SAVED / "C30.cdxml")
    assert original != saved
    assert svg_without_cdxml_ids(original) == svg_without_cdxml_ids(saved)
    assert svg_without_cdxml_ids(original) != svg_without_cdxml_ids(moved)


def test_only_group_source_ids_are_removed_even_when_text_looks_like_an_attribute() -> None:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 20">'
        '<g data-cdxml-id="2" data-cdxml-tag="b" data-cdxml-order="ionic">'
        '<path id="p" d="M 0 0 L 20 0" stroke="red"/><use href="#p"/>'
        '<g data-cdxml-id="3"><text>literal data-cdxml-id="4"</text></g></g></svg>'
    )
    expected = svg.replace(' data-cdxml-id="2"', "").replace(' data-cdxml-id="3"', "")
    assert svg_without_cdxml_ids(svg) == expected


def _png(path: Path) -> None:
    obj = CDXMLDocument.from_file(SAVED / "B40.cdxml").pages[0].embedded_objects[0]
    assert obj.png
    path.write_bytes(obj.png)


def test_browser_report_is_portable_and_only_contains_static_scripts(tmp_path: Path) -> None:
    ref = tmp_path / "ref.png"
    _png(ref)
    src = tmp_path / "file.cdxml"
    src.write_text("<CDXML><page/></CDXML>", encoding="utf-8")
    out = tmp_path / "out.html"
    credit = "© XYZ </script><script>unsafe()</script>"
    write_report([Pair(src, ref, credit), Pair(SAVED / "B01.cdxml", ref)], out)
    html = out.read_text(encoding="utf-8")
    assert credit not in html
    doc = fromstring(html)
    assert not doc.xpath("//script[@src]|//img[@src]|//link[@href]")
    assert len(doc.xpath("//script")) == 3 and "function comparePixels(" in html
    a, b = json.loads(doc.get_element_by_id("data").text)
    assert not a["onWhite"] and not b["onWhite"]
    assert a["regions"] == b["regions"] == [] and not a["label"]
    assert a["credit"] == credit
    assert base64.b64decode(b["reference"]) == ref.read_bytes()
    small = etree.fromstring(base64.b64decode(a["svg"]))
    assert small.findtext(NS + "desc") == credit
    # The report uses the PNG viewport for bond joins as well as dash spacing.
    source = CDXMLDocument.from_file(SAVED / "B01.cdxml")
    assert base64.b64decode(b["svg"]).decode() == source.to_svg(
        raster_size=(b["width"], b["height"])
    )


def test_white_panel_option_applies_to_all_pairs(tmp_path: Path, monkeypatch) -> None:
    ref, out = tmp_path / "ref.png", tmp_path / "white.html"
    _png(ref)
    pairs = [
        part
        for code in ("B01", "C01")
        for part in ("--pair", str(SAVED / f"{code}.cdxml"), str(ref))
    ]
    monkeypatch.setattr("sys.argv", ["svg_compare", "--on-white", *pairs, "-o", str(out)])
    main()
    data = fromstring(out.read_text(encoding="utf-8")).get_element_by_id("data")
    assert [item["onWhite"] for item in json.loads(data.text)] == [True, True]


def test_invalid_report_inputs_do_not_overwrite_existing_files(tmp_path: Path) -> None:
    ref = tmp_path / "input.png"
    ref.write_bytes(b"original")
    pair = Pair(SAVED / "B01.cdxml", ref)
    with pytest.raises(ValueError, match="differ"):
        write_report([pair], ref)
    out = tmp_path / "out.html"
    with pytest.raises(ValueError, match="PNG"):
        write_report([pair], out)
    assert ref.read_bytes() == b"original" and not out.exists()


def test_only_reference_dimensions_are_used_for_fixed_dashes(tmp_path: Path) -> None:
    ref = tmp_path / "sample.png"
    _png(ref)
    source = tmp_path / "dashes.cdxml"
    source.write_text(
        '<CDXML HashSpacing="2.49"><page Width="100" Height="100">'
        '<graphic GraphicType="Line" LineType="Dashed" BoundingBox="50 5 10 5"/>'
        "</page></CDXML>",
        encoding="utf-8",
    )
    pair = Pair(source, ref)
    payload = pair.payload()
    svg = base64.b64decode(payload["svg"]).decode()
    doc = CDXMLDocument.from_file(source)
    assert svg == doc.to_svg(raster_size=(payload["width"], payload["height"]))
    assert svg != doc.to_svg()
    assert etree.fromstring(svg.encode()).attrib == etree.fromstring(doc.to_svg().encode()).attrib


@pytest.mark.parametrize("box", [(-1, 0, 1, 1), (2, 1, 2, 3), (0, 0, 10000, 1)])
def test_invalid_focus_does_not_create_a_report(tmp_path: Path, box: tuple[int, ...]) -> None:
    ref = tmp_path / "input.png"
    _png(ref)
    pair = Pair(SAVED / "B40.cdxml", ref, regions=(Focus("outside", box),))
    dest = tmp_path / "report.html"
    with pytest.raises(ValueError, match="region outside"):
        write_report([pair], dest)
    assert not dest.exists()


@pytest.mark.parametrize("indices", [(), (-1,), (1,), (0, 0)])
def test_negative_requires_unique_regions_in_the_same_drawing(
    tmp_path: Path, indices: tuple[int, ...]
) -> None:
    ref = tmp_path / "input.png"
    _png(ref)
    pair = Pair(
        SAVED / "B40.cdxml",
        ref,
        regions=(Focus("bitmap", (0, 0, 1, 1)),),
        controls=(Negative("moved", "<svg/>", indices),),
    )
    with pytest.raises(ValueError, match="region"):
        pair.payload()
