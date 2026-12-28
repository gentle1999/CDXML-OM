"""Retained input is the no-edit oracle. The independent drawing recipe stays separate."""

from __future__ import annotations

from collections import Counter
from dataclasses import astuple
from enum import Enum
from gc import get_referents
from pathlib import Path
from types import FunctionType, ModuleType

import pytest
from examples.feng_s31.draw import PREVIEW, SIZE_CM, build, draw_on
from examples.feng_s31.edit import edit
from tests.exports import marked_cdxml
from tests.paths import FIXTURES
from tests.roundtrip.logical_cases import binding_cases
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import BoundingBox, CDXMLDocument, CDXMLElement, Node, Point2D, Point3D, Text
from cdxml_om.canvas import Canvas, EnergyProfile, Rectangle

FILES = tuple(sorted(FIXTURES.rglob("*.cdxml")))
LITERATURE = FIXTURES / "literature/feng-2026"


def _assert_logical_pages(canvas: Canvas) -> None:
    """Walk stored values, including slots and cycles, without evaluating any properties."""
    # The canvas owns a projection. Its pages must also work in a fresh session.
    stack: list[object] = list(canvas.pages)
    seen: set[int] = set()
    while stack:
        value = stack.pop()
        if id(value) in seen:
            continue
        seen.add(id(value))
        if isinstance(
            value, (int, float, str, bytes, type(None), Enum, type, FunctionType, ModuleType)
        ):
            continue
        assert not isinstance(value, (CDXMLDocument, CDXMLElement, Point2D, Point3D, BoundingBox))
        assert not type(value).__module__.startswith(
            ("lxml.", "cdxml_om.layout.", "cdxml_om.geometry.", "cdxml_om.canvas.adapters.")
        ), type(value)
        stack.extend(get_referents(value))


@pytest.mark.parametrize(
    "owner,field,source",
    [pytest.param(kind, name, xml, id=key) for key, kind, name, xml in binding_cases()],
)
def test_each_declared_field_survives_a_fresh_projection_on_every_owner(owner, field, source):
    doc = CDXMLDocument.from_string(source)
    assert not doc.validate().errors
    expected = doc.find(owner)[0]
    board = Canvas.from_string(source, unit="pt")
    retained = board.layout()
    rebuilt = board.rebuild()
    _assert_logical_pages(board)
    fresh = rebuilt.to_document()
    assert not fresh.validate().errors
    actual = fresh.find(owner)[0]
    assert actual.is_explicit(getattr(owner, field))
    assert getattr(actual, field) == getattr(expected, field)
    assert retained.to_cdxml() == marked_cdxml(doc)
    for frame in ("page", "auto", "content"):
        assert svg_without_cdxml_ids(
            rebuilt.to_svg(frame=frame, strict=False)
        ) == svg_without_cdxml_ids(retained.to_svg(frame=frame, strict=False))


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(FIXTURES)))
def test_opening_is_lossless_for_every_native_fixture(path: Path) -> None:
    """Include malformed links, unsupported extensions, alternate spellings and empty books."""
    doc = CDXMLDocument.from_file(path)
    canvas = Canvas.from_file(path)
    _assert_logical_pages(canvas)
    assert canvas.to_cdxml() == marked_cdxml(doc)
    assert not canvas.last_layout.controls and not canvas.last_layout.additions
    for index in range(1, len(doc.pages) + 1):
        assert canvas.to_svg(page=index, frame="auto", padding=2, strict=False) == doc.to_svg(
            page=index
        )

    if path.relative_to(FIXTURES).as_posix() in {
        "cdxml/dangling_reference.cdxml",
        "cdxml/duplicate_id.cdxml",
        "cdxml/empty.cdxml",
        "full_schema/mapped_fields.cdxml",
    }:
        assert doc.validate().errors
        return

    retained = canvas.layout()
    independent = canvas.rebuild()
    _assert_logical_pages(canvas)
    assert not independent.to_document().validate().errors
    for index in range(1, len(doc.pages) + 1):
        for frame in ("auto", "content", "page"):
            for size in (None, (1550, 910)):
                expected, actual = (
                    svg_without_cdxml_ids(
                        result.to_svg(
                            page=index, frame=frame, raster_size=size, padding=2, strict=False
                        )
                    )
                    for result in (retained, independent)
                )
                assert expected == actual, (index, frame, size)
    assert canvas.layout() is retained
    assert canvas.to_cdxml() == marked_cdxml(doc)


