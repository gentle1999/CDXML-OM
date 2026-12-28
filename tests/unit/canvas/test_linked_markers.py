"""A charge can be stored before its driver, in a different group, or inside the fragment."""

from __future__ import annotations

from dataclasses import astuple

import pytest

from cdxml_om import CDXMLDocument, Graphic
from cdxml_om.canvas import Canvas

ATOM = (
    '<fragment id="21"><n id="19" p="10 15" Element="11" NumHydrogens="0" Charge="1"/></fragment>'
)
MARK = (
    '<graphic id="13" BoundingBox="19 7 14 7" GraphicType="Symbol" SymbolType="Plus">'
    '<represent attribute="Charge" object="19"/></graphic>'
)


def document(storage: str, forward: bool) -> str:
    first = ATOM
    second = MARK
    if storage == "fragment":
        first = ATOM.replace("</fragment>", f"{MARK}</fragment>")
        second = ""
    elif storage == "page":
        first = f'<group id="7">{first}</group>'
    elif storage == "sibling":
        second = f'<group id="66">{MARK}</group>'
    contents = second + first if forward else first + second
    return f'<CDXML><page id="80" BoundingBox="0 0 200 200">{contents}</page></CDXML>'


def exercise(board, operation, mode):
    for action in operation:
        atom = board.get(19)
        marker = board.get(13)
        group = board.get(7) or board.get(66)
        match action:
            case "shift":
                atom.translate(4, 6)
            case "turn":
                atom.rotate(71)
            case "resize":
                board.get(21).scale(1.3)
            case "group-turn":
                group.rotate(30)
            case "group-shift":
                group.translate(4, 3)
            case "drag":
                marker.translate(1.5, 3)
            case "spin":
                marker.rotate(20)
            case "scale":
                marker.scale(1.25)
            case "pivot":
                atom.rotate(40, origin=(10, 15))
            case _:
                raise AssertionError(action)
        if mode == "preview":
            board.layout()
        elif mode == "reopen":
            board = Canvas.from_string(board.to_cdxml(), unit="pt")
    fresh = board.rebuild().to_document()
    retained = board.to_document()
    actual = retained.get(13)
    link = actual.representations[0]
    assert link.object_reference is retained.get(19)
    assert board.get(13).page_position == pytest.approx(astuple(actual.geometry.position))
    (recreated,) = fresh.find(Graphic)
    assert recreated.representations[0].object_reference.element == 11
    box = astuple(actual.bounding_box)
    assert astuple(recreated.bounding_box) == pytest.approx(box)
    assert not fresh.validate().errors
    return box


_BASIC = (
    "shift",
    "shift drag",
    "turn drag",
    "drag turn",
    "turn scale",
    "resize turn",
    "scale drag",
    "drag shift scale",
    "spin resize turn",
    "turn shift resize",
    "drag turn scale",
    "resize turn drag",
)
_GROUPED = (
    "group-turn",
    "group-turn shift",
    "shift group-turn",
    "group-turn turn",
    "turn group-turn",
    "group-shift group-turn",
    "group-shift pivot",
    "group-turn pivot shift group-shift",
    "drag group-turn resize",
    "group-turn group-shift drag resize",
)
_CASES = [
    (place, actions)
    for place in ("fragment", "group", "page", "sibling")
    for actions in (_BASIC + _GROUPED if place in ("page", "sibling") else _BASIC)
]


@pytest.mark.parametrize("storage, actions", _CASES)
@pytest.mark.parametrize("forward", [True, False])
def test_ordered_gestures_match_before_or_after_reopening(storage, actions, forward):
    source = document(storage, forward)
    results = [
        exercise(Canvas.from_string(source, unit="pt"), actions.split(), mode)
        for mode in ("batch", "preview", "reopen")
    ]
    assert results[1] == pytest.approx(results[0])
    assert results[2] == pytest.approx(results[0])


@pytest.mark.parametrize("storage", ["fragment", "group", "page", "sibling"])
def test_stationary_pivot_moves_only_the_attached_mark(storage):
    xml = document(storage, True)
    doc = CDXMLDocument.from_string(xml)
    original = doc.get(19).position
    doc.get(19).geometry.rotate(90, origin=(10, 15))
    assert doc.get(19).position == original
    assert astuple(doc.get(13).bounding_box) == pytest.approx((18, 24, 18, 19))
    board = Canvas.from_string(xml, unit="pt")
    board.get(19).rotate(90)
    assert astuple(board.to_document().get(13).bounding_box) == astuple(doc.get(13).bounding_box)


def test_closed_common_branch_never_updates_a_local_offset_twice():
    xml = (
        document("group", False)
        .replace('<fragment id="21">', '<group id="55"><fragment id="21">')
        .replace("</page>", "</group></page>")
    )
    board = Canvas.from_string(xml, unit="pt")
    board.get(55).translate(30, 15)
    stored = board.to_document()
    assert astuple(stored.get(13).bounding_box) == (49, 22, 44, 22)
    assert board.last_layout.controls == 1
    assert astuple(board.rebuild().to_document().find(Graphic)[0].bounding_box) == (49, 22, 44, 22)
