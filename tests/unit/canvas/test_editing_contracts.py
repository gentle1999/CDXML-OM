"""An observation or save boundary must preserve the next intended edit."""

from dataclasses import astuple

import pytest
from tests.paths import FIXTURES

from cdxml_om import CDXMLDocument, GraphicType
from cdxml_om.canvas import Canvas, EnergyProfile, Molecule

PUBLIC = FIXTURES / "literature" / "feng-2026"
PAIR = (
    '<CDXML><page><t id="1" p="10 20"><s size="10">ABC</s></t>'
    '<t id="2" p="30 40"><s size="10">DEF</s></t></page></CDXML>'
)


@pytest.mark.parametrize("publish", [True, False])
def test_reading_and_reassigning_the_center_is_a_noop(publish):
    doc = CDXMLDocument.from_string(PAIR)
    first, second = doc.get(1), doc.get(2)
    selection = doc.geometry(first, second)
    first.runs[0].size = 35
    if publish:
        doc.to_string()
    selection.position = selection.position
    saved = CDXMLDocument.from_string(doc.to_string())
    assert [astuple(saved.get(i).position) for i in (1, 2)] == [(10, 20), (30, 40)]


@pytest.mark.parametrize("publish", [True, False])
def test_changing_kind_also_changes_available_handles(publish):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><graphic id="1" GraphicType="Line" Head3D="30 40 7" '
        'Tail3D="10 25 8" BoundingBox="30 40 10 25" AngularSize="45"/></page></CDXML>'
    )
    item = doc.get(1)
    item.graphic_type = GraphicType("Rectangle")
    if publish:
        doc.to_string()
    assert item.geometry.head is None


@pytest.mark.parametrize("new_symbol", ["N", "C"])
def test_atom_edits_ignore_the_presence_of_a_preview(new_symbol):
    def run(preview):
        c = Canvas(unit="pt")
        m = c.add_page(width=120, height=70).molecule()
        one = m.atom("O", at=(30, 35))
        m.bond(one, m.atom("C", at=(83, 35)))
        if preview:
            c.to_svg()
        one.symbol = new_symbol
        doc = c.to_document()
        n = doc.get(c.object_id(one))
        return n.element, n.num_hydrogens, [t.plain_text for t in n.texts]

    assert run(True) == run(False)


@pytest.mark.parametrize("custom", [False, True])
def test_new_bonds_inherit_one_pen_before_and_after_layout(custom):
    def run(preview):
        attrs = (
            'LineWidth="1.5" BoldWidth="3.5" HashSpacing="3.8" MarginWidth="2"' if custom else ""
        )
        c = Canvas.from_string(
            f'<CDXML {attrs}><page id="1" Width="360" Height="400"/></CDXML>', unit="pt"
        )
        m = c.pages[0].molecule()
        edge = m.bond(m.atom("C", at=(50, 50)), m.atom("C", at=(100, 60)))
        if preview:
            c.layout()
        m.scale(2)
        return c.to_document().get(c.object_id(edge)).line_width

    assert run(True) == run(False)


@pytest.mark.parametrize("outer", ["solid", "bold"])
def test_authored_molecule_remains_a_molecule_when_reopened(outer):
    c = Canvas(unit="pt")
    m = c.add_page(width=175, height=70).molecule(at=(10, 10))
    atoms = [m.atom("C", at=(20 * i, 0)) for i in range(6)]
    for i in range(5):
        m.bond(atoms[i], atoms[i + 1], style="solid" if i == 2 else outer)
    saved = Canvas.from_string(c.to_cdxml(), unit="pt")
    assert c.to_svg() == saved.to_svg()
    assert isinstance(saved.get(c.object_id(m)), Molecule)


@pytest.mark.parametrize("rename", ["none", "change", "reuse"])
def test_renaming_a_level_keeps_its_caption(rename):
    c = Canvas(unit="pt")
    profile = c.add_page(width=200, height=150).energy_profile(width=18)
    one, two = profile.level(at=(30, 35)), profile.level(at=(145, 80))
    profile.path(one, two)
    t = one.text("TS", at=(0, -14))
    d = c.to_document()
    a, b, label = map(c.object_id, (one, two, t))
    if rename != "none":
        d.rename_id(d.get(a), 800)
    if rename == "reuse":
        d = CDXMLDocument.from_string(d.to_string())
        d.rename_id(d.get(b), a)
    assert not d.validate().errors
    saved = Canvas.from_document(d, unit="pt")
    assert saved.get(label).parent is saved.get(a if rename == "none" else 800)


@pytest.mark.parametrize(("name", "key"), [("FigS27", 49621), ("FigS31", 61849)])
@pytest.mark.parametrize("turn", [True, False])
def test_next_local_level_uses_the_saved_parent_axes(name, key, turn):
    c = Canvas.from_file(PUBLIC / f"{name}.cdxml", unit="pt")
    profile = c.get(key)
    assert isinstance(profile, EnergyProfile)
    if turn:
        profile.rotate(31, origin=(0, 0))
    profile.translate(12, 7)
    saved = Canvas.from_string(c.to_cdxml(), unit="pt")
    assert c.to_svg() == saved.to_svg()

    def add(board):
        level = board.get(key).level(at=(40, 60))
        doc = board.to_document()
        assert not doc.validate().errors
        return astuple(doc.get(board.object_id(level)).position)

    assert add(saved) == pytest.approx(add(c), abs=1e-6)
