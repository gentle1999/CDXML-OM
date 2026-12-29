from __future__ import annotations

import pytest
from lxml import etree
from tests.unit.svg.support import NS, SAVED, by_id, render

from cdxml_om import BoundingBox, CDXMLDocument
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


def test_mixed_caption_uses_font_leading_but_keeps_the_saved_clearance_for_scripts():
    svg = render(
        '<t id="1" p="411.4 416.25" BoundingBox="376.42 403.71 446.38 433.21" '
        'LineHeight="auto" Justification="Center" LineStarts="9 22">'
        '<s font="4" size="12">Dopamine\n</s><s font="2" size="12">b</s>'
        '<s font="4" size="12">-hydroxylase</s></t>'
        '<t id="2" p="185.65 233.43" BoundingBox="185.65 223.38 254.55 249.68" '
        'LineHeight="auto" LineStarts="7 16">'
        '<s font="2" size="10">D</s><s font="3" size="10">G</s>'
        '<s font="3" size="10" face="32">sol</s><s font="3" size="10"> \nT = 323 K</s></t>',
        resources=TABLES.replace(
            "</fonttable>", '<font id="4" name="Times New Roman"/></fonttable>'
        ),
    )
    assert float(by_id(svg, 1)[1].get("y")) == pytest.approx(416.25 + 12 * 2355 / 2048)
    assert float(by_id(svg, 2)[1].get("y")) == pytest.approx(246.58)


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


def test_explicit_label_display_overrides_a_stale_formula_direction() -> None:
    svg = render(
        '<fragment><n id="2" p="20 20" Element="7" NumHydrogens="2" LabelDisplay="Left">'
        '<t p="16.4 23.9" BoundingBox="16.4 15.56 35.01 26.1" LabelJustification="Left" '
        'LabelAlignment="Right"><s size="10" face="96">NH2</s></t></n>'
        '<n id="3" p="70 20" Element="7" NumHydrogens="2" LabelDisplay="Right">'
        '<t p="73.6 23.9" LabelJustification="Right" LabelAlignment="Left">'
        '<s size="10" face="96">NH2</s></t></n></fragment>'
    )
    for key, value in ((2, "NH2"), (3, "H2N")):
        label = by_id(svg, key)
        assert "".join(label.itertext()) == value
        assert [s.text for s in label.iter(NS + "tspan") if s.get("font-size") == "7.5"] == ["2"]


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


def test_inline_symbol_letters_keep_their_own_advance_between_font_changes():
    doc = CDXMLDocument.from_string(
        f'<CDXML BoundingBox="0 0 120 60">{TABLES}<page><t id="1" p="60 30" Justification="Center">'
        '<s font="3">+ </s><s font="2">a</s><s font="3">,</s>'
        '<s font="2">b</s><s font="3">-X</s></t></page></CDXML>'
    )
    for pixels in (None, (500, 250)):
        svg = etree.fromstring(doc.to_svg(strict=True, padding=0, raster_size=pixels).encode())
        label = by_id(svg, 1)
        runs = list(label.iter(NS + "tspan"))
        assert "".join(label.itertext()) == "+ α,β-X"
        for greek in (runs[1], runs[3]):
            assert greek.get("font-family").startswith("Symbol, Times New Roman")
            assert greek.get("textLength") is None and greek.get("lengthAdjust") is None
        assert runs[2].get("font-family").startswith("Arial")
        if pixels:
            # Keep the Symbol runs separate so a shaping engine cannot
            # substitute the neighboring Latin font for the Greek glyphs.
            assert all(len(line) == 1 for line in label)
            assert [float(line.get("x")) for line in label] == pytest.approx(
                [43.40332, 52.02148, 58.33008, 61.10840, 66.59668]
            )
        else:
            assert len(label) == 1


def test_symbol_after_a_kerned_arial_black_abbreviation_keeps_its_own_face():
    fonts = TABLES.replace("</fonttable>", '<font id="4" name="Arial Black"/></fonttable>')
    doc = CDXMLDocument.from_string(
        f'<CDXML BoundingBox="0 0 120 60">{fonts}<page><t id="1" p="10 30">'
        '<s font="4" size="10">PPAR</s><s font="2" size="14" face="1">g</s></t>'
        "</page></CDXML>"
    )
    ras = etree.fromstring(doc.to_svg(strict=True, padding=0, raster_size=(500, 250)).encode())
    latin, greek = by_id(ras, 1)
    assert latin[0].text == "PPAR"
    assert greek[0].text == "γ" and greek[0].get("font-family").startswith("Symbol,")
    assert float(greek.get("x")) == pytest.approx(39.1504)
    assert float(greek[0].get("stroke-width")) == pytest.approx(0.28)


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


