"""One editable reaction group, including the retained native scheme on reload."""

from __future__ import annotations

import pytest
from tests.exports import marked_cdxml
from tests.paths import FIXTURES
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Arrow, CDXMLDocument, GraphicType, ReactionStep
from cdxml_om import Group as NativeGroup
from cdxml_om.canvas import BondStyle, Canvas, Group
from cdxml_om.canvas.importers import Depiction, DepictionAtom, DepictionBond, ReactionDepiction


def _reaction(parent, *, mapped=True, multi=True):
    """A drawing with reversed, sparse map numbers needs no external chemistry package."""

    def participant(order):
        atoms = tuple(
            DepictionAtom("C", 6, 0, 0, 4 - order, 0, (i - 0.5, 0), number if mapped else 0)
            for i, number in enumerate((47, 8))
        )
        return Depiction(atoms, (DepictionBond(0, 1, order, BondStyle.SOLID),))

    ammonia = Depiction((DepictionAtom("N", 7, 0, 0, 3, 0, (0, 0)),), ())
    extra = (ammonia,) if multi else ()
    drawing = ReactionDepiction((participant(2), *extra), (participant(1), *extra), extra * 2)
    return Group.from_reaction(parent, drawing, (300, 100), 20)


def _draw(depth=0, **options):
    canvas = Canvas(unit="pt")
    target = canvas.add_page(width=800, height=600)
    for _ in range(depth):
        target = target.group(at=(30, 15))
    return canvas, _reaction(target, **options)


def _check(canvas, count=1):
    """Follow identity and role edges across the public API, independent of assigned IDs."""
    doc = canvas.layout().to_document()
    assert doc.validate().is_valid
    assert len(doc.reaction_schemes) == len(doc.find(ReactionStep)) == count
    assert sum(len(page.reactions) for page in canvas.pages) == count
    for scheme in doc.reaction_schemes:
        group = canvas.get(scheme.parent.id)
        reaction = group.reaction
        assert reaction.group is group
        (step,) = scheme.reaction_steps
        for side, participants in (
            (step.reactants, reaction.reactants),
            (step.products, reaction.products),
            (step.reaction_step_objects_below_arrow, reaction.agents),
        ):
            assert tuple(canvas.get(ref.id) for ref in side) == tuple(
                m.parent for m in participants
            )
            for ref, molecule in zip(side, participants, strict=True):
                assert isinstance(ref, NativeGroup) and ref.parent is scheme.parent
                assert molecule.parent.parent is group
                assert canvas.get(ref.fragments[0].id) is molecule
        assert tuple(canvas.get(ref.id) for ref in step.arrows) == (reaction.arrow,)
        assert tuple(canvas.get(ref.id) for ref in step.reaction_step_plusses) == reaction.pluses
        assert tuple(canvas.get(ref.id) for ref in step.reaction_step_atom_map) == tuple(
            atom for pair in reaction.atom_map for atom in pair
        )
    return doc


def _check_rebuild(canvas, count=1):
    fresh = canvas.rebuild()
    assert svg_without_cdxml_ids(canvas.to_svg()) == svg_without_cdxml_ids(fresh.to_svg())
    return _check(Canvas.from_string(fresh.to_cdxml(), unit="pt"), count)


@pytest.mark.parametrize("reopen", [False, True])
def test_clean_up_reaction_keeps_participant_edits_and_can_wrap_and_unwrap(reopen):
    board, reaction = _draw(1)
    if reopen:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        (reaction,) = board.pages[0].reactions
    participants = (*reaction.reactants, *reaction.products, *reaction.agents)
    reaction.products[0].atoms[0].translate(-3, 4)
    reaction.reactants[0].parent.translate(45, 17)
    reaction.arrow.move_to((40, 30))
    reaction.arrow.end = (65, 55)
    reaction.pluses[-1].translate(17, -21)
    initial = board.to_cdxml()
    internal = [a.position for m in participants for a in m.atoms]
    references = [board.object_id(x) for x in (*participants, *reaction.pluses, reaction.arrow)]
    with board.transaction() as tx:
        board.clean_up_reaction(reaction, max_width=135)
        assert reaction.arrow.end[1] == pytest.approx(reaction.arrow.position[1])
        assert reaction.products[-1].parent.position[1] > reaction.reactants[0].parent.position[1]
        assert reaction.agents[-1].parent.position[1] > reaction.arrow.position[1]
        narrow = tx.flush().to_cdxml()
        assert narrow != initial
        tx.rollback()
    assert board.to_cdxml() == initial
    board.clean_up_reaction(reaction, max_width=135)
    assert board.to_cdxml() == narrow
    board.clean_up_reaction(reaction, max_width=700)
    assert reaction.arrow.position[1] == pytest.approx(0)
    assert all(m.parent.position[0] < reaction.arrow.position[0] for m in reaction.reactants)
    assert all(m.parent.position[0] > reaction.arrow.end[0] for m in reaction.products)
    assert [a.position for m in participants for a in m.atoms] == internal
    assert references == [
        board.object_id(x) for x in (*participants, *reaction.pluses, reaction.arrow)
    ]
    snapshot = board.to_cdxml()
    board.clean_up_reaction(reaction, max_width=700)
    assert board.to_cdxml() == snapshot
    _check(board)
    _check_rebuild(board)


