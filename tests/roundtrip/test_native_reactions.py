"""Compare useful visible geometry even if ChemDraw changes IDs and text anchors."""

from copy import deepcopy
from xml.etree import ElementTree as ET

import pytest
from tests.roundtrip.cleanup_cases import (
    REACTIONS,
    distance,
    opened,
    points,
    read,
    recording,
    source,
)

from cdxml_om import CDXMLDocument, Group, ReactionStep
from cdxml_om.canvas import Canvas, Text


def _roles(step):
    return tuple(
        len(x)
        for x in (
            step.reactants,
            step.products,
            step.agents,
            step.pluses,
            step.above,
            step.below,
            step.atom_map,
        )
    )


def _sign_centers(raw):
    page = ET.fromstring(raw).find("page")
    arrow = page.find("arrow")
    midpoint = (
        sum(complex(*map(float, arrow.get(key).split()[:2])) for key in ("Head3D", "Tail3D")) / 2
    )
    for text in page.findall("t"):
        if "".join(text.itertext()).strip() == "+":
            left, top, right, bottom = map(float, text.get("BoundingBox").split())
            yield complex(left + right, top + bottom) / 2 - midpoint


@pytest.mark.parametrize("case", REACTIONS)
def test_native_and_project_steps_match_after_translation_only(case):
    native = opened(case, "native-again")
    project = opened(case, "project-again")
    repeated = opened(case, "repeat-again")
    for board in (native, project, repeated):
        (step,) = board.pages[0].reactions
        assert _roles(step) == REACTIONS[case]
        assert not step.missing_pluses
        if case == "Rmapped":
            assert [(a.atom_map, b.atom_map) for a, b in step.atom_map] == [
                (2, 2),
                (3, 3),
                (11, 11),
            ]
        if case == "Rcaption":
            assert [t.value for t in step.above + step.below] == ["condition A", "condition B"]
        else:
            assert step.below == step.agents
    for result in (native, repeated):
        assert (
            distance(
                points(result, relative=True, signs=False),
                points(project, relative=True, signs=False),
            )
            < 0.13
        )
    # A newly inserted native '+' is left-justified. Its baseline is not its centre.
    left, right = (
        sorted(_sign_centers(source(case, mode)), key=lambda z: z.real)
        for mode in ("native-again", "project-again")
    )
    assert len(left) == REACTIONS[case][3]
    assert distance(left, right) < 0.02


@pytest.mark.parametrize("case", ("R-auto-save", "R-ideal-native"))
@pytest.mark.parametrize("missing", (False, True))
def test_hoisted_scheme_and_wrapped_participants_remain_editable(case, missing):
    doc = CDXMLDocument.from_string(read(f"groups/{case}.cdxml"))
    if missing:
        for owner in [doc.pages[0], *doc.find(Group)]:
            for label in list(owner.texts):
                if label.plain_text == "+":
                    owner.texts.remove(label)
    board = Canvas.from_document(doc, unit="pt")
    (step,) = board.pages[0].reactions
    assert step.missing_pluses == (2 if missing else 0)
    before = board.to_cdxml()
    with board.transaction() as tx:
        board.clean_up_reaction(step)
        assert not step.missing_pluses
        tx.flush()
        tx.rollback()
    assert board.to_cdxml() == before
    assert step.missing_pluses == (2 if missing else 0)
    board.clean_up_reaction(step)
    snapshot = board.to_cdxml()
    tag = f"groups/{case}{int(missing)}"
    log = recording(tag)
    assert log["commandID"] == 368 and log["enabled"] and log["executed"]
    reference = Canvas.from_string(read(tag + "-exchange.cdxml"), unit="pt")
    saved = Canvas.from_string(read(tag + "-native-again.cdxml"), unit="pt")
    assert _roles(saved.pages[0].reactions[0]) == REACTIONS["Rester"]
    for canvas in (board, board.rebuild()):
        original = canvas.to_document()
        assert original.find(Group)
        if missing:
            (bound,) = original.find(ReactionStep)
            assert len(bound.reaction_step_plusses) == 2
        exchange = canvas.to_document(flatten_reactions=True)
        assert not exchange.find(Group) and exchange.validate().is_valid
        flat = Canvas.from_document(exchange, unit="pt")
        assert distance(points(reference), points(flat)) < 1e-6
        assert _roles(flat.pages[0].reactions[0]) == _roles(saved.pages[0].reactions[0])
    assert board.to_cdxml() == snapshot