@pytest.mark.parametrize(
    ("value", "counts", "charges"),
    [
        ("1. OsO4", ["4"], []),
        ("2. H2O2, NaOH", ["2", "2"], []),
        ("C6H5CH3, 60°C, 48h", ["6", "5", "3"], []),
        ("KF, 18-crown-6", [], []),
        ("DIBAL-H", [], []),
        ("R'-N3", ["3"], []),
        ("PR'3 ( NR\"3)", ["3", "3"], []),
        ("PR′3 ( NR″3)", ["3", "3"], []),
        ("ADP + H+", [], ["+"]),
        ("H3O+, Hg", ["3"], ["+"]),
        ("CH3-CH3 + OH•", ["3", "3"], ["•"]),
        ("13CH3 + Cu+2", ["3"], ["+2"]),
        ("[Cu(H2O)6]2+", ["2", "6", "2"], ["+"]),
    ],
)
def test_chemical_face_preserves_step_numbers_operators_and_conditions(value, counts, charges):
    svg = render(f'<t p="4 20"><s face="97" size="10">{value}</s></t>')
    line = svg.find(".//" + NS + "text")
    assert "".join(line.itertext()) == value
    lower, upper = [], []
    y = 0.0
    for span in line:
        assert span.get("font-weight") == "bold"
        y += float(span.get("dy", "0"))
        assert span.get("font-size") == ("7.5" if y else "10")
        if y:
            (lower if y > 0 else upper).append(span.text)
    assert lower == counts and upper == charges


def test_auto_script_crosses_run_boundaries_but_never_overrides_explicit_script():
    svg = render(
        '<t p="2 20"><s face="64">13</s><s face="96">CH</s>'
        '<s color="4" face="96">3</s><s face="96">-</s>'
        '<s face="96">OH</s><s face="32">X</s><s face="0">2+</s></t>',
        resources=TABLES,
    )
    parts = svg.findall(".//" + NS + "tspan")
    assert [s.text for s in parts] == ["13", "CH", "3", "-", "OH", "X", "2+"]
    assert [s.get("font-size") for s in parts] == ["7.5", "10", "7.5", "10", "10", "7.5", "10"]
    assert parts[0].get("dy") == "-3.75" and parts[2].get("dy") == parts[5].get("dy") == "2.25"
    assert parts[2].get("fill") == "#8000ff"


@pytest.mark.parametrize(
    ("kind", "logical", "printed"),
    [
        ("Fragment", "OR", "RO"),
        ("Fragment", "OR'", "R'O"),
        ("Fragment", "NO2", "O2N"),
        ("Fragment", "CO2H", "HO2C"),
        ("Formula", "COOH", "HOOC"),
        ("Fragment", "CH2Cl", "ClH2C"),
        ("Fragment", "OtBu", "tBuO"),
        ("Fragment", "N(CH3)2", "(H3C)2N"),
        ("Fragment", "C6H5", "C6H5"),
        ("Fragment", "A (label)", "A (label)"),
        ("Fragment", "C(O", "C(O"),
        ("GenericNickname", "R2", "R2"),
        ("Unspecified", "EWG", "EWG"),
    ],
)
def test_right_aligned_condensed_formula_keeps_its_attachment_unit(kind, logical, printed):
    svg = render(
        f'<fragment><n id="2" p="30 10" NodeType="{kind}">'
        '<t p="33.6 13.6" LabelAlignment="Right" Justification="Right">'
        f'<s face="96">{logical}</s></t></n></fragment>'
    )
    assert "".join(by_id(svg, 2).itertext()) == printed


def test_condensed_formula_moves_the_color_and_size_with_each_unit():
    svg = render(
        '<fragment><n id="2" p="45 10" NodeType="Fragment">'
        '<t p="48 14" LabelAlignment="Right" Justification="Right">'
        '<s face="96" color="4" size="12">CO2</s><s face="96" size="10">Me</s></t></n></fragment>',
        resources=TABLES,
    )
    parts = svg.findall(".//" + NS + "tspan")
    assert [s.text for s in parts] == ["Me", "O", "2", "C"]
    assert [s.get("font-size") for s in parts] == ["10", "12", "9", "12"]
    assert [s.get("fill") for s in parts] == ["#000000"] + ["#8000ff"] * 3


