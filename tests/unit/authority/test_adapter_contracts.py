"""Independent desired-behavior tests. Run with pytest -p no:cacheprovider from the repo."""

from __future__ import annotations

from dataclasses import replace

import pytest
from tests.paths import FIXTURES
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Atom, Canvas, Stroke

CROSS = """<CDXML><page id="1" BoundingBox="0 0 200 150">
  <group id="2">
    <group id="3"><fragment id="4">
      <n id="5" p="60 50" Element="17" NumHydrogens="0">
        <t id="6" p="56.38916015625 53.9" Justification="Left"
           LabelJustification="Left" LabelAlignment="Left"
           BoundingBox="56.38916015625 45.38 65.83251953125 54">
          <s face="96" size="10">Cl</s>
        </t>
      </n>
    </fragment></group>
    <fragment id="7"><n id="8" p="60 90"/></fragment>
    <b id="9" B="5" E="8"/>
  </group>
</page></CDXML>"""

MIXED = """<CDXML><page id="1" BoundingBox="0 0 200 160">
    <t id="2" p="15 20"><s face="1" size="12">A</s><s face="0" size="12">B</s></t>
</page></CDXML>"""


def _move(target, delta):
    page = Canvas.from_string(CROSS, unit="pt")
    assert not page.to_document().validate().errors
    edge = page.get(9)
    assert edge.start is page.get(5) and edge.end is page.get(8)
    page.get(target).translate(*delta)
    return page


def _reference():
    page = _move(5, (-40, 20))
    assert page.to_document().get(9).begin_attach == 1
    return page


@pytest.mark.parametrize("target", [5, 4, 3], ids=["atom", "fragment", "subgroup"])
def test_cross_fragment_bond_follows_equivalent_displacement(target):
    expected = _reference()
    page = _move(target, (-40, 20))
    doc = page.to_document()
    assert not doc.validate().errors
    edge = doc.get(9)
    assert (edge.begin.position.x, edge.begin.position.y) == pytest.approx((20, 70))
    assert (edge.end.position.x, edge.end.position.y) == pytest.approx((60, 90))
    assert page.to_svg() == expected.to_svg()
    assert edge.begin_attach == 1


@pytest.mark.parametrize("target", [5, 4, 3], ids=["atom", "fragment", "subgroup"])
def test_cross_fragment_bond_rejects_coincidence_before_commit(target):
    page = _move(target, (0, 40))
    with pytest.raises(ValueError, match="coincident"):
        page.to_cdxml()


def _change(start, end, options, preview):
    page = Canvas(unit="pt")
    mol = page.add_page(width=200, height=130).molecule()
    atom = mol.atom(start, at=(20, 40), **options)
    mol.bond(atom, mol.atom("C", at=(60, 40)))
    if preview:
        page.to_svg()
    atom.symbol = end
    result = page.to_document()
    assert not result.validate().errors
    assert page.to_svg() == Canvas.from_string(result.to_string(), unit="pt").to_svg()
    return page, atom


@pytest.mark.parametrize(
    ("start", "end", "options"),
    [
        ("N", "Ph", {}),
        ("N", "Cl", {"label_size": 15}),
        ("N", "Ph", {"label_size": 15}),
        ("tBu", "C", {"label_offset": (7, 9)}),
        ("Cl", "iPr", {"label_size": 15, "label_offset": (7, 9)}),
    ],
)
def test_label_created_by_the_canvas_keeps_the_same_symbol_edits_after_preview(start, end, options):
    expected, _ = _change(start, end, options, False)
    actual, atom = _change(start, end, options, True)
    assert atom.symbol == end
    assert svg_without_cdxml_ids(actual.to_svg()) == svg_without_cdxml_ids(expected.to_svg())


@pytest.mark.parametrize(("start", "end"), [("N", "Cl"), ("N", "tBu"), ("iPr", "C")])
def test_local_label_sizes_describe_the_current_symbol_after_direct_edit(start, end):
    page, atom = _change(start, end, {"label_size": 15}, False)
    reopened = Canvas.from_string(page.to_cdxml(), unit="pt")
    recovered = reopened.get(page.object_id(atom))
    assert isinstance(recovered, Atom)
    assert recovered.label_sizes == pytest.approx(atom.label_sizes)


