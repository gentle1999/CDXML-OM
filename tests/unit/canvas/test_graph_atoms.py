"""Automatic labels and endpoint attachments follow the final atom specification."""

from itertools import permutations

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Node
from cdxml_om.canvas import Atom, Bond, Canvas, Molecule, sub, sup
from cdxml_om.canvas.structure import Condensed
from cdxml_om.core.errors import MutationError

SYMBOLS = ("C", "N", "O", "F", "Cl", "Fe", "H", "D", "T", "Ph", "tBu", "iPr")


def new():
    c = Canvas(unit="pt")
    m = c.add_page(width=250, height=180).molecule()
    return c, m


def reopened(c):
    return Canvas.from_string(c.to_cdxml(), unit="pt")


def snapshot(c, atom):
    doc = c.to_document()
    key = c.object_id(atom)
    node = doc.get(key)
    assert not doc.validate().errors
    prior = reopened(c)
    other = prior.get(key)
    assert type(other) is type(atom)
    assert (other.symbol, other.align) == (atom.symbol, atom.align)
    assert prior.to_svg() == c.to_svg()
    for label in node.texts:
        assert c.get(label.id) is atom
        assert prior.get(label.id) is other
    return (
        node.element,
        node.is_explicit(Node.element),
        node.node_type,
        node.isotope,
        node.is_explicit(Node.isotope),
        node.num_hydrogens,
        [
            (t.plain_text, t.justification, t.position, [(r.face, r.size) for r in t.runs])
            for t in node.texts
        ],
        [(len(f.nodes), len(f.bonds)) for f in node.fragments],
        [(b.begin_attach, b.end_attach) for b in node.parent.bonds],
        svg_without_cdxml_ids(c.to_svg()),
    )


@pytest.mark.parametrize(("old", "new_symbol"), tuple(permutations(SYMBOLS, 2)))
def test_change_of_symbol_across_preview_and_reopen(old, new_symbol):
    def run(mode):
        c, m = new()
        a = m.atom(old, at=(40, 50))
        m.bond(a, m.atom("C", at=(110, 50)))
        if mode == "preview":
            c.to_svg()
        elif mode == "reopen":
            c = reopened(c)
            a = c.find(Molecule)[0].atoms[0]
        a.symbol = new_symbol
        return snapshot(c, a)

    expected = run("fresh")
    assert run("preview") == expected
    assert run("reopen") == expected


@pytest.mark.parametrize("align", ["left", "center", "right"])
@pytest.mark.parametrize("initial", ["C", "Ph", "tBu", "iPr", "D", "T"])
def test_implicit_and_abbreviated_labels_recover_their_alignment(align, initial):
    c, m = new()
    a = m.atom(initial, at=(30, 50), align=align)
    q = reopened(c)
    b = q.get(c.object_id(a))
    assert type(b) is Atom and b.align == a.align
    a.symbol = b.symbol = "O"
    assert snapshot(c, a) == snapshot(q, b)


@pytest.mark.parametrize("symbol", ["tBu", "iPr", "condensed"])
@pytest.mark.parametrize("change", ["attach", "move", "rotate"])
def test_terminal_superscript_anchor_uses_the_final_neighbors(symbol, change):
    def draw(preview):
        c, m = new()
        if symbol == "condensed":
            inner = m.condensed(sup("a", italic=True, color="red"), "Bu", at=(70, 30))
            inner.atom("C", at=(0, 0))
            a = inner.definition
        else:
            a = m.atom(symbol, at=(70, 30))
        b = m.atom("C", at=(130, 30))
        if change != "attach":
            m.bond(a, b)
        if preview:
            c.to_svg()
        if change == "rotate":
            m.rotate(90, origin=(70, 30))
        else:
            b.position = (70, 90)
        if change == "attach":
            m.bond(a, b)
        return snapshot(c, a)

    assert draw(True) == draw(False)