def test_native_auto_pitch_uses_the_largest_face_and_preserves_empty_lines():
    svg = render(
        '<t p="10 20" LineHeight="auto" LineStarts="2 3 5 6">'
        '<s font="3" size="8">A\n\n</s><s font="3" size="16">B\nC</s></t>'
        '<t p="10 100" LineHeight="auto" CaptionLineHeight="13">'
        '<s font="3" size="10">A\nB</s></t>',
        resources=TABLES,
    )
    pitch = 16 * 2355 / 2048
    assert [float(t.get("y")) for t in svg.iter(NS + "text")] == pytest.approx(
        [20, 20 + 2 * pitch, 20 + 3 * pitch, 100, 113]
    )


def test_fixed_wrap_width_reflows_saved_breaks_retaining_runs_and_hard_breaks():
    doc = CDXMLDocument.from_string(
        '<CDXML><fonttable><font id="3" name="Times New Roman"/></fonttable><page>'
        '<t id="2" p="10 15" WordWrapWidth="82" LineStarts="4 13" LineHeight="auto">'
        '<s font="3" size="10">MMMMMM-</s><s font="3" size="10">MMMMMM\n12345</s>'
        "</t></page></CDXML>"
    )
    text = doc.pages[0].texts[0]

    def rows():
        return [
            "".join(line.itertext()) for line in by_id(etree.fromstring(doc.to_svg().encode()), 2)
        ]

    assert rows() == ["MMMMMM-", "MMMMMM", "12345"]
    text.word_wrap_width = 160
    assert rows() == ["MMMMMM-MMMMMM", "12345"]
    assert text.plain_text == "MMMMMM-MMMMMM\n12345"


def test_centered_caption_ignores_trailing_space_when_placing_visible_letters():
    svg = render('<t p="86 36" Justification="Center"><s size="10">ABC \nABC</s></t>')
    first, second = list(svg.iter(NS + "text"))
    assert "".join(first.itertext()) == "ABC "
    assert float(first.get("x")) - float(second.get("x")) == pytest.approx(
        10 * 569 / 4096, abs=1e-5
    )


def test_300_dpi_label_snaps_each_script_to_the_frame_without_moving_vector_text():
    doc = CDXMLDocument.from_string(
        f"<CDXML>{TABLES}<page>"
        '<t id="2" p="12.12 12.05"><s font="3" face="96" size="10">H2O+</s></t>'
        '<t id="3" p="44 44" RotationAngle="1966080"><s font="3" size="10">Water</s></t>'
        "</page></CDXML>"
    )
    frame = BoundingBox(0, 0, 120, 72)
    saved = doc.to_string()

    def labels(size=None):
        return etree.fromstring(doc.to_svg(frame=frame, padding=0, raster_size=size).encode())

    vector = labels()
    native = labels((500, 300))
    parts = list(by_id(native, 2).iter(NS + "tspan"))
    assert [part.text for part in parts] == ["H", "2", "O", "+"]
    # Full-size glyphs return to the same baseline across the subscript.
    assert [float(part.get("dy")) for part in parts] == pytest.approx(
        [-0.11, 2.175, -2.175, -3.585]
    )
    assert parts[0].get("dx") == "-0.12"
    assert parts[0].get("stroke-width") == "0.12"
    water = by_id(native, 3)
    assert water.get("transform") == by_id(vector, 3).get("transform") == "rotate(30 44 44)"
    # Page coordinates (43.92, 43.89) after snapping, expressed in the
    # rotated baseline system. Each letter remains selectable.
    run = water[0][0]
    assert run.text == "Water"
    dx, dy = [list(map(float, run.get(key).split())) for key in ("dx", "dy")]
    assert len(dx) == len(dy) == 5
    assert (dx[0], dy[0]) == pytest.approx((-0.12428, -0.05526))
    for svg in (vector, labels((1000, 600)), labels((400, 240)), labels()):
        assert all(part.get("dx") is None for part in svg.iter(NS + "tspan"))
    assert etree.tostring(labels((500, 300))) == etree.tostring(native)
    assert doc.to_string() == saved


