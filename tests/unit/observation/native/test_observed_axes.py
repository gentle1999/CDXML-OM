"""Only explicit origin edits and relative writes can pin an imported frame here."""

import pytest

from cdxml_om import CDXMLDocument, Point2D

DRAWING = (
    '<CDXML><page><group id="1">'
    '<graphic id="2" GraphicType="Line" BoundingBox="0 0 40 0"/>'
    '<graphic id="3" GraphicType="Line" BoundingBox="80 0 120 0"/>'
    "</group></page></CDXML>"
)


def choose(doc, method):
    group, child = doc.get(1), doc.get(2)
    if method == "parent":
        return child.geometry.parent_space.origin
    if method == "local":
        return group.geometry.local_space.origin
    if method == "relative":
        delta = child.geometry.relative_position
        point = child.geometry.position
        return Point2D(point.x - delta.x, point.y - delta.y)
    if method == "freeze":
        return group.geometry.set_local_origin().origin
    if method == "write":
        child.geometry.relative_position = (3, 4)
        return child.geometry.parent_space.origin
    if method == "rebase":
        return group.geometry.set_local_origin((99, 23)).origin
    raise ValueError(method)


@pytest.mark.parametrize("method", ["parent", "local", "relative", "freeze", "write", "rebase"])
@pytest.mark.parametrize("flush", [True, False])
@pytest.mark.parametrize("prior", ["none", "read", "freeze", "rebase"])
def test_rollback_restores_the_origin_and_its_initialization_state(method, prior, flush):
    doc = CDXMLDocument.from_string(DRAWING)
    if prior == "read":
        assert choose(doc, "local") == Point2D(60, 0)
    elif prior == "freeze":
        assert choose(doc, "freeze") == Point2D(60, 0)
    elif prior == "rebase":
        doc.get(1).geometry.set_local_origin((5, 6))
    before = doc.to_string(), doc.geometry_version
    original = Point2D(5, 6) if prior == "rebase" else Point2D(60, 0)
    with doc.transaction() as tx:
        doc.get(3).geometry.translate(40, 0)
        expected = original if prior in ("freeze", "rebase") else Point2D(80, 0)
        if method == "rebase":
            expected = Point2D(99, 23)
        elif method == "freeze":
            expected = Point2D(80, 0)
        assert choose(doc, method) == expected
        if flush:
            doc.get(1).geometry.rotate(90)
            tx.flush()
            doc.clear_geometry_cache()
        tx.rollback()
    assert (doc.to_string(), doc.geometry_version) == before
    # A formerly uninitialized reference must still follow preceding edits.
    doc.get(3).geometry.translate(20, 0)
    wanted = original if prior in ("freeze", "rebase") else Point2D(70, 0)
    child = doc.get(2)
    child.geometry.relative_position = (5, 8)
    assert child.geometry.position == Point2D(wanted.x + 5, wanted.y + 8)
    assert child.geometry.parent_space.origin == wanted


@pytest.mark.parametrize("method", ["parent", "local", "relative", "freeze", "write", "rebase"])
def test_commit_keeps_only_explicitly_selected_references(method):
    doc = CDXMLDocument.from_string(DRAWING)
    with doc.transaction():
        doc.get(3).geometry.translate(40, 0)
        chosen = choose(doc, method)
    expected = Point2D(99, 23) if method == "rebase" else Point2D(80, 0)
    assert chosen == expected
    doc.get(3).geometry.translate(20, 0)
    if method in ("parent", "local", "relative"):
        expected = Point2D(90, 0)
    doc.get(2).geometry.relative_position = (5, 8)
    assert doc.get(2).geometry.position == Point2D(expected.x + 5, expected.y + 8)


@pytest.mark.parametrize("freeze_first", [False, True])
@pytest.mark.parametrize("observe", [False, True])
def test_regular_observation_leaves_the_default_turn_pivot_live(freeze_first, observe):
    doc = CDXMLDocument.from_string(DRAWING)
    group, child, peer = (doc.get(i) for i in (1, 2, 3))
    if freeze_first:
        assert group.geometry.set_local_origin().origin == Point2D(60, 0)
    if observe:
        version = doc.geometry_version
        _ = group.geometry.position, group.geometry.bounds, child.geometry.page_space
        _ = (
            group.geometry.local_space,
            child.geometry.parent_space,
            child.geometry.relative_position,
        )
        doc.to_svg(strict=True)
        doc.clear_geometry_cache()
        assert doc.geometry_version == version
    peer.geometry.translate(40, 0)
    group.geometry.rotate(90)
    # The center is now (80, 0). Choosing a local reference never changes
    # the default turn center, only explicit local-coordinate conversions.
    assert child.geometry.position == Point2D(80, -60)
    assert peer.geometry.position == Point2D(80, 60)
    assert group.geometry.local_space.origin == Point2D(80, -20 if freeze_first else 0)
    assert child.geometry.relative_position == Point2D(-40 if freeze_first else -60, 0)