@pytest.mark.parametrize("history", ["preview", "reopen", "branch"])
def test_mixed_bold_control_is_independent_of_observation(history):
    def change(mode):
        c = Canvas.from_string(MIXED, unit="pt")
        assert not c.to_document().validate().errors
        t = c.get(2)
        t.lettering = replace(t.lettering, bold=True)
        if mode == "preview":
            c.to_svg()
        elif mode == "branch":
            c = Canvas.from_document(c.to_document(), unit="pt")
        elif mode == "reopen":
            c = Canvas.from_string(c.to_cdxml(), unit="pt")
        t = c.get(2)
        t.lettering = replace(t.lettering, bold=False)
        assert not c.to_document().validate().errors
        return c.to_svg()

    # Do not prescribe the policy for mixed runs. Reading alone cannot choose that policy.
    assert change(history) == change("unseen")


@pytest.mark.parametrize(
    ("sample", "target"),
    [
        ("01/saved/F13", 5),
        ("02/probes/saved/F13", 5),
        ("03/controls/saved/R00", 9),
        ("03/controls/saved/R01", 9),
    ],
)
def test_a_straight_arrow_can_be_bent_and_straightened_across_save(sample, target):
    source = FIXTURES / "chemdraw" / "experiments" / (sample + ".cdxml")
    canvas = Canvas.from_file(source, unit="pt")
    assert not canvas.to_document().validate().errors
    original = canvas.to_svg()
    stroke = canvas.get(target)
    assert isinstance(stroke, Stroke)
    assert not stroke.sweep
    stroke.sweep = 80
    assert not canvas.to_document().validate().errors
    midpoint = canvas.to_svg()
    assert midpoint != original
    reopened = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    assert reopened.to_svg() == midpoint
    stroke.sweep = 0
    assert canvas.to_svg() == original
    reopened.get(target).sweep = 0
    assert reopened.to_svg() == original


def _crossing_source(separate):
    start, link, back = (
        ("20 70", ' CrossingBonds="14"', ' CrossingBonds="9"') if separate else ("60 50", "", "")
    )
    return f"""<CDXML><page id="1" BoundingBox="0 0 200 150"><group id="2">
        <group id="3"><fragment id="4"><n id="5" p="{start}"/></fragment></group>
        <fragment id="7"><n id="8" p="60 90"/></fragment>
        <b id="9" B="5" E="8" Z="3"{link}/>
        <fragment id="10"><n id="11" p="40 70"/></fragment>
        <fragment id="12"><n id="13" p="40 90"/></fragment>
        <b id="14" B="11" E="13" Z="4"{back}/>
    </group></page></CDXML>"""


def _crossing_result(target, separate):
    """One rigid displacement applied at three different levels of the same tree."""
    c = Canvas.from_string(_crossing_source(separate), unit="pt")

    def links(doc):
        return tuple(tuple(ref.id for ref in doc.get(k).crossing_bonds) for k in (9, 14))

    before = c.to_document()
    assert not before.validate().errors
    assert links(before) == (((14,), (9,)) if separate else ((), ()))
    assert c.get(9).start is c.get(5) and c.get(9).end is c.get(8)
    assert c.get(14).start is c.get(11) and c.get(14).end is c.get(13)
    c.get(target).translate(*((40, -20) if separate else (-40, 20)))
    after = c.to_document()
    assert not after.validate().errors
    fixed = {8: (60, 90), 11: (40, 70), 13: (40, 90)}
    for key, expected in {5: (60, 50) if separate else (20, 70), **fixed}.items():
        assert c.get(key).page_position == pytest.approx(expected)
        node = after.get(key)
        assert (node.position.x, node.position.y) == pytest.approx(expected)
    return links(after), svg_without_cdxml_ids(c.to_svg())


@pytest.mark.parametrize("target", [4, 3], ids=["fragment", "subgroup"])
def test_form_crossing_updates_both_links_and_draws_the_same_gap(target):
    # The oblique bond and the vertical one now intersect at (40, 80).
    expected_links, expected_svg = _crossing_result(5, separate=False)
    assert expected_links == ((14,), (9,))
    assert _crossing_result(target, separate=False) == (expected_links, expected_svg)


@pytest.mark.parametrize("target", [4, 3], ids=["fragment", "subgroup"])
def test_separate_crossing_clears_both_links_even_when_the_svg_looks_correct(target):
    # Two vertical lines at x=60 and x=40 cannot intersect.
    assert _crossing_result(5, separate=True)[0] == ((), ())
    assert _crossing_result(target, separate=True)[0] == ((), ())