def test_explicit_font_without_a_face_selects_plain_text_even_with_chemical_defaults():
    doc = CDXMLDocument.from_string(
        f'<CDXML LabelFace="96" CaptionFace="97">{TABLES}<page>'
        '<fragment><n id="2" p="18 20" NodeType="Unspecified">'
        '<t p="15 24"><s font="3" size="10">CD3</s></t></n></fragment>'
        '<t id="3" p="10 40"><s font="3">CD3</s></t>'
        '<t id="4" p="10 60"><s>CD3</s></t>'
        '<t id="5" p="10 80"><s font="3" face="96">CD3</s></t>'
        "</page></CDXML>"
    )
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    for i in (2, 3):
        (run,) = by_id(svg, i).iter(NS + "tspan")
        assert run.text == "CD3" and run.get("font-weight") is None
    for i in (4, 5):
        label, sub = by_id(svg, i).iter(NS + "tspan")
        assert (label.text, sub.text) == ("CD", "3")
        assert float(sub.get("dy")) > 0
        assert (sub.get("font-weight") == "bold") is (i == 4)


def test_empty_one_twip_fragment_does_not_invent_a_carbon_label():
    doc = CDXMLDocument.from_string(
        '<CDXML ShowNonTerminalCarbonLabels="no"><page>'
        '<fragment id="1" BoundingBox="22.62 36.76 22.67 36.81">'
        '<n id="2" p="22.67 36.81"/></fragment>'
        '<fragment><n id="3" p="54 14" ShowNonTerminalCarbonLabels="yes"/></fragment>'
        "</page></CDXML>"
    )
    original = doc.to_string()

    def glyphs():
        return [
            t.text for t in etree.fromstring(doc.to_svg(strict=True).encode()).iter(NS + "tspan")
        ]

    assert glyphs() == ["C"]
    assert doc.to_string() == original
    atom = doc.pages[0].fragments[0].nodes[0]
    atom.num_hydrogens = 0
    assert glyphs() == ["C", "C"]
    atom.num_hydrogens = None
    atom.element = 8
    assert sorted(glyphs()) == ["C", "O"]


def test_stereo_label_offsets_are_limited_to_the_600_dpi_export_grid():
    doc = CDXMLDocument.from_file(SAVED / "B04.cdxml")
    original = doc.to_string()

    def labels(size):
        svg = etree.fromstring(doc.to_svg(strict=True, raster_size=size).encode())
        return {t.text: (t.get("dx"), t.get("dy")) for t in svg.iter(NS + "tspan")}

    assert labels((1252, 328)) == dict.fromkeys(("(E)", "(Z)"), ("-0.06", "0.12"))
    assert labels(None) == labels((1252, 440)) == dict.fromkeys(("(E)", "(Z)"), (None, None))
    assert doc.to_string() == original


def test_rotated_atom_anchors_and_centered_kerning_use_the_native_grid():
    doc = CDXMLDocument.from_string(
        f'<CDXML>{TABLES}<page><fragment><n p="350.25 364.28" NodeType="Fragment" NeedsClean="yes">'
        '<t id="3" p="345.14 363.88" LabelAlignment="Left" LabelJustification="Left" '
        'RotationAngle="3538944"><s font="3" size="10" face="96">KMnO4</s></t></n></fragment>'
        '<t id="4" p="50 60" Justification="Center"><s font="3" size="10">Tyr</s></t>'
        "</page></CDXML>"
    )
    frame = BoundingBox(0, 0, 480, 480)
    raster = etree.fromstring(doc.to_svg(frame=frame, padding=0, raster_size=(2000, 2000)).encode())
    word, count = by_id(raster, 3)[0]
    assert word.text == "KMnO" and count.text == "4" and count.get("font-size") == "7.5"
    assert float(word.get("dy").split()[0]) == pytest.approx(-0.3602)
    assert float(count.get("dy")) == pytest.approx(2.04756)
    label = by_id(raster, 4)[0]
    assert label.get("text-anchor") == "middle" and label.get("font-kerning") == "normal"
    assert list(map(float, label[0].get("dx").split())) == pytest.approx([-0.09496, -0.03664, 0.04])
    assert ' dx="' not in doc.to_svg(frame=frame, padding=0)


def test_native_grid_does_not_kern_across_a_change_of_point_size():
    doc = CDXMLDocument.from_string(
        f'<CDXML>{TABLES}<page><t id="1" p="10 24"><s font="3" size="12">CANDIDA</s>'
        '<s font="3" size="9"> (in women)</s></t></page></CDXML>'
    )
    frame = BoundingBox(0, 0, 120, 48)
    raster = etree.fromstring(doc.to_svg(frame=frame, padding=0, raster_size=(500, 200)).encode())
    title, detail = by_id(raster, 1)
    assert title[0].text == "CANDIDA" and detail[0].text == " (in women)"
    assert float(detail.get("x")) == pytest.approx(64.006, abs=0.001)
    assert len(by_id(etree.fromstring(doc.to_svg().encode()), 1)) == 1