@pytest.mark.parametrize("keep", [0, 1, 2])
def test_missing_separators_are_recovered_as_real_step_references(keep):
    board, _ = _draw(1)
    source = board.to_document()
    (step,) = source.find(ReactionStep)
    signs = step.reaction_step_plusses
    step.reaction_step_plusses = signs[:keep] or None
    for label in signs[keep:]:
        label.parent.texts.remove(label)
    raw = source.to_string()
    opened = Canvas.from_string(raw, unit="pt")
    (step,) = opened.pages[0].reactions
    existing = step.pluses
    assert len(existing) == keep and opened.to_cdxml() == raw
    with opened.transaction() as tx:
        opened.clean_up_reaction(step)
        assert len(step.pluses) == 2 and step.pluses[:keep] == existing
        tx.flush()
        _check(opened)
        tx.rollback()
    assert step.pluses == existing and opened.to_cdxml() == raw
    opened.clean_up_reaction(step)
    assert opened.pages[0].reactions == (step,)
    assert [p.value for p in step.pluses] == ["+", "+"]
    _check(opened)
    _check_rebuild(opened)
    current = opened.to_cdxml()
    again = Canvas.from_string(current, unit="pt")
    again.clean_up_reaction(again.pages[0].reactions[0])
    assert again.to_cdxml() == current


def test_condition_captions_stay_on_their_own_side_of_the_shaft():
    source = _draw(multi=False)[0].to_document()
    (step,) = source.find(ReactionStep)
    group = step.parent.parent
    label = group.texts.create(position=(270, 140))
    label.runs.create(content="above the arrow")
    step.reaction_step_objects_above_arrow = (label,)
    other = group.texts.create(position=(300, 35))
    other.runs.create(content="below")
    step.reaction_step_objects_below_arrow = (other,)
    board = Canvas.from_document(source, unit="pt")
    (r,) = board.pages[0].reactions
    assert r.agents == () and len(r.above) == len(r.below) == 1
    board.clean_up_reaction(r)
    assert r.above[0].position[1] < r.arrow.position[1] < r.below[0].position[1]
    assert r.arrow.end[0] - r.arrow.position[0] > 90
    rebuilt = Canvas.from_string(board.rebuild().to_cdxml(), unit="pt")
    (back,) = rebuilt.pages[0].reactions
    assert (back.above[0].value, back.below[0].value) == ("above the arrow", "below")


def test_a_curved_step_is_never_silently_straightened():
    board, r = _draw()
    r.arrow.sweep = 37
    snapshot = board.to_cdxml()
    with pytest.raises(ValueError, match="straight"):
        board.clean_up_reaction(r)
    assert snapshot == board.to_cdxml()


@pytest.mark.parametrize("depth", [0, 2])
@pytest.mark.parametrize("mapped", [False, True])
@pytest.mark.parametrize("multi", [False, True])
def test_new_and_reopened_group_have_exactly_one_ordinary_step(depth, mapped, multi):
    board, reaction = _draw(depth, mapped=mapped, multi=multi)
    assert board.pages[0].reactions == (reaction,)
    assert len(reaction.pluses) == (2 if multi else 0)
    assert len(reaction.agents) == (2 if multi else 0)
    assert len(reaction.atom_map) == (2 if mapped else 0)
    original = board.to_cdxml()
    opened = Canvas.from_string(original, unit="pt")
    assert opened.to_cdxml() == original
    for doc in (_check(board), _check(opened), _check_rebuild(board), _check_rebuild(opened)):
        (scheme,) = doc.reaction_schemes
        (step,) = scheme.reaction_steps
        assert step.arrows == tuple(doc.arrows)
        assert len(step.arrows) == 1 and not scheme.parent.graphics
        assert step.reaction_step_atom_map == step.reaction_step_atom_map_manual
        assert [n.atom_id for n in step.reaction_step_atom_map] == (
            [8, 8, 47, 47] if mapped else []
        )
        assert step.is_explicit(ReactionStep.reaction_step_atom_map) == mapped
        assert step.is_explicit(ReactionStep.reaction_step_plusses) == multi
        assert step.is_explicit(ReactionStep.reaction_step_objects_below_arrow) == multi


