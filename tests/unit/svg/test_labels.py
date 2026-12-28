from __future__ import annotations

import pytest
from lxml import etree
from tests.unit.svg.support import NS, SAVED, by_id, render

from cdxml_om import CDXMLDocument
from cdxml_om.svg import render_page

TABLES = (
    '<colortable><color r="1" g="1" b="1"/><color r="0" g="0" b="0"/>'
    '<color r="0.5" g="0" b="1"/></colortable>'
    '<fonttable><font id="2" name="Symbol"/><font id="3" name="Arial"/></fonttable>'
)


def test_style_runs_and_multiline_baselines() -> None:
    svg = render(
        '<t p="40 20" Justification="Right" LineHeight="12" LineStarts="4 10" '
        'RotationAngle="1966080" id="2"><s font="2" size="10">D</s>'
        '<s font="3" size="10" face="7" color="4"> G\n</s>'
        '<s size="8" color="0" alpha="0.75"> energy</s></t>',
        root='color="4"',
        resources=TABLES,
    )
    assert by_id(svg, 2).get("transform") == "rotate(30 40 20)"
    lines = svg.findall(".//" + NS + "text")
    assert "".join(lines[0].itertext()) == "Δ G"
    assert [line.get("y") for line in lines] == ["20", "32", "44"]
    assert all(line.get("text-anchor") == "end" for line in lines)
    assert all(
        line.get("{http://www.w3.org/XML/1998/namespace}space") == "preserve" for line in lines
    )
    span = lines[0][1]
    assert span.get("font-family", "").startswith("Arial")
    assert span.get("font-weight") == "bold" and span.get("font-style") == "italic"
    assert span.get("text-decoration") == "underline" and span.get("fill") == "#8000ff"
    assert lines[1][0].get("opacity") == "0.75" and lines[1][0].get("fill") == "#000000"


@pytest.mark.parametrize(
    ("attrs", "ys"),
    [
        ('LineHeight="auto" BoundingBox="10 9.95 34 49.4"', ["20", "33.15", "46.3"]),
        ('LineHeight="auto" BoundingBox="10 9.95 34 36.25"', ["20", "33", "46"]),
        ('LineHeight="12" BoundingBox="10 9.95 34 49.4"', ["20", "32", "44"]),
    ],
)
def test_automatic_caption_spacing_uses_a_consistent_saved_frame(attrs: str, ys: list[str]) -> None:
    svg = render(f'<t p="10 20" {attrs}><s size="10">Test\nLine\nEnd</s></t>')
    assert [line.get("y") for line in svg.iter(NS + "text")] == ys


def test_chemical_scripts_move_the_baseline_back_after_each_span() -> None:
    svg = render(
        '<t p="0 0"><s size="10" face="96">H2O</s><s size="10" face="65">+</s>'
        '<s size="10" face="0"> test</s></t>'
    )
    spans = svg.findall(".//" + NS + "tspan")
    assert [s.text for s in spans] == ["H", "2", "O", "+", " test"]
    assert [s.get("font-size") for s in spans] == ["10", "7.5", "10", "7.5", "10"]
    assert [s.get("dy") for s in spans] == [None, "2.25", "-2.25", "-3.75", "3.75"]


def test_bold_hydrate_keeps_base_and_subscript_sizes_across_a_middle_dot() -> None:
    svg = render('<t p="0 0"><s size="10" face="97">CuSO4·H2O</s></t>')
    spans = svg.findall(".//" + NS + "tspan")
    assert [s.text for s in spans] == ["CuSO", "4", "·", "H", "2", "O"]
    assert all(s.get("font-weight") == "bold" for s in spans)
    assert [s.get("font-size") for s in spans] == ["10", "7.5", "10", "10", "7.5", "10"]


def test_document_defaults_and_transparency_apply_to_each_kind_of_text() -> None:
    svg = render(
        '<t p="50 10"><s>Top\nNext</s></t>'
        '<t p="80 40" CaptionJustification="Left"><s>Override</s></t>'
        '<fragment><n id="2" p="25 65" alpha="0.5">'
        '<t p="25 70" alpha="0.7"><s>OH</s></t></n></fragment>',
        root='CaptionLineHeight="12" CaptionJustification="Right" LabelJustification="Center"',
    )
    caption, override = svg.findall("./" + NS + "g[@data-cdxml-tag='t']")
    label = by_id(svg, 2)
    assert [t.get("y") for t in caption] == ["10", "22"]
    assert caption[0].get("text-anchor") == "end" and override[0].get("text-anchor") == "start"
    assert label.get("opacity") == "0.5" and label[0].get("opacity") == "0.7"
    assert label[0][0].get("text-anchor") == "middle"


