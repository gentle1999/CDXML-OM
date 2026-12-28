"""Black-box tests. Each requirement is asserted through public OM and Canvas calls."""

from dataclasses import replace
from xml.etree import ElementTree as ET

import pytest

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas


def valid(doc):
    assert not doc.validate().errors
    return doc


def lines(svg):
    return tuple(float(t.get("y")) for t in ET.fromstring(svg).findall(".//{*}text"))


def glyphs(svg):
    return tuple(
        (t.text, float(t.get("font-size")), t.get("fill"))
        for t in ET.fromstring(svg).findall(".//{*}tspan")
    )


def open_source(source, start):
    original = valid(CDXMLDocument.from_string(source))
    if start == "xml":
        return Canvas.from_string(source, unit="pt")
    return Canvas.from_document(original, unit="pt")


@pytest.mark.parametrize("start", ["xml", "om"])
@pytest.mark.parametrize(
    "before",
    [
        'LineHeight="15" CaptionLineHeight="15"',
        'LineHeight="auto" CaptionLineHeight="auto"',
        'CaptionLineHeight="15"',
        'LineHeight="15" CaptionLineHeight="17"',
    ],
    ids=["equal", "equal-auto", "inherited-control", "distinct-control"],
)
def test_adjust_both_leading_values(start, before):
    source = (
        '<CDXML><page id="1" BoundingBox="0 0 350 240">'
        f'<t id="2" p="20 40" {before}><s>AB\nCD</s></t></page></CDXML>'
    )
    native = CDXMLDocument.from_string(source)
    native.get(2).line_height = native.get(2).caption_line_height = 32
    expected = (40.0, 72.0)
    assert lines(valid(native).to_svg(strict=True)) == expected
    board = open_source(source, start)
    title = board.get(2)
    target = title.units.length(32)
    paragraph = replace(title.lettering.paragraph, leading=target, default_leading=target)
    title.lettering = replace(title.lettering, paragraph=paragraph)
    retained, rebuilt = board.layout(), board.rebuild()
    for drawing in retained, rebuilt:
        valid(drawing.to_document())
    reopened = Canvas.from_string(retained.to_cdxml(), unit="pt")
    assert lines(rebuilt.to_svg()) == expected
    got = (
        lines(retained.to_svg()),
        lines(reopened.to_svg()),
        reopened.get(2).lettering.paragraph.leading,
    )
    assert got == (expected, expected, target)


@pytest.mark.parametrize("start", ["xml", "om"])
@pytest.mark.parametrize("node_color", ["", 'color="0"', 'color="2"'], ids=["root", "black", "red"])
def test_inherited_label_color(start, node_color):
    source = (
        '<CDXML LabelColor="2"><colortable><color r="1" g="0" b="0"/></colortable>'
        '<page id="1" BoundingBox="0 0 200 180"><fragment id="2">'
        f'<n id="3" p="45 65" Element="8" {node_color}/></fragment></page></CDXML>'
    )
    c = open_source(source, start)
    native = valid(CDXMLDocument.from_string(source))
    expected = (("O", 10.0, "#000000" if node_color == 'color="0"' else "#ff0000"),)
    assert glyphs(native.to_svg(strict=True)) == glyphs(c.to_svg()) == expected
    rebuilt = c.rebuild()
    valid(rebuilt.to_document())
    assert glyphs(rebuilt.to_svg()) == expected


@pytest.mark.parametrize("start", ["xml", "om"])
@pytest.mark.parametrize("scope", ["document", "local"], ids=["inherited", "explicit-control"])
@pytest.mark.parametrize("interior", [False, True], ids=["terminal", "internal"])
def test_scaled_carbon_labels(start, scope, interior):
    setting = "ShowNonTerminalCarbonLabels" if interior else "ShowTerminalCarbonLabels"
    attr = f'{setting}="yes"'
    root, local = (attr, "") if scope == "document" else ("", attr)
    more = '<n id="6" p="95 65"/><b id="7" B="4" E="6"/>' if interior else ""
    source = (
        f'<CDXML LabelSize="12" {root}><page id="1" BoundingBox="0 0 230 180">'
        f'<fragment id="2"><n id="3" p="45 65" {local}/><n id="4" p="75 65" {local}/>'
        f'<b id="5" B="3" E="4"/>{more}</fragment></page></CDXML>'
    )
    c = open_source(source, start)
    native = valid(CDXMLDocument.from_string(source))
    native.get(2).geometry.scale(2, origin=(0, 0), scale_strokes=True)
    c.get(2).scale(2, origin=(0, 0))
    expected = (("C", 24.0, "#000000"),) * (1 if interior else 2)
    retained, rebuilt = c.layout(), c.rebuild()
    for doc in native, retained.to_document(), rebuilt.to_document():
        valid(doc)
    assert glyphs(native.to_svg(strict=True)) == glyphs(retained.to_svg()) == expected
    assert glyphs(Canvas.from_string(retained.to_cdxml(), unit="pt").to_svg()) == expected
    assert glyphs(rebuilt.to_svg()) == expected