@pytest.mark.parametrize("reopen", [False, True])
def test_edits_append_and_savepoint_preserve_all_earlier_reaction_links(reopen):
    canvas, _ = _draw(1)
    if reopen:
        canvas = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    page = canvas.pages[0]
    (first,) = page.reactions
    before = canvas.layout()
    original = before.to_cdxml()
    with canvas.transaction():
        first.group.translate(20, 12)
        first.products[0].atoms[0].translate(2, -3)
        first.arrow.end = (38, 7)
        first.reactants[0].parent.text("A", at=(11, 24))
        with canvas.begin_nested() as savepoint:
            transient = _reaction(page.group(at=(0, 300)))
            assert page.reactions == (first, transient)
            draft = savepoint.flush()
            assert len(draft.to_document().reaction_schemes) == 2
            savepoint.rollback()
        assert page.reactions == (first,)
        _check(canvas)
        other = _reaction(page.group(at=(0, 160)), mapped=False)
    assert page.reactions == (first, other)
    assert before.to_cdxml() == original
    assert len(draft.to_document().reaction_schemes) == 2
    _check(canvas, 2)
    _check_rebuild(canvas, 2)
    opened = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    _check(opened, 2)
    _check_rebuild(opened, 2)


@pytest.mark.parametrize("include_modern", [False, True])
def test_recovered_legacy_arrow_alias_and_automatic_mapping_keep_the_original_links(include_modern):
    canvas, _ = _draw()
    source = canvas.layout().to_document()
    scheme = source.reaction_schemes[0]
    step = scheme.reaction_steps[0]
    (arrow,) = step.arrows
    assert isinstance(arrow, Arrow)
    head, tail = arrow.head_3d, arrow.tail_3d
    graphic = scheme.parent.graphics.create(
        graphic_type=GraphicType.LINE,
        bounding_box=(head.x, head.y, tail.x, tail.y),
        superseded_by=arrow,
    )
    step.arrows = (graphic, arrow) if include_modern else (graphic,)
    step.reaction_step_atom_map_auto = step.reaction_step_atom_map
    step.reaction_step_atom_map_manual = None
    caption = scheme.parent.texts.create(position=(320, 70))
    caption.runs.create(content="heat")
    step.reaction_step_objects_above_arrow = (caption,)
    xml = source.to_string()
    opened = Canvas.from_string(xml, unit="pt")
    assert opened.to_cdxml() == xml
    (reaction,) = opened.pages[0].reactions
    assert opened.get(graphic.id) is opened.get(arrow.id) is reaction.arrow
    reaction.arrow.end = (55, 10)
    for view in (opened.layout(), opened.rebuild()):
        doc = view.to_document()
        assert doc.validate().is_valid
        group = doc.reaction_schemes[0].parent
        (mark,) = group.graphics
        (shaft,) = group.arrows
        assert mark.superseded_by is shaft
        (restored,) = doc.find(ReactionStep)
        assert restored.arrows == ((mark, shaft) if include_modern else (mark,))
        assert restored.reaction_step_atom_map_auto == restored.reaction_step_atom_map
        assert not restored.reaction_step_atom_map_manual
        assert restored.reaction_step_objects_above_arrow[0].runs[0].content == "heat"
        again = Canvas.from_document(doc)
        (recovered,) = again.pages[0].reactions
        assert again.get(mark.id) is recovered.arrow
        assert len(recovered.atom_map) == 2


@pytest.mark.parametrize(
    "variant",
    [
        "second_scheme",
        "second_step",
        "repeated",
        "odd",
        "split_odd",
        "wrong_side",
        "wrong_type",
        "outside",
    ],
)
def test_ambiguous_metadata_stays_native_instead_of_guessing_logical_roles(variant):
    canvas, _ = _draw()
    source = canvas.layout().to_document()
    scheme = source.reaction_schemes[0]
    step = scheme.reaction_steps[0]
    if variant == "second_scheme":
        scheme.parent.reaction_schemes.create().reaction_steps.create()
    elif variant == "second_step":
        scheme.reaction_steps.create()
    elif variant == "repeated":
        step.reaction_step_atom_map = step.reaction_step_atom_map[:2] * 2
    elif variant == "odd":
        step.reaction_step_atom_map = step.reaction_step_atom_map[:3]
    elif variant == "split_odd":
        refs = step.reaction_step_atom_map
        step.reaction_step_atom_map = None
        step.reaction_step_atom_map_manual = refs[:1]
        step.reaction_step_atom_map_auto = refs[1:]
    elif variant == "wrong_side":
        step.reaction_step_atom_map = step.reaction_step_atom_map[::-1]
    elif variant == "wrong_type":
        step.reaction_step_atom_map = step.arrows * 2
    else:
        step.products = (source.pages[0].groups.create(),)
    xml = source.to_string()
    opened = Canvas.from_string(xml, unit="pt")
    assert opened.to_cdxml() == xml
    assert not opened.pages[0].reactions
    rebuilt = opened.rebuild().to_document()
    assert rebuilt.validate().is_valid
    assert len(rebuilt.reaction_schemes) == len(source.reaction_schemes)
    assert len(rebuilt.find(ReactionStep)) == len(source.find(ReactionStep))
    restored = rebuilt.find(ReactionStep)[0]
    assert len(restored.reaction_step_atom_map) == len(step.reaction_step_atom_map)
    assert not Canvas.from_document(rebuilt).pages[0].reactions