def test_unboxed_element_uses_atom_center_and_preserves_run_attributes() -> None:
    svg = render(
        '<fragment><n id="1" p="224 260" Element="1">'
        '<t id="2" p="221 254" alpha="0.5"><s size="10" color="4">H</s></t></n>'
        '<n id="3" p="224 275" Element="1"/></fragment>',
        resources=TABLES,
    )
    text = by_id(svg, 2)
    assert text.get("opacity") == "0.5"
    assert text[0][0].get("fill") == "#8000ff"
    assert text[0].get("text-anchor") == "middle"
    assert text[0].get("x") == "224" and text[0].get("y") == "263.9"
    assert by_id(svg, 3)[0].get("y") == "278.9"


def test_saved_or_transformed_label_and_nickname_keep_their_own_baselines() -> None:
    svg = render(
        '<fragment><n p="20 30" Element="5"><t p="18 24" BoundingBox="18 16 25 24">'
        '<s>B</s></t></n><n p="40 30" Element="5"><t p="38 24" RotationAngle="65536">'
        '<s>B</s></t></n><n p="60 30" NodeType="Nickname" Element="5">'
        '<t p="58 24"><s>B</s></t></n></fragment>'
    )
    labels = svg.findall(".//" + NS + "text")
    assert [label.get("x") for label in labels] == ["18", "38", "58"]
    assert all(label.get("y") == "24" for label in labels)


def test_content_frame_tracks_new_text_and_rotation() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><t p="0 0" BoundingBox="0 -8 7 0"><s size="10">T</s></t></page></CDXML>'
    )
    page = doc.pages[0]
    page.texts[0].runs[0].content = "MMMMMM"
    assert render_page(page, frame="content").bounds.right > 45
    page.texts[0].rotation_angle = 90 * 65536
    rotated = render_page(page, frame="content")
    assert rotated.bounds.bottom > 45 and rotated.bounds.right < 15


def test_right_aligned_hydrogen_with_subscript_does_not_reverse_nicknames() -> None:
    svg = render(
        '<fragment><n id="2" p="5 5" Element="7" NumHydrogens="2">'
        '<t p="8 9" LabelAlignment="Right" Justification="Right"><s face="96">NH2</s></t></n>'
        '<n id="3" p="30 5" NodeType="Nickname"><t p="33 9" LabelAlignment="Right">'
        "<s>Ph</s></t></n></fragment>"
    )
    assert "".join(by_id(svg, 2).itertext()) == "H2N"
    assert "".join(by_id(svg, 3).itertext()) == "Ph"


@pytest.mark.parametrize("reverse", (False, True))
def test_charged_hydrogen_anchors_at_the_atom_on_nearly_straight_bonds(reverse: bool) -> None:
    bonds = ['<b id="5" B="3" E="2"/>', '<b id="6" B="2" E="4"/>']
    if reverse:
        bonds.reverse()
    for saved in (
        "",
        '<t p="3.335 3.9" LabelAlignment="Right" Justification="Right"><s face="96">SH+</s></t>',
    ):
        svg = render(
            '<fragment><n id="2" p="0 0" Element="16" Charge="1" NumHydrogens="1">'
            f'{saved}</n><n id="3" p="25 -14"/><n id="4" p="-25 14.0000001"/>'
            + "".join(bonds)
            + "</fragment>"
        )
        assert "".join(by_id(svg, 2).itertext()) == "+HS"
        assert all(by_id(svg, key).find(NS + "line") is not None for key in (5, 6))


def test_missing_and_untrusted_resources_use_safe_fallbacks() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="1" name="url(http://bad.invalid/)"/></fonttable>'
        '<page><t p="10 10"><s font="1">x</s><s color="400" font="4">y</s></t></page></CDXML>'
    )
    result = render_page(doc.pages[0])
    assert len(result.issues) == 2
    assert "bad.invalid" not in result.svg
    assert "".join(etree.fromstring(result.svg.encode()).itertext()) == "xy"