@pytest.mark.parametrize(
    "parts", [("C",), ("ΔMe",), (sup("a", color="red", italic=True), "Bu", sub("2"))]
)
def test_condensed_label_keeps_the_explicit_run_styles_and_inner_graph(parts):
    c, m = new()
    graph = m.condensed(*parts, at=(60, 50), align="right", color="blue")
    child = graph.atom("N", at=(4, 7))
    handle = graph.definition
    q = reopened(c)
    other = q.get(c.object_id(handle))
    assert isinstance(other, Condensed)
    assert other.align == handle.align and other.color == handle.color
    assert other.spans == handle.spans
    assert other.contents is q.get(c.object_id(graph))
    assert other.contents.atoms == (q.get(c.object_id(child)),)
    assert q.to_svg() == c.to_svg()


def test_nested_ownership_and_composite_spans_are_read_only():
    c, m = new()
    child = m.condensed("Et", at=(40, 50))
    atom = child.atom("C", at=(0, 0))
    handle = child.definition
    initial = c.layout()
    with pytest.raises(AttributeError):
        atom.molecule = m
    with pytest.raises(AttributeError):
        handle.contents = m
    with pytest.raises(AttributeError):
        handle.spans = ()
    assert atom.molecule is child is handle.contents
    assert c.layout() is initial


@pytest.mark.parametrize("prefix", ["a", "aΔ"])
@pytest.mark.parametrize("color", ["blue", "red", None])
def test_recoloring_preserves_explicit_overrides_equal_to_either_base(prefix, color):
    def render(mode):
        c, m = new()
        child = m.condensed(sup(prefix, color=color), "Et", at=(40, 50), color="blue")
        child.atom("C", at=(0, 0))
        handle = child.definition
        if mode != "new":
            c.layout()
        if mode == "reopen":
            key = c.object_id(handle)
            c = reopened(c)
            handle = c.get(key)
        handle.color = "red"
        q = reopened(c)
        other = q.get(c.object_id(handle))
        assert other.spans == handle.spans
        assert q.to_svg() == c.to_svg()
        return c.to_svg()

    assert render("new") == render("preview") == render("reopen")


def test_imported_explicit_label_keeps_extensions_when_switching_to_carbon():
    c = Canvas.from_string(
        '<CDXML><page><fragment><n id="3" p="30 40" Element="8" Vendor="node">'
        '<t id="4" p="25 43" Vendor="caption" Justification="Right">'
        '<s size="12" face="2" Vendor="span">O</s></t></n></fragment></page></CDXML>'
    )
    c.get(3).symbol = "C"
    xml = c.to_cdxml()
    assert all(f'Vendor="{name}"' in xml for name in ("node", "caption", "span"))
    label = c.to_document().get(4)
    assert label.plain_text == "C"
    assert label.runs[0].face == 2 and label.runs[0].size == 12
    assert label.position.y == 43
    assert abs(label.position.x - 25) < 1
    assert reopened(c).to_svg() == c.to_svg()


@pytest.mark.parametrize("tag", ["t", "s"])
def test_an_extended_automatic_label_stays_explicit(tag):
    c, m = new()
    a = m.atom("O", at=(20, 50))
    src = c.to_cdxml().replace(f"<{tag} ", f'<{tag} Vendor="keep" ', 1)
    key = c.object_id(a)
    q = Canvas.from_string(src, unit="pt")
    q.get(key).symbol = "C"
    assert 'Vendor="keep"' in q.to_cdxml()
    label = q.to_document().get(key).texts[0]
    assert label.plain_text == "C" and q.get(label.id) is q.get(key)


@pytest.mark.parametrize(
    ("field", "edited"),
    [
        ('NodeType="ExternalConnectionPoint"', 'NodeType="ExternalConnectionPoint" Vendor="keep"'),
        ('Order="2"', 'Order="3"'),
        ('p="-14.4 0.0"', 'p="-14.4 1.0"'),
    ],
)
def test_an_extended_nickname_graph_is_not_destroyed_when_switching_elements(field, edited):
    c, m = new()
    a = m.atom("Ph", at=(20, 50))
    src = c.to_cdxml().replace(field, edited, 1)
    assert edited in src
    q = Canvas.from_string(src, unit="pt")
    original = q.to_cdxml()
    other = q.get(c.object_id(a))
    other.symbol = "N"
    with pytest.raises(MutationError, match="custom abbreviation"):
        q.layout()
    other.symbol = "Ph"
    assert q.to_cdxml() == original