def test_native_grid_uses_the_contact_glyph_advance_including_kerning_and_script_size():
    doc = CDXMLDocument.from_string(
        f'<CDXML>{TABLES}<page><fragment><n p="256.59 409.45" NodeType="Fragment">'
        '<t id="1" p="252.28 413.77" LabelAlignment="Left"><s font="3" size="12">FADH</s>'
        '<s font="3" size="12" face="32">2</s></t></n>'
        '<n p="819.99 229.16" NodeType="GenericNickname"><t id="2" p="822.76 233.06" '
        'Justification="Right" LabelAlignment="Right">'
        '<s font="3" size="10" face="96">R1</s></t></n>'
        '<n p="1424.46 212.79" NodeType="GenericNickname"><t id="3" p="1433.61 216.69" '
        'Justification="Right" LabelAlignment="Right">'
        '<s font="3" size="10" face="96">R1</s></t></n>'
        '<n p="40 20" NodeType="GenericNickname"><t id="4" p="46.08 23.9" '
        'Justification="Right" LabelAlignment="Right">'
        '<s font="3" size="10" face="96">R1</s></t></n>'
        "</fragment></page></CDXML>"
    )
    frame = BoundingBox(0, 0, 1536, 480)
    raster = etree.fromstring(doc.to_svg(frame=frame, padding=0, raster_size=(6400, 2000)).encode())
    # The last R group has a manual offset and only snaps to the pixel grid.
    for index, expected in enumerate([253.2, 821.97, 1432.17, 46.05], 1):
        line = by_id(raster, index)[0]
        start = float(line.get("x")) + float(line[0].get("dx").split()[0])
        assert start == pytest.approx(expected, abs=0.01)
        assert float(line[-1].get("dy")) > 0
    assert ' dx="' not in doc.to_svg(frame=frame, padding=0)


def test_native_grid_preserves_underline_position_run_boundaries_and_italic_symbol():
    doc = CDXMLDocument.from_string(
        f"<CDXML>{TABLES}<page>"
        '<t id="1" p="18.5 22"><s font="3" size="18" face="4" color="4">Test</s></t>'
        '<t id="2" p="10 45"><s font="3" size="10" face="1">T</s>'
        '<s font="3" size="10">op</s></t>'
        '<t id="3" p="40 45"><s font="3" size="10">+ </s>'
        '<s font="2" size="10" face="2">b</s></t></page></CDXML>'
    )
    frame = BoundingBox(0, 0, 120, 60)
    vector = doc.to_svg(frame=frame, padding=0)
    raster = etree.fromstring(doc.to_svg(frame=frame, padding=0, raster_size=(500, 250)).encode())
    text, rule = by_id(raster, 1)
    assert rule.tag == NS + "line" and rule.get("stroke") == text[0].get("fill") == "#8000ff"
    assert float(rule.get("stroke-width")) == pytest.approx(18 * 150 / 2048, abs=1e-5)
    assert float(rule.get("y1")) == pytest.approx(24.44641)
    assert text[0].get("text-decoration") is None
    bold, plain = by_id(raster, 2)
    assert bold[0].text == "T" and plain[0].text == "op"
    assert float(plain.get("x")) == pytest.approx(10 + 10 * 1251 / 2048)
    greek = by_id(raster, 3)[-1]
    assert greek[0].text == "β" and greek[0].get("font-style") is None
    assert greek.get("transform").startswith("matrix(1 0 -0.35 1 ")
    assert 'text-decoration="underline"' in vector and 'font-style="italic"' in vector
    assert doc.to_svg(frame=frame, padding=0) == vector


def test_automatic_caption_reflows_cached_line_ends_without_losing_an_authored_break():
    doc = CDXMLDocument.from_string(
        f'<CDXML>{TABLES}<page><t id="1" p="20 30" LineHeight="auto" LineStarts="10 13 24">'
        '<s font="3" face="1" size="12">Lysosomes &amp; \nPeroxisomes</s></t>'
        '<t id="2" p="20 90" LineHeight="auto" LineStarts="6"><s>Alpha Beta</s></t>'
        "</page></CDXML>"
    )
    before = doc.to_string()
    svg = etree.fromstring(doc.to_svg(strict=True).encode())
    assert ["".join(t.itertext()) for t in by_id(svg, 1)] == ["Lysosomes & ", "Peroxisomes"]
    assert ["".join(t.itertext()) for t in by_id(svg, 2)] == ["Alpha ", "Beta"]
    assert doc.to_string() == before