def test_font_color_edits_and_reindexing_are_visible() -> None:
    doc = CDXMLDocument.from_string(
        f'<CDXML>{TABLES}<page><t p="10 10"><s font="3" color="4">x</s></t></page></CDXML>'
    )
    first = doc.to_svg()
    doc.rename_font_id(doc.fonts[1], 11)
    doc.move_color(doc.colors[2], 2)
    assert doc.to_svg() == first
    doc.fonts[1].name = "Courier New"
    doc.colors[0].r = 1
    assert "Courier New" in doc.to_svg() and "#ff00ff" in doc.to_svg()


def test_bold_symbol_remains_editable_and_only_the_next_run_advances() -> None:
    svg = render(
        '<t id="1" p="0 0"><s font="2" face="1" size="10">a</s>'
        '<s font="3" size="10">-H</s><s font="3"> label</s></t>',
        resources=TABLES,
    )
    symbol, suffix, other = by_id(svg, 1)[0]
    assert symbol.text == "α" and symbol.get("textLength") == "6.31"
    assert symbol.get("stroke") == symbol.get("fill") and symbol.get("stroke-width") == "0.2"
    assert suffix.text == "-H" and suffix.get("dx") == "0.2"
    assert other.get("dx") is None and other.get("stroke") is None


def test_saved_caption_offsets_are_limited_to_the_native_export_grid() -> None:
    doc = CDXMLDocument.from_file(SAVED / "B30.cdxml")
    source = doc.to_string()
    vector = doc.to_svg(strict=True)
    raster = etree.fromstring(doc.to_svg(strict=True, raster_size=(1285, 381)).encode())
    for identifier in (14640, 14641):
        caption = by_id(raster, identifier)[0]
        assert float(caption[0].attrib["dy"]) * 600 / 72 == pytest.approx(2)
        assert caption.get("y") == ("110" if identifier == 14640 else "139")
    for frame, size in [
        ("auto", None),
        ("auto", (643, 191)),
        ("auto", (1285, 400)),
        ("content", (1285, 381)),
        ("page", (1285, 381)),
    ]:
        svg = etree.fromstring(doc.to_svg(strict=True, frame=frame, raster_size=size).encode())
        assert not by_id(svg, 14640)[0][0].get("dy")
    assert doc.to_svg(strict=True) == vector and doc.to_string() == source


def test_caption_shifts_are_relative_and_do_not_accumulate_on_subscripts() -> None:
    doc = CDXMLDocument.from_file(SAVED / "B10.cdxml")
    raster = etree.fromstring(doc.to_svg(strict=True, raster_size=(603, 166)).encode())
    spans = by_id(raster, 14629)[0]
    assert [s.text for s in spans] == ["H", "2", "O ", "Sample"]
    baseline = 0.0
    for span, expected in zip(spans, (0.24, 2.7, 0.06, -0.18), strict=True):
        baseline += float(span.attrib.get("dy", "0"))
        assert baseline == pytest.approx(expected)
    original = by_id(etree.fromstring(doc.to_svg(strict=True).encode()), 14629)[0]
    assert [s.get("dy") for s in original] == [None, "2.7", "-2.7", None]


def test_rotated_caption_keeps_its_saved_baseline() -> None:
    doc = CDXMLDocument.from_file(SAVED / "B41.cdxml")
    raster = etree.fromstring(doc.to_svg(strict=True, raster_size=(848, 197)).encode())
    assert by_id(raster, 14629)[0][0].get("dy") is None
    assert by_id(raster, 14630)[0][0].get("dy") == "0.24"


@pytest.mark.parametrize(
    "attrs,run",
    [
        ('p="5 20"', 'font="3"'),
        ('p="5 20" BoundingBox="35 11 42 22"', 'font="3"'),
        ('p="5 20" BoundingBox="5 11 12 22"', 'font="3" face="4"'),
        ('p="5 20" BoundingBox="5 11 12 22"', 'font="2"'),
    ],
)
def test_caption_baseline_requires_matching_box_face_and_font(attrs: str, run: str) -> None:
    doc = CDXMLDocument.from_string(
        f'<CDXML BoundingBox="0 0 44 32">{TABLES}<page>'
        f'<t id="2" {attrs}><s {run} size="10">H</s></t></page></CDXML>'
    )
    assert doc.to_svg(raster_size=(400, 300), strict=True) == doc.to_svg(strict=True)