@pytest.mark.parametrize(
    "filename",
    ["reaction-atom-mapping", "reaction-multistep", "reaction-objects-above-below-arrow"],
)
def test_append_to_chemdraw_page_keeps_the_existing_unwrapped_scheme(filename):
    directory = FIXTURES / "chemdraw/automated/25.5.0.5789-windows-x64/reactions"
    source = CDXMLDocument.from_file(directory / f"{filename}.cdxml")
    board = Canvas.from_document(source, unit="pt")
    (page,) = board.pages
    retained = page.reactions
    if filename == "reaction-multistep":
        assert not retained
    else:
        (reaction,) = retained
        assert reaction.group is page
        assert len(reaction.reactants) == len(reaction.products) == 1
        assert len(reaction.atom_map) == (2 if filename == "reaction-atom-mapping" else 0)
        assert len(reaction.above) == len(reaction.below) == int(filename.endswith("arrow"))
    assert board.to_cdxml() == marked_cdxml(source)
    placement = _reaction(page.group(at=(0, 210)), multi=False)
    assert page.reactions == (*retained, placement)

    def roles(doc):
        (sheet,) = doc.pages
        (scheme,) = sheet.reaction_schemes
        rows = []
        fragments = tuple(sheet.fragments)
        for step in scheme.reaction_steps:
            (graphic,) = step.arrows
            assert graphic.superseded_by in sheet.arrows
            rows.append(
                (
                    tuple(fragments.index(member) for member in step.reactants),
                    tuple(fragments.index(member) for member in step.products),
                    tuple(node.atom_id for node in step.reaction_step_atom_map),
                    tuple(node.atom_id for node in step.reaction_step_atom_map_manual),
                    tuple(
                        tuple(run.content for run in label.runs)
                        for label in step.reaction_step_objects_above_arrow
                    ),
                    tuple(
                        tuple(run.content for run in label.runs)
                        for label in step.reaction_step_objects_below_arrow
                    ),
                )
            )
        return rows

    for view in (board.layout(), board.rebuild()):
        doc = view.to_document()
        assert doc.validate().is_valid
        assert len(doc.reaction_schemes) == 2
        assert roles(doc) == roles(source)
        assert len(Canvas.from_document(doc).pages[0].reactions) == 1 + len(retained)
    assert svg_without_cdxml_ids(board.to_svg()) == svg_without_cdxml_ids(board.rebuild().to_svg())


@pytest.mark.parametrize("nested", [False, True])
def test_rdkit_recovers_multiple_roles_and_renumbers_sparse_mapping_pairs(nested):
    reactions = pytest.importorskip("rdkit.Chem.rdChemReactions")
    board = Canvas(unit="pt")
    page = board.add_page(width=700, height=400)
    target = page.group(at=(30, 15)) if nested else page
    target.reaction_from_smiles("[CH3:8][OH:2].[Na+]>CC.Cl>[CH3:8][O-:2].[Na+]", at=(320, 140))
    _check(board)
    _check_rebuild(board)
    reopened = Canvas.from_string(board.to_cdxml())
    # Grouped fragments became readable by RDKit in this patch release.
    pytest.importorskip("rdkit", minversion="2024.3.4")
    for drawing in (board.layout(), reopened.layout(), reopened.rebuild()):
        (rxn,) = reactions.ReactionsFromCDXMLBlock(drawing.to_cdxml(), sanitize=True)
        assert rxn.GetNumReactantTemplates() == rxn.GetNumProductTemplates() == 2
        assert rxn.GetNumAgentTemplates() == 2
        for templates in (rxn.GetReactants(), rxn.GetProducts()):
            atom_numbers = {
                atom.GetAtomicNum(): atom.GetAtomMapNum()
                for mol in templates
                for atom in mol.GetAtoms()
            }
            assert atom_numbers == {6: 2, 8: 1, 11: 0}
        assert sorted(m.GetNumAtoms() for m in rxn.GetAgents()) == [1, 2]
