"""Limits on deriving text from edited atoms, including atomic rollback."""

from __future__ import annotations

import pytest
from lxml import etree
from tests.unit.layout.faults import observe_placements

from cdxml_om import CDXMLDocument, MutationError, Node, ObjectRegistry, Point2D, Text
from cdxml_om.geometry import ComponentCoordinate, Role
from cdxml_om.layout import on_field
from cdxml_om.svg import render_page

SOURCE = (
    '<CDXML BoundingBox="-3.89 -4.62 20 4"><page>'
    '<fragment id="1" BoundingBox="-3.89 -4.62 20 4">'
    '<n id="2" p="0 0" NeedsClean="yes" Element="8" NumHydrogens="1">'
    '<t id="3" p="-3.89 3.90" BoundingBox="-3.89 -4.62 11.11 4" LabelJustification="Left">'
    '<s face="96" size="10" vendor="keep">OH</s></t></n>'
    '<n id="4" p="20 0"/><b id="5" B="2" E="4"/>'
    "</fragment></page></CDXML>"
)


@pytest.mark.parametrize(
    "needle,replacement",
    [
        ('NeedsClean="yes"', 'NeedsClean="no"'),
        (">OH<", ">PEG<"),
        (">OH<", ">O<"),
        (">OH<", '>O</s><s face="96">H<'),
        (">OH<", ">OH<!-- custom --><"),
        ('face="96"', 'face="0"'),
        ("<t id=", '<t Visible="no" id='),
        ("<t id=", '<t RotationAngle="32768" id='),
        ('<n id="2"', '<n id="2" GenericNickname="MyAlias"'),
        ('<n id="2"', '<n id="2" Isotope="18"'),
        ('<n id="2"', '<n id="2" NodeType="Nickname"'),
    ],
)
def test_preserve_unrecognized_or_deliberate_text(needle, replacement):
    doc = CDXMLDocument.from_string(SOURCE.replace(needle, replacement))
    atom = doc.get(Node, 2)
    before = doc.to_string()
    atom.element = 7
    assert doc.to_string() == before.replace('Element="8"', 'Element="7"')


def test_manual_label_keeps_all_placements_and_mismatches_are_not_overwritten():
    doc = CDXMLDocument.from_string(SOURCE)
    before = doc.to_string()
    node = doc.get(Node, 2)
    doc.auto_layout = False
    node.element = 7
    assert doc.to_string() == before.replace('Element="8"', 'Element="7"')
    doc.auto_layout = True
    node.num_hydrogens = 2
    assert node.texts[0].plain_text == "OH"


def test_layout_only_proposes_coordinates_for_text_already_changed_by_the_editor():
    doc = CDXMLDocument.from_string(SOURCE)
    doc.auto_layout = False
    atom = doc.get(Node, 2)
    text = atom.texts[0]
    solve = on_field(atom, Node.element.property_id, changing_label=text)
    atom.element = 7
    before = doc.to_string()
    assert not list(solve())
    assert text.plain_text == "OH" and doc.to_string() == before
    text.runs[0].content = "NH"
    changed = doc.to_string()
    proposals = solve()
    assert doc.to_string() == changed
    assert all(isinstance(c, ComponentCoordinate) for c in proposals)
    assert {c.role for c in proposals} == {Role.BASELINE, Role.BOUNDS}
    assert proposals.coords.anchor(text) == Point2D(-3.61, 3.9)
    assert text.position == Point2D(-3.89, 3.9)


def test_clean_single_run_follows_validated_values_and_preserves_its_style():
    doc = CDXMLDocument.from_string(SOURCE)
    atom = doc.get(Node, 2)
    text = atom.texts[0]
    run = text.runs[0]
    atom.element = 7
    assert text.position == Point2D(-3.61, 3.9)
    atom.num_hydrogens = 3
    atom.charge = 1
    assert text.plain_text == "NH3+" and text.runs[0] is run
    assert run.face == 96 and run.size == 10 and run.raw_attributes["vendor"] == "keep"
    assert doc.root.bounding_box == atom.parent.bounding_box
    assert doc.root.bounding_box.bottom >= text.bounding_box.bottom > 5
    atom.charge = None
    atom.num_hydrogens = None
    assert run.content == "N"
    atom.element = None
    assert atom.element == 6 and run.content == "C"
    run.content = "custom"
    atom.element = 8
    assert text.plain_text == "custom"


def test_derived_label_and_its_placements_share_the_primary_transaction(monkeypatch):
    doc = CDXMLDocument.from_string(SOURCE)
    atom = doc.get(Node, 2)
    before = doc.to_string()
    text = atom.texts[0]
    run = text.runs[0]
    observed = []

    def fail_late(owner, property_id):
        if property_id == Text.bounding_box.property_id and owner is doc.root:
            observed.append((atom.element, run.content, text.position))
            raise RuntimeError("late failure")

    with monkeypatch.context() as m:
        observe_placements(m, fail_late)
        with pytest.raises(MutationError):
            atom.element = 7
    assert observed == [(7, "NH", Point2D(-3.61, 3.9))]
    assert doc.to_string() == before
    assert doc.get(Node, 2) is atom and atom.texts[0].runs[0] is run
    atom.element = 7
    assert run.content == "NH"


