"""Component identity, frames and scale across native projection boundaries."""

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import CDXMLDocument, MutationError
from cdxml_om.canvas import Canvas


def substitution(symbol="Ph", link="atom_map"):
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=220, height=150)
    reagent = page.molecule()
    atom = reagent.atom(symbol, at=(30, 50))
    reagent.bond(atom, reagent.atom("C", at=(90, 50)))
    product = page.molecule().atom("C", at=(180, 50))
    doc = canvas.to_document()
    node = doc.get(canvas.object_id(atom))
    target = node.fragments[0].nodes[1]
    outside = doc.get(canvas.object_id(product))
    if link == "atom_map":
        pointer = (
            doc.pages[0]
            .reaction_schemes.create()
            .reaction_steps.create(
                reactants=(node.parent,),
                products=(outside.parent,),
                reaction_step_atom_map=(target, outside),
            )
        )
    elif link == "superseded_by" or link == "label":
        if link == "label":
            target = node.texts[0]
        pointer = doc.pages[0].texts.create(position=(30, 100), superseded_by=target)
        pointer.runs.create(content="retained")
    elif link == "none":
        pointer = None
    else:
        raise ValueError(link)
    assert doc.validate().is_valid
    return doc, node, target, pointer


def nested_groups(angle=0, scale=1):
    canvas = Canvas(unit="pt")
    outer = canvas.add_page(width=500, height=400).group(at=(120, 35))
    outer.rotate(angle)
    outer.scale(scale)
    inner = outer.group(at=(33, 20))
    label = inner.text("before", at=(14, 33))
    doc = canvas.to_document()
    return doc, *(canvas.object_id(item) for item in (outer, inner, label))


@pytest.mark.parametrize("link", ["none", "label", "atom_map", "superseded_by"])
def test_substitution_never_commits_a_missing_target(link):
    doc, atom, _, _ = substitution("Ph", link)
    before = doc.to_string()
    board = Canvas.from_document(doc, unit="pt")
    previous = board.layout()
    logical = board.get(atom.id)
    logical.symbol = "N"
    try:
        saved = board.to_cdxml()
    except MutationError:
        # An atomic refusal is a legitimate outcome for a protected target.
        assert link != "none"
        logical.symbol = "Ph"
        assert board.to_cdxml() == before
    else:
        after = CDXMLDocument.from_string(saved)
        assert not after.validate().errors
        assert after.get(atom.id).element == 7
    assert doc.to_string() == previous.to_cdxml() == before


@pytest.mark.parametrize("action", ["keep", "ungroup"])
def test_ungroup_does_not_change_the_surviving_outer_axes(action):
    doc, outer, inner, _ = nested_groups()
    if action == "ungroup":
        doc.ungroup(doc.get(inner))
    q = Canvas.from_document(doc, unit="pt")
    probe = q.get(outer).text("next", at=(10, 15))
    result = q.to_document()
    point = result.get(q.object_id(probe)).position
    assert not result.validate().errors
    assert (point.x, point.y) == pytest.approx((130, 50), abs=1e-7)


@pytest.mark.parametrize(("symbol", "connected"), [("C", False), ("O", False), ("C", True)])
def test_scale_is_independent_of_preview(symbol, connected):
    def result(preview):
        board = Canvas(unit="pt")
        group = board.add_page(width=150, height=110).group(at=(65, 52))
        mol = group.molecule()
        atom = mol.atom(symbol, at=(0, 0))
        if connected:
            mol.bond(atom, mol.atom("C", at=(32, 0)))
        if preview:
            board.to_svg()
        group.scale(2)
        svg = board.to_svg()
        assert atom.page_position == pytest.approx((65, 52))
        assert not board.to_document().validate().errors
        return svg_without_cdxml_ids(svg)

    assert result(False) == result(True)
