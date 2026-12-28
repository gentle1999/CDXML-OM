"""Production callbacks only. Hooks observe reads and return the unmodified native value.

Acceptance condition is stronger than a literal test of a few named getters. A field
behind a helper or a typed member must occur in the read contract (or an applicable
declared coarse relation). This does not assume a user-visible stale value.
"""

from __future__ import annotations

import sys
from dataclasses import replace

import pytest

from cdxml_om import Bond, CDXMLRoot, Fragment, Node
from cdxml_om.canvas import Atom, Canvas, EnergyProfile, Molecule, Text
from cdxml_om.canvas.adapters import runs, text
from cdxml_om.canvas.adapters.dependencies import Relation
from cdxml_om.canvas.adapters.graph.abbreviations import matches_definition
from cdxml_om.canvas.adapters.graph.atoms import AtomTarget
from cdxml_om.canvas.adapters.graph.specifications import read_bond, scalable_carbon
from cdxml_om.canvas.adapters.graph.values import pen_values
from cdxml_om.canvas.adapters.program import Update
from cdxml_om.canvas.adapters.protocol import definitions
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.operations.controls.molecules import carbon_labels_enabled


def rule_for(kind, name):
    (rule,) = (r for r in definitions[kind].update.rules if r.handler.__name__ == name)
    return rule


def watch(monkeypatch, rule, owner, via, *, collections=False):
    """Observe the named import helper or a selected rule using that helper."""
    result = set()
    name = "__cdxml_read_collection__" if collections else "__cdxml_read_field__"
    original = getattr(CDXMLElement, name)

    def observe(self, descriptor):
        if isinstance(self, owner):
            frame = sys._getframe(1)
            found = False
            while frame:
                if frame.f_code is via.__code__:
                    if rule is None:
                        result.add(descriptor.property_id)
                        break
                    found = True
                # The selected rule may execute during collection or after a
                # group of native controls has been projected. Inspect the
                # innermost evaluator that owns it, including deferred actions.
                if isinstance(frame.f_locals.get("self"), Update) and "rule" in frame.f_locals:
                    if found and frame.f_locals["rule"] is rule:
                        result.add(
                            descriptor.object_type if collections else descriptor.property_id
                        )
                    break
                frame = frame.f_back
        return original(self, descriptor)

    monkeypatch.setattr(CDXMLElement, name, observe)
    return result


@pytest.mark.parametrize(
    "kind,name", [(Molecule, "update_molecule"), (EnergyProfile, "update_profile")]
)
def test_real_scaled_edge_reads_root_pen(monkeypatch, kind, name):
    rule = rule_for(kind, name)
    seen = watch(monkeypatch, rule, CDXMLRoot, pen_values)
    samples = []
    for width in (0.6, 2.25):
        board = Canvas.from_string(
            f'<CDXML LineWidth="{width}"><page id="1" BoundingBox="0 0 350 240"/></CDXML>',
            unit="pt",
        )
        page = board.pages[0]
        if kind is Molecule:
            graph = page.molecule()
            a, b = graph.atom("C", at=(35, 55)), graph.atom("C", at=(90, 35))
            connect = graph.bond
        else:
            graph = page.energy_profile(width=20)
            a, b = graph.level(at=(35, 55)), graph.level(at=(90, 35))
            connect = graph.path
        graph.scale(2, origin=(0, 0))
        board.layout()
        connect(a, b)
        doc = board.to_document()
        assert not doc.validate().errors
        samples.append(tuple(doc.find(Bond))[-1].line_width)
    assert samples == [1.2, 4.5]
    assert CDXMLRoot.line_width.property_id in seen
    reads = rule.dependencies.reads
    assert seen <= reads.fields or Relation.PEN in reads.relations, (name, seen - reads.fields)


@pytest.mark.parametrize(
    "native,via,expect",
    [
        (Node, AtomTarget.revise, {Fragment.__spec_id__}),
        (Fragment, matches_definition, {Node.__spec_id__, Bond.__spec_id__}),
    ],
)
def test_real_substitution_inspects_owned_abbreviation(monkeypatch, native, via, expect):
    board = Canvas(unit="pt")
    molecule = board.add_page(width=250, height=185).molecule()
    atom = molecule.atom("Ph", at=(65, 65))
    board.layout()
    rule = rule_for(Atom, "update_atom")
    seen = watch(monkeypatch, rule, native, via, collections=True)
    atom.symbol = "N"
    doc = board.to_document()
    assert not doc.validate().errors
    assert not doc.get(board.object_id(atom)).fragments
    assert expect <= seen
    reads = rule.dependencies.reads
    assert expect <= reads.members or Relation.MEMBERS in reads.relations, (
        expect - reads.members,
        reads.relations,
    )


@pytest.mark.parametrize("probe", ["visibility", "carbon_flags"])
def test_real_substitution_uses_visibility_and_carbon_flags(monkeypatch, probe):
    rule = rule_for(Atom, "update_atom")
    if probe == "visibility":
        seen = watch(monkeypatch, None, Bond, read_bond)
        during_edit = watch(monkeypatch, rule, Bond, scalable_carbon)
        required = {Bond.visible.property_id, Bond.superseded_by.property_id}
    else:
        seen = watch(monkeypatch, rule, CDXMLRoot, carbon_labels_enabled)
        required = {
            CDXMLRoot.show_terminal_carbon_labels.property_id,
            CDXMLRoot.show_non_terminal_carbon_labels.property_id,
        }
    samples = []
    for enabled, visible in (("yes", True), ("no", True), ("no", False)):
        board = Canvas.from_string(
            f'<CDXML ShowTerminalCarbonLabels="{enabled}"><page id="1" BoundingBox="0 0 350 240"/>'
            "</CDXML>",
            unit="pt",
        )
        molecule = board.pages[0].molecule()
        atom = molecule.atom("O", at=(35, 55))
        edge = molecule.bond(atom, molecule.atom("C", at=(85, 55)))
        doc = board.to_document()
        key = board.object_id(atom)
        doc.get(board.object_id(edge)).visible = visible
        board = Canvas.from_document(doc, unit="pt")
        board.get(key).molecule.scale(2)
        board.layout()
        board.get(key).symbol = "C"
        doc = board.to_document()
        assert not doc.validate().errors
        samples.append(doc.get(key).label_size)
    assert samples == [20.0, None, 20.0]
    assert required <= seen
    if probe == "visibility":
        assert required.isdisjoint(during_edit)
        assert required.isdisjoint(rule.dependencies.reads.fields)
    else:
        assert required <= rule.dependencies.reads.fields, required - rule.dependencies.reads.fields


@pytest.mark.parametrize(
    "name,via,field",
    [
        ("apply", text.sizes, CDXMLRoot.caption_size),
        ("update_lettering", runs._write, CDXMLRoot.caption_face),
    ],
)
def test_positive_inherited_caption_read_was_observed(monkeypatch, name, via, field):
    board = Canvas.from_string(
        '<CDXML CaptionSize="13" CaptionFace="1"><page id="1" BoundingBox="0 0 250 185">'
        '<t id="2" p="35 70"><s>Hi</s></t></page></CDXML>',
        unit="pt",
    )
    rule = rule_for(Text, name)
    seen = watch(monkeypatch, rule, CDXMLRoot, via)
    item = board.get(2)
    item.lettering = replace(item.lettering, bold=False)
    item.size = 17
    assert not board.to_document().validate().errors
    assert field.property_id in seen
    assert seen <= rule.dependencies.reads.fields