def test_update_atom_commits_the_pair_and_measures_once(monkeypatch):
    doc = CDXMLDocument.from_string(SOURCE)
    atom = doc.get(Node, 2)
    update = ObjectRegistry.update_property
    observations = []

    def observe(self, element, property_id):
        update(self, element, property_id)
        if property_id in (Node.element.property_id, Node.num_hydrogens.property_id):
            observations.append((atom.element, atom.num_hydrogens))

    monkeypatch.setattr(ObjectRegistry, "update_property", observe)
    doc.update_atom(atom, element=7, num_hydrogens=2)
    assert observations == [(7, 2), (7, 2)]
    assert atom.texts[0].plain_text == "NH2"
    assert atom.texts[0].bounding_box.bottom == 6.15
    assert doc.root.bounding_box == atom.parent.bounding_box
    restored = CDXMLDocument.from_string(doc.to_string())
    assert restored.to_svg(strict=True) == doc.to_svg(strict=True)
    doc.update_atom(atom, element=7, num_hydrogens=None)
    assert atom.num_hydrogens is None and atom.texts[0].plain_text == "N"


@pytest.mark.parametrize(
    "element,count", [(0, 1), (119, 0), (7, -1), (7, True), (True, 0), (7, 1.5)]
)
def test_invalid_atom_pair_is_rejected_before_any_write(element, count):
    doc = CDXMLDocument.from_string(SOURCE)
    before = doc.to_string()
    with pytest.raises(MutationError):
        doc.update_atom(doc.get(Node, 2), element=element, num_hydrogens=count)
    assert doc.to_string() == before


def test_update_atom_rejects_a_foreign_or_detached_target():
    first = CDXMLDocument.from_string(SOURCE)
    other = CDXMLDocument.from_string(SOURCE)
    atom = other.get(Node, 2)
    with pytest.raises(MutationError, match="different document"):
        first.update_atom(atom, element=7, num_hydrogens=2)
    other.delete(atom.parent)
    with pytest.raises(MutationError, match="detached"):
        other.update_atom(atom, element=7, num_hydrogens=2)


@pytest.mark.parametrize("label", ["R", "OH<!--keep-->", "O</s><s>H"])
def test_atomic_edit_reports_ambiguous_text_without_overwriting_it(label):
    doc = CDXMLDocument.from_string(SOURCE.replace(">OH<", f">{label}<"))
    atom = doc.get(Node, 2)
    before = doc.to_string()
    with pytest.raises(MutationError, match="label"):
        doc.update_atom(atom, element=7, num_hydrogens=2)
    assert doc.to_string() == before
    doc.auto_layout = False
    doc.update_atom(atom, element=7, num_hydrogens=2)
    assert doc.to_string() == before.replace('Element="8"', 'Element="7"').replace(
        'NumHydrogens="1"', 'NumHydrogens="2"'
    )


def test_update_atom_rolls_back_both_fields_if_placement_fails(monkeypatch):
    doc = CDXMLDocument.from_string(SOURCE)
    atom = doc.get(Node, 2)
    before = doc.to_string()
    observed = []

    def fail(owner, property_id):
        if owner is doc.root:
            observed.append((atom.element, atom.num_hydrogens, atom.texts[0].plain_text))
            raise RuntimeError

    observe_placements(monkeypatch, fail)
    with pytest.raises(MutationError, match="rolled back"):
        doc.update_atom(atom, element=7, num_hydrogens=2)
    assert observed == [(7, 2, "NH2")]
    assert doc.to_string() == before


def test_explicit_false_overrides_label_defaults_in_both_exports():
    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="0 0 40 20" ShowTerminalCarbonLabels="yes" '
        'ShowNonTerminalCarbonLabels="yes" HideImplicitHydrogens="yes">'
        '<page><fragment BoundingBox="0 0 40 20">'
        '<n id="1" p="1 10"/><n id="2" p="18 10"/>'
        '<n id="3" p="40 10" Element="8" NumHydrogens="1"/>'
        '<b id="4" B="1" E="2"/><b id="5" B="2" E="3"/>'
        "</fragment></page></CDXML>"
    )

    def labels():
        return "".join(etree.fromstring(doc.to_svg(strict=True).encode()).itertext())

    assert labels() == "CCO"
    doc.get(Node, 1).show_terminal_carbon_labels = False
    doc.get(Node, 2).show_non_terminal_carbon_labels = False
    doc.get(Node, 3).hide_implicit_hydrogens = False
    assert labels() == "OH"
    ink = render_page(doc.pages[0], frame="content", padding=0, strict=True).bounds
    assert doc.root.bounding_box.right == pytest.approx(ink.right, abs=0.0051)
    assert doc.root.bounding_box.right > 50
    assert CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True) == doc.to_svg(strict=True)


@pytest.mark.parametrize("where,expected", [("same", "OH"), ("hidden", "OH+"), ("other", "OH+")])
def test_only_a_visible_charge_symbol_on_the_same_sheet_supplies_the_charge(where, expected):
    mark = (
        '<graphic GraphicType="Symbol" SymbolType="RadicalCation" BoundingBox="1 4 6 4">'
        '<represent attribute="Charge" object="2"/></graphic>'
    )
    if where == "hidden":
        mark = mark.replace("<graphic ", '<graphic Visible="no" ')
    if where == "other":
        mark = "</page><page>" + mark
    doc = CDXMLDocument.from_string(SOURCE.replace("</page>", mark + "</page>"))
    atom = doc.get(Node, 2)
    atom.charge = 1
    assert atom.texts[0].plain_text == expected
    svg = render_page(doc.pages[0], strict=True).svg
    assert "".join(etree.fromstring(svg.encode()).itertext()) == expected