@pytest.mark.parametrize(
    "name, fragment, count, routes",
    [
        ("FigS27", 49621, 5, 1),
        ("FigS31", 61849, 11, 3),
    ],
)
@pytest.mark.parametrize("warm", [False, True])
@pytest.mark.parametrize("via", ["file", "document", "string"])
def test_edit_a_real_energy_level_and_preserve_every_other_node(
    name, fragment, count, routes, warm, via
):
    path = LITERATURE / f"{name}.cdxml"
    source = CDXMLDocument.from_file(path)
    expected = source.to_string()
    match via:
        case "file":
            canvas = Canvas.from_file(path)
        case "string":
            canvas = Canvas.from_string(expected)
        case _:
            canvas = Canvas.from_document(source)
    assert canvas.unit == "cm"
    graph = canvas.get(fragment)
    assert isinstance(graph, EnergyProfile)
    assert len(graph.levels) == count
    assert len(graph.paths) == routes
    assert all(len(route.levels) == 5 for route in graph.paths)
    assert len({path.levels[0] for path in graph.paths}) == 1
    assert len({path.levels[-1] for path in graph.paths}) == 1
    before = canvas.layout()
    if warm:
        assert before.to_svg(frame="auto", padding=2) == source.to_svg(strict=True)
    level = graph.paths[0].levels[1]
    key = canvas.object_id(level)
    center = source.get(Node, key)
    actual = astuple(center.position)
    assert level.page_position == pytest.approx([v * 2.54 / 72 for v in actual])
    canvas.unit = "mm"
    level.translate(2.54, 0)
    drawing = canvas.layout()
    assert canvas.last_layout.controls == 1
    assert not canvas.last_layout.additions
    doc = drawing.to_document()
    assert doc.to_string() == drawing.to_cdxml()
    assert source.to_string() == expected
    assert before.to_cdxml() == marked_cdxml(source)
    assert not doc.validate().errors
    changed = []
    for node in source.find(Node):
        current = doc.get(Node, node.id)
        if current.position != node.position:
            changed.append(node.id)
            assert canvas.get(node.id) is level
            assert current.position.x == pytest.approx(node.position.x + 7.2)
            assert current.position.y == pytest.approx(node.position.y)
    assert len(changed) == 3 and key in changed
    assert [t.position for t in doc.find(Text)] == [t.position for t in source.find(Text)]
    reopened = Canvas.from_string(drawing.to_cdxml(), unit="mm")
    assert reopened.get(key).page_position == pytest.approx(level.page_position, abs=0.002)
    assert reopened.to_svg() == drawing.to_svg()
    assert drawing.to_svg(frame="auto", padding=2) == doc.to_svg(strict=True)


def test_feng_rectangle_uses_the_shape_axes_instead_of_directed_corner_order():
    path = LITERATURE / "FigS31.cdxml"
    canvas = Canvas.from_file(path, unit="pt")
    box = canvas.get(63929)
    assert isinstance(box, Rectangle) and box.dashed
    assert box.position == pytest.approx((185.13, 255.34))
    assert box.size == pytest.approx((99.12, 56.74))
    previous = canvas.layout()
    box.translate(10, 1)
    moved = canvas.to_document()
    assert astuple(moved.get(63929).center_3d) == pytest.approx((244.69, 284.71, 0))
    box.translate(-10, -1)
    assert canvas.to_svg() == previous.to_svg()
    assert Canvas.from_string(canvas.to_cdxml()).to_svg() == previous.to_svg()


def test_reopening_the_authored_s31_recovers_shared_routes_and_bound_captions():
    original = build()
    page = original.pages[0]
    profile = next(item for item in page.children if isinstance(item, EnergyProfile))
    doc = original.to_document()
    loaded = Canvas.from_document(doc)
    # A nickname's synthesized definition must be instantiated once. SVG
    # alone cannot detect a second hidden fragment under every nickname.
    independent = loaded.rebuild()
    actual = independent.to_document()
    assert Counter(map(type, actual.find(CDXMLElement))) == Counter(
        map(type, doc.find(CDXMLElement))
    )
    assert svg_without_cdxml_ids(independent.to_svg(raster_size=PREVIEW)) == svg_without_cdxml_ids(
        original.to_svg(raster_size=PREVIEW)
    )
    restored = loaded.get(original.object_id(profile))
    assert isinstance(restored, EnergyProfile)
    assert len(restored.paths) == 3 and len(restored.levels) == 11
    assert len({p.levels[0] for p in restored.paths}) == 1
    assert all(len(level.children) == 2 for level in restored.levels)
    target = profile.paths[0].levels[1]
    loaded.get(original.object_id(target)).translate(0.254, 0)
    target.translate(0.254, 0)
    assert loaded.to_svg() == original.to_svg()
    assert loaded.to_cdxml() == original.to_cdxml()
    assert Canvas.from_string(loaded.to_cdxml()).to_svg() == original.to_svg()