@pytest.mark.parametrize("history", ["new", "preview", "reopen"])
def test_new_carbon_label_in_inherited_document(history):
    # An imported empty sheet can accept newly created Canvas graphs.
    c = Canvas.from_string(
        '<CDXML LabelSize="12" ShowTerminalCarbonLabels="yes">'
        '<page id="1" BoundingBox="0 0 230 180"/></CDXML>',
        unit="pt",
    )
    m = c.pages[0].molecule()
    m.bond(m.atom("C", at=(45, 65)), m.atom("C", at=(75, 65)))
    if history == "preview":
        c.layout()
    if history == "reopen":
        xml = c.to_cdxml()
        key = c.object_id(m)
        c = Canvas.from_string(xml, unit="pt")
        m = c.get(key)
    m.scale(2, origin=(0, 0))
    expected = (("C", 24.0, "#000000"),) * 2
    for d in c.layout(), c.rebuild():
        valid(d.to_document())
        assert glyphs(d.to_svg()) == expected


@pytest.mark.parametrize("history", ["raw", "authored"])
@pytest.mark.parametrize("visible", [False, True], ids=["hidden", "visible-control"])
def test_scale_visible_carbons_connected_only_by_hidden_bond(history, visible):
    if history == "raw":
        flag = "yes" if visible else "no"
        native = CDXMLDocument.from_string(
            '<CDXML><page id="1" BoundingBox="0 0 230 180"><fragment id="2">'
            '<n id="3" p="45 65"/><n id="4" p="75 65"/>'
            f'<b id="5" B="3" E="4" Visible="{flag}"/></fragment></page></CDXML>'
        )
        key = 2
    else:
        original = Canvas(unit="pt")
        m = original.add_page(width=230, height=180).molecule()
        edge = m.bond(m.atom("C", at=(45, 65)), m.atom("C", at=(75, 65)))
        native = original.to_document()
        key = original.object_id(m)
        native.get(original.object_id(edge)).visible = visible
    board = Canvas.from_document(valid(native), unit="pt")
    native.get(key).geometry.scale(2, origin=(0, 0), scale_strokes=True)
    board.get(key).scale(2, origin=(0, 0))
    expected = () if visible else (("C", 20.0, "#000000"),) * 2
    retained, rebuilt = board.layout(), board.rebuild()
    for doc in native, retained.to_document(), rebuilt.to_document():
        valid(doc)
    assert glyphs(native.to_svg(strict=True)) == glyphs(retained.to_svg()) == expected
    assert glyphs(Canvas.from_string(retained.to_cdxml(), unit="pt").to_svg()) == expected
    assert glyphs(rebuilt.to_svg()) == expected


@pytest.mark.parametrize("ink,index,expected", [("black", 0, "#000000"), ("blue", 3, "#0000ff")])
def test_override_inherited_label_color(ink, index, expected):
    source = (
        '<CDXML LabelColor="2"><colortable><color r="1" g="0" b="0"/>'
        '<color r="0" g="0" b="1"/></colortable>'
        '<page id="1" BoundingBox="0 0 200 180"><fragment id="2">'
        '<n id="3" p="45 65" Element="8"/></fragment></page></CDXML>'
    )
    board = open_source(source, "xml")
    assert glyphs(board.to_svg()) == (("O", 10.0, "#ff0000"),)
    board.get(3).color = ink
    native = CDXMLDocument.from_string(source)
    native.get(3).color = index
    retained, rebuilt = board.layout(), board.rebuild()
    for doc in native, retained.to_document(), rebuilt.to_document():
        valid(doc)
    assert (
        glyphs(native.to_svg(strict=True)) == glyphs(rebuilt.to_svg()) == (("O", 10.0, expected),)
    )
    assert glyphs(retained.to_svg()) == glyphs(rebuilt.to_svg())


@pytest.mark.parametrize("override", [False, True])
@pytest.mark.parametrize("preview", [False, True])
def test_returning_to_inherited_atom_ink_keeps_the_next_native_default_live(override, preview):
    caption = '<t p="42 69" LabelColor="3"><s size="10">O</s></t>' if override else ""
    source = (
        '<CDXML LabelColor="2"><colortable><color r="1" g="0" b="0"/>'
        '<color r="0" g="0" b="1"/></colortable>'
        '<page id="1" BoundingBox="0 0 300 190"><fragment id="2">'
        f'<n id="3" Element="8" p="45 65">{caption}</n></fragment></page></CDXML>'
    )
    c = open_source(source, "xml")
    atom = c.get(3)
    atom.color = "black"
    if preview:
        assert glyphs(c.to_svg())[0][2] == "#000000"
    atom.color = "red"
    for drawing in c.layout(), c.rebuild():
        doc = valid(CDXMLDocument.from_string(drawing.to_cdxml()))
        assert doc.pages[0].fragments[0].nodes[0].color is None
        assert glyphs(doc.to_svg(strict=True))[0][2] == ("#0000ff" if override else "#ff0000")
        doc.root.label_color = 0
        assert glyphs(doc.to_svg(strict=True))[0][2] == ("#0000ff" if override else "#000000")