@pytest.mark.parametrize("slot", [0, 1])
@pytest.mark.parametrize("linked", [False, True])
def test_missing_left_or_right_separator_reuses_the_other_handle(slot, linked):
    tree = ET.fromstring(source("Rester", "native"))
    signs = tree.findall("page/t")
    tree.find("page").remove(signs[slot])
    if linked:
        tree.find(".//step").set("ReactionStepPlusses", signs[1 - slot].get("id"))
    unrelated = deepcopy(signs[slot])
    unrelated.set("p", "100 15")
    tree.find("page").append(unrelated)
    board = Canvas.from_string(ET.tostring(tree), unit="pt")
    (step,) = board.pages[0].reactions
    (kept,) = step.pluses
    assert step.missing_pluses == 1
    board.clean_up_reaction(step)
    assert step.pluses[1 - slot] is kept
    assert step.pluses[0].page_position[0] < step.pluses[1].page_position[0]
    for copy in (board, board.rebuild()):
        doc = copy.to_document()
        assert len(doc.find(ReactionStep)[0].reaction_step_plusses) == 2
        other = Canvas.from_document(doc, unit="pt")
        (reaction,) = other.pages[0].reactions
        assert _roles(reaction) == REACTIONS["Rester"]
        (outside,) = (
            t for t in other.pages[0].children if isinstance(t, Text) and t not in reaction.pluses
        )
        assert outside.page_position == pytest.approx((100, 15))


@pytest.mark.parametrize("problem", ("ambiguous", "duplicated", "wrong-role"))
def test_no_editable_reaction_if_links_or_recovered_separators_are_ambiguous(problem):
    tree = ET.fromstring(source("Rester", "native"))
    step = tree.find(".//step")
    sign = tree.find("page/t")
    if problem == "ambiguous":
        extra = deepcopy(sign)
        extra.set("id", "7001")
        tree.find("page").append(extra)
    elif problem == "duplicated":
        step.set("ReactionStepPlusses", f"{sign.get('id')} {sign.get('id')}")
    else:
        step.set("ReactionStepProducts", step.get("ReactionStepReactants"))
    board = Canvas.from_string(ET.tostring(tree))
    assert not board.pages[0].reactions
    assert board.to_document().find(ReactionStep)


def test_flatten_refuses_unrelated_content_and_preserves_the_source():
    doc = CDXMLDocument.from_string(read("groups/R-auto-save.cdxml"))
    doc.pages[0].groups[0].annotations.create(keyword="user-note", content="retain")
    board = Canvas.from_document(doc)
    before = board.to_cdxml()
    with pytest.raises(ValueError, match="additional properties"):
        board.to_document(flatten_reactions=True)
    assert board.to_cdxml() == before


@pytest.mark.parametrize(
    ("disabled", "enabled"),
    [
        ("R-auto", "Rflat-auto"),
        ("Ragents", "Ragents-noagentsign"),
        ("Rmulti", "Rmulti-noagentsign"),
    ],
)
def test_native_negative_controls_for_wrappers_and_agent_separators(disabled, enabled):
    for key, expected in ((disabled, False), (enabled, True)):
        log = recording(f"groups/{key}-native")
        assert log["selected"]["selAtoms"] and log["id"] == 368
        assert log["enabled"] is log["executed"] is expected
        raw = read(f"groups/{key}{'' if disabled == 'R-auto' else '-native'}.cdxml")
        board = Canvas.from_string(raw)
        (reaction,) = board.pages[0].reactions
        if disabled == "R-auto":
            assert bool(board.to_document().find(Group)) is not expected
        else:
            assert len(reaction.pluses) == REACTIONS[disabled][3] + int(not expected)