@pytest.mark.parametrize("name", ["FigS27", "FigS31"])
@pytest.mark.parametrize("change", ["level", "profile", "unconnected"])
def test_recover_real_level_directions_after_an_edit_breaks_the_shape_heuristic(name, change):
    canvas = Canvas.from_file(LITERATURE / f"{name}.cdxml", unit="pt")
    (graph,) = canvas.find(EnergyProfile)
    assert "cdxml-om." not in canvas.to_cdxml()
    if change == "profile":
        graph.rotate(121, origin=(250, 200))
    elif change == "level":
        graph.levels[-1].rotate(195)
        graph.levels[0].rotate(35)
    else:
        graph.level(at=(222, 180))
    xml = canvas.to_cdxml()
    restored = Canvas.from_string(xml, unit="pt")
    (other,) = restored.find(EnergyProfile)
    assert len(other.levels) == len(graph.levels)
    assert restored.to_cdxml() == xml
    assert restored.to_svg() == canvas.to_svg()
    for a, b in zip(graph.levels, other.levels, strict=True):
        assert b.position == pytest.approx(a.position, abs=1e-6)
        for p, q in zip(a.ends_cm, b.ends_cm, strict=True):
            assert q == pytest.approx(p, abs=1e-7)

    def routes(owner, profile):
        return [tuple(owner.object_id(level) for level in path.levels) for path in profile.paths]

    assert routes(restored, other) == routes(canvas, graph)


@pytest.mark.parametrize("source", ["original", "blank", "redrawn"])
def test_same_recipe_moves_exactly_three_nodes_and_two_captions(source, tmp_path):
    match source:
        case "original":
            canvas = Canvas.from_file(LITERATURE / "FigS31.cdxml")
        case "redrawn":
            canvas = Canvas.from_string(build().to_cdxml())
        case _:
            canvas = build()
    before = canvas.to_document()
    moved = edit(canvas)
    _assert_logical_pages(canvas)
    prior = canvas.layout()
    _assert_logical_pages(canvas)
    assert not canvas.last_layout.additions
    previous = canvas.object_id(moved)
    out = tmp_path / "edited.cdxml"
    svg = tmp_path / "edited.svg"
    prior.save(out)
    prior.save(svg, frame="auto", padding=2)
    after = CDXMLDocument.from_file(out)
    assert not after.validate().issues
    assert svg.read_text(encoding="utf-8") == after.to_svg(strict=True)
    for cls, count in ((Node, 3), (Text, 2)):
        changed = []
        for left, right in zip(before.find(cls), after.find(cls), strict=True):
            assert left.id == right.id
            if left.position != right.position:
                assert right.position.x - left.position.x == pytest.approx(7.2, abs=1e-8)
                assert right.position.y == pytest.approx(left.position.y)
                changed.append(left)
        assert len(changed) == count

    restored = Canvas.from_file(out, unit="mm")
    level = restored.get(previous)
    assert {t.value for t in level.children} == {"3.2", "2-Kα"}
    level.translate(-2.54, 0)
    assert restored.to_svg(frame="auto", padding=2) == before.to_svg(strict=True)


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize("has_arrow", [False, True])
def test_the_complete_recipe_can_be_appended_to_a_solved_page(reopen, has_arrow):
    def start():
        canvas = Canvas()
        page = canvas.add_page(width=SIZE_CM[0], height=SIZE_CM[1])
        if has_arrow:
            page.arrow((5, 8), (6, 8))
        return canvas

    eager = start()
    draw_on(eager.pages[0])
    expected = eager.layout()
    canvas = start()
    if reopen:
        canvas = Canvas.from_string(canvas.to_cdxml())
    before = canvas.layout()
    original = before.to_cdxml()
    before.to_svg()
    draw_on(canvas.pages[0])
    current = canvas.layout()
    assert canvas.last_layout.pages == (1,)
    assert current.to_cdxml() == expected.to_cdxml()
    assert current.to_svg(raster_size=PREVIEW) == expected.to_svg(raster_size=PREVIEW)
    assert before.to_cdxml() == original
    assert not current.to_document().validate().errors


@pytest.mark.parametrize("name", ["FigS27", "FigS31"])
def test_append_the_recipe_to_an_existing_book_without_changing_the_first_page(name):
    canvas = Canvas.from_file(LITERATURE / f"{name}.cdxml", unit="mm")
    original = canvas.to_svg()
    first = canvas.pages[0]
    handle = first.find(EnergyProfile)[0]
    identifier = canvas.object_id(handle)
    width, height = SIZE_CM
    extra = canvas.add_page(width=10 * width, height=10 * height)
    with pytest.raises(ValueError, match="cm"):
        draw_on(extra)
    assert not extra.children
    canvas.unit = "cm"
    draw_on(extra)
    second = canvas.to_svg(page=2)
    assert canvas.last_layout.pages == (2,)
    assert canvas.get(identifier) is handle
    assert canvas.to_svg() == original
    assert len(first.find(EnergyProfile)[0].paths) == (1 if name == "FigS27" else 3)
    assert len(extra.find(EnergyProfile)[0].paths) == 3
    doc = canvas.to_document()
    assert not doc.validate().errors
    reopened = Canvas.from_string(doc.to_string())
    assert reopened.to_svg(page=2) == second
    assert reopened.to_svg() == original
