"""Outward edits from B documents. Native C files are never the target of this sweep."""

from __future__ import annotations

from collections import Counter

from tools.svg_coverage.movements import Movement, Viewports, movements

from cdxml_om import BoundingBox, CDXMLDocument, CDXMLElement, Fragment, Node, Point2D
from cdxml_om.geometry import coordinates_of

CASES = tuple(movements())


def test_complete_outward_sweep() -> None:
    assert len(CASES) == len({move.name for move in CASES}) == 496
    assert set(Counter(move.source for move in CASES).values()) == {16}
    assert Counter((m.direction, m.distance) for m in CASES) == {
        (side, step): 31 for side in ("left", "top", "right", "bottom") for step in (1, 10, 20, 40)
    }


def _contains(box: BoundingBox, point: Point2D) -> bool:
    return (
        box.left - 0.005 <= point.x <= box.right + 0.005
        and box.top - 0.005 <= point.y <= box.bottom + 0.005
    )


def _coordinates(doc: CDXMLDocument):
    return [
        (index, type(item), coordinate.name, coordinate.role, coordinate.value)
        for index, item in enumerate(doc.find(CDXMLElement))
        for coordinate in coordinates_of(item)
    ]


def pytest_generate_tests(metafunc):
    if "move" in metafunc.fixturenames:
        # Always replay the intermediate steps for rotating stereo tags and the clipped CH3.
        cases = CASES
        if not metafunc.config.getoption("--exhaustive"):
            cases = tuple(
                m
                for m in CASES
                if m.distance in (1, 40) or m.source.stem in {"B03", "B16", "B17", "B18", "B43"}
            )
        metafunc.parametrize("move", cases, ids=lambda m: m.name)


def test_outward_edit_keeps_atom_and_label_inside_persisted_and_drawn_frames(move: Movement):
    document = move.edit()
    assert document.auto_layout and not document.validate().errors
    before = document.to_string()
    view = Viewports.render(document)
    assert document.to_string() == before
    restored = CDXMLDocument.from_string(before)
    assert restored.to_svg(strict=True) == view.automatic.svg
    assert restored.to_svg(frame="content", strict=True) == view.content.svg
    atom = restored.get(Node, move.atom)
    assert atom.position == move.destination
    assert isinstance(atom.parent, Fragment)
    for frame in (atom.parent.bounding_box, restored.root.bounding_box, view.automatic.bounds):
        assert frame is not None and _contains(frame, atom.position)
        for label in atom.texts:
            if label.visible and (box := label.bounding_box) is not None:
                assert _contains(frame, Point2D(box.left, box.top))
                assert _contains(frame, Point2D(box.right, box.bottom))

    source = CDXMLDocument.from_file(move.source)
    start = source.get(Node, move.atom).position
    # Replay the same gesture through the geometry editor, including on
    # documents that store a separate 3D coordinate or inherited labels.
    projected = CDXMLDocument.from_file(move.source)
    projected.get(Node, move.atom).geometry.position = move.destination
    assert _coordinates(projected) == _coordinates(document)
    assert projected.to_svg(strict=True) == view.automatic.svg
    midpoint = Point2D(
        round((start.x + move.destination.x) / 2, 8),
        round((start.y + move.destination.y) / 2, 8),
    )
    assert midpoint not in (start, move.destination)
    expected = _coordinates(source)
    original_svg = source.to_svg(strict=True)
    # A reverse edit in either session restores the fitted frames and tags.
    for drawing in (document, restored):
        drawing.get(Node, move.atom).position = start
        assert _coordinates(drawing) == expected
        assert drawing.to_svg(strict=True) == original_svg

    # Start again at the edited position. Continue the drag through three
    # independent histories, including a reset without XML serialization.
    live = move.edit()
    resumed = CDXMLDocument.from_string(before)
    reset = move.edit()
    reset.auto_layout = False
    reset.auto_layout = True
    for drawing in (live, resumed, reset):
        assert drawing.to_string() == before
        drawing.get(Node, move.atom).position = midpoint
        assert not drawing.validate().errors
    expected = _coordinates(live)
    svg = live.to_svg(strict=True)
    for drawing in (resumed, reset):
        assert _coordinates(drawing) == expected
        assert drawing.to_svg(strict=True) == svg