@pytest.mark.parametrize("symbol", ["Ph", "tBu", "iPr"])
def test_private_expansion_has_the_same_coordinates_at_any_preview_scale(symbol):
    def build(preview):
        c, m = new()
        a = m.atom(symbol, at=(30, 40))
        if preview:
            c.to_svg()
        m.scale(2)
        graph = c.to_document().get(c.object_id(a)).fragments[0]
        return [node.position for node in graph.nodes]

    assert build(True) == build(False)


@pytest.mark.parametrize("element", [17, 26])
@pytest.mark.parametrize("index", [0, 1, 2])
def test_only_a_two_letter_elements_second_glyph_is_retired(element, index):
    c = Canvas.from_string(
        f'<CDXML><page><fragment><n id="1" p="20 40" Element="{element}"/>'
        '<n id="2" p="60 20"/><n id="3" p="60 60"/>'
        f'<b id="4" B="1" E="2" BeginAttach="{index}" EndAttach="3" Vendor="keep"/>'
        f'<b id="5" B="3" E="1" BeginAttach="4" EndAttach="{index}"/>'
        "</fragment></page></CDXML>",
        unit="pt",
    )
    c.get(1).symbol = "N"
    doc = c.to_document()
    assert doc.get(4).begin_attach == doc.get(5).end_attach == (None if index == 1 else index)
    assert (doc.get(4).end_attach, doc.get(5).begin_attach) == (3, 4)
    assert 'Vendor="keep"' in c.to_cdxml()


def test_removed_label_alias_is_retired_only_on_successful_publication():
    c, m = new()
    a = m.atom("O", at=(20, 50))
    bad = m.atom("N", at=(100, 50))
    m.bond(a, bad)
    saved = c.to_document()
    key = c.object_id(a)
    label = saved.get(key).texts[0].id
    assert c.get(label) is a
    a.symbol = "C"
    bad.symbol = "invalid"
    with pytest.raises(ValueError, match="unrecognized"):
        c.layout()
    assert c.get(label) is a
    assert c.object_id(a) == key
    bad.symbol = "N"
    doc = c.to_document()
    assert c.get(label) is None and doc.get(label) is None
    assert not doc.get(key).texts
    assert saved.get(label).plain_text == "O"


def test_import_retains_parallel_edges_while_connect_rejects_duplicate_identity():
    source = (
        '<CDXML><page><fragment id="1"><n id="2" p="15 30"/><n id="3" p="70 30"/>'
        '<b id="4" B="2" E="3"/><b id="5" B="2" E="3" Order="threecenter"/>'
        "</fragment></page></CDXML>"
    )
    c = Canvas.from_string(source)
    m = c.get(1)
    first, other = m.bonds
    assert c.get(4) is first and c.get(5) is other
    assert first is not other and other.order is None
    initial = c.layout()
    for bad in (first, Bond(first.end, first.start, first.order, first.style, first.color)):
        with pytest.raises(ValueError, match="already connected"):
            m.connect(bad)
    assert c.layout() is initial and c.object_id(first) == 4
    assert reopened(c).get(5).order is None


def test_an_external_reference_prevents_retirement_of_a_previously_automatic_label():
    c, m = new()
    atom = m.atom("N", at=(20, 55))
    doc = c.to_document()
    node_id = c.object_id(atom)
    label = doc.get(node_id).texts[0]
    pointer = doc.pages[0].texts.create(position=(30, 50), superseded_by=label)
    pointer.runs.create(content="original")
    drawing = Canvas.from_document(doc, unit="pt")
    drawing.get(node_id).symbol = "C"
    current = drawing.to_document()
    assert current.get(pointer.id).superseded_by is current.get(label.id)
    assert current.get(label.id).plain_text == "C"
    assert current.get(node_id).element == 6
    assert drawing.get(label.id) is drawing.get(node_id)
    assert doc.get(label.id).plain_text == "N"
