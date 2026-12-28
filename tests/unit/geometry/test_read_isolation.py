"""Reading a point must preserve placement order and independent pending edits."""

import pytest
from tests.paths import FIXTURES

from cdxml_om import CDXMLDocument as Doc
from cdxml_om import MutationError, Point2D

B10 = FIXTURES / "chemdraw/experiments/01/inputs/B10.cdxml"


def finish(doc, label):
    saved = doc.to_string()
    svg = doc.to_svg(strict=True)
    assert not doc.validate().issues
    reopened = Doc.from_string(saved)
    assert not reopened.validate().issues
    assert reopened.to_svg(strict=True) == svg
    return label.position.x, label.bounding_box.left, doc.root.bounding_box, saved, svg


@pytest.mark.parametrize("cut", [False, True], ids=["connected", "cut"])
def test_b10_reading_a_label_does_not_cancel_its_placement(cut):
    def replay(read):
        doc = Doc.from_file(B10)
        assert not doc.validate().issues
        if cut:
            doc.delete(doc.get(14632))
        assert not doc.validate().issues
        doc.to_svg(strict=True)
        label = doc.get(14629).texts[0]
        doc.get(14633).geometry.translate(2, 0)
        label.position = (291.39, 96.4)
        if read:
            assert label.position == Point2D(291.39, 96.4)
        return finish(doc, label)

    ordered = replay(False)
    assert ordered[0] == ordered[1] == ordered[2].left == 291.39
    assert replay(True) == ordered


def small(case, x):
    first = '<n id="1" p="10 10"/>'
    flag = "" if case == "absent" else ' NeedsClean="yes"'
    second = (
        f'<n id="2" p="50 10" Element="8"{flag}><t id="3" p="{x} 13.9" '
        f'BoundingBox="{x} 6 {x + 8} 15"><s size="10" face="96">O</s></t></n>'
    )
    split = "</fragment><fragment>" if case == "separate" else ""
    bond = '<b id="4" B="1" E="2"/>' if case == "bonded" else ""
    doc = Doc.from_string(
        f"<CDXML><page><fragment>{first}{split}{second}{bond}</fragment></page></CDXML>"
    )
    assert not doc.validate().issues
    return doc


@pytest.mark.parametrize("case", ("disconnected", "absent", "bonded", "separate"))
def test_a_point_query_does_not_change_saved_coordinates(case):
    def replay(read):
        doc = small(case, 46)
        label = doc.get(3)
        doc.get(1).geometry.translate(5, 0)
        label.position = (42, 13.9)
        if read:
            assert label.position == Point2D(42, 13.9)
        return finish(doc, label)

    ordered = replay(False)
    assert ordered[0] == ordered[1] == 42
    assert replay(True) == ordered


@pytest.mark.parametrize("case", ("disconnected", "absent", "bonded", "separate"))
def test_a_self_assignment_matches_the_ordered_result(case):
    def replay(flush):
        doc = small(case, 44)
        label = doc.get(3)
        doc.get(1).geometry.translate(5, 0)
        if flush:
            doc.to_string()
        label.geometry.position = label.geometry.position
        return finish(doc, label)

    assert replay(False) == replay(True)


@pytest.mark.parametrize("case", ("none", "inline", "superseded", "arrow", "above"))
def test_an_unrelated_reaction_reference_does_not_reject_a_point_on_another_page(case):
    # The unrelated link targets 3, 4 or 6, never the moved arrow or the rejected group.
    scheme = {
        "arrow": 'ReactionStepArrows="4"',
        "inline": 'ReactionStepArrows="3"',
        "above": 'ReactionStepObjectsAboveArrow="6"',
    }.get(case)
    metadata = f"<scheme><step {scheme}/></scheme>" if scheme else ""
    alt = ' SupersededBy="4"' if case == "superseded" else ""
    doc = Doc.from_string(
        f'<CDXML><page>{metadata}<arrow id="3" Head3D="40 2 0" Tail3D="2 2 1"{alt}/>'
        '<arrow id="1" Head3D="20 1 1" Tail3D="1 1 1"/></page>'
        '<page><arrow id="4" Head3D="30 2 0" Tail3D="2 2 1"/>'
        '<t id="6" p="10 12"><s>note</s></t>'
        '<group id="5"><arrow Visible="no" Head3D="30 10 0" Tail3D="4 2 0"/></group>'
        "</page></CDXML>"
    )
    assert not doc.validate().issues
    for page in (1, 2):
        doc.to_svg(page=page, strict=True)
    arrow = doc.get(1)
    arrow.geometry.head = (30, 9)
    doc.get(5).geometry.rotate(30)
    assert arrow.geometry.head == Point2D(30, 9)
    assert doc.layout_pending
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    assert arrow.geometry.head == Point2D(30, 9)
    assert Doc.from_string(doc.to_string()).get(1).geometry.head == Point2D(30, 9)
