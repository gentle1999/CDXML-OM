"""A control must use the placement and storage active when it was edited."""

from __future__ import annotations

import pytest

from cdxml_om import CDXMLDocument, Point2D, Point3D
from cdxml_om.layout.logical import LogicalGeometry

_POINTS = {"head": (30, 40, 7), "tail": (10, 25, 8)}


def graphic(kind, side, mode):
    """Start with a full, partial or absent pair of explicit 3D endpoints."""
    opposite = "tail" if side == "head" else "head"
    missing = {
        "missing-both": (side, opposite),
        "missing-target": (side,),
        "missing-other": (opposite,),
    }.get(mode, ())
    fields = "".join(
        f' {name.title()}3D="{x} {y} {z}"'
        for name, (x, y, z) in _POINTS.items()
        if name not in missing
    )
    angle = ' AngularSize="45"' if kind == "Arc" else ""
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><graphic id="1" GraphicType="{kind}"{angle}'
        f' BoundingBox="30 40 10 25"{fields}/></page></CDXML>'
    )
    item = doc.get(1)
    if mode in ("clear", "restore"):
        setattr(item, opposite + "_3d", None)
    for key in (opposite,) if mode == "restore" else missing:
        setattr(item, key + "_3d", _POINTS[key])
    setattr(item.geometry, side, (55, 68))
    return doc


@pytest.mark.parametrize("kind", ["Line", "Arc"])
@pytest.mark.parametrize("side", ["head", "tail"])
@pytest.mark.parametrize(
    "mode", ["missing-both", "missing-target", "missing-other", "complete", "clear", "restore"]
)
@pytest.mark.parametrize("read", ["field", "handle", "evict"])
def test_endpoint_storage_transition_matches_ordered_layout(kind, side, mode, read):
    baseline = graphic(kind, side, mode)
    expected = baseline.to_string()
    doc = graphic(kind, side, mode)
    item = doc.get(1)
    if read == "evict":
        doc.clear_geometry_cache()
    if read == "handle":
        assert getattr(item.geometry, side) == Point2D(55, 68)
    # After clearing the other endpoint, this unpaired field remains dormant.
    # The two visible ends are again driven by the legacy box.
    raw = _POINTS[side]
    point = Point3D(*raw) if mode == "clear" else Point3D(55, 68, raw[2])
    assert getattr(item, side + "_3d") == point
    assert getattr(item.geometry, side) == Point2D(55, 68)
    assert doc.to_string() == expected
    svg = baseline.to_svg(strict=True)
    doc.clear_geometry_cache()
    assert doc.to_string() == expected and doc.to_svg(strict=True) == svg
    reopened = CDXMLDocument.from_string(doc.to_string())
    assert getattr(reopened.get(1).geometry, side) == Point2D(55, 68)
    assert reopened.to_svg(strict=True) == svg


def table(depth, field, order):
    attr = "BoundsInParent" if field == "bounds_in_parent" else "BoundingBox"
    content = '<fragment><n id="1" p="10 10"/></fragment>'
    if depth == 2:
        content = f'<table><page id="9" {attr}="5 6 65 66">{content}</page></table>'
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><table><page id="4" {attr}="10 15 110 115">{content}</page>'
        f'<page id="10" {attr}="110 15 210 115"><fragment><n id="11" p="6 7"/>'
        "</fragment></page></table></page></CDXML>"
    )
    doc.to_svg(strict=True)
    setattr(doc.get(10), field, (210, 15, 310, 115))
    doc.get(11).geometry.translate(7, 11)
    if order != "after":
        setattr(doc.get(4), field, (110, 35, 210, 135))
        if depth == 2:
            setattr(doc.get(9), field, (11, 7, 71, 67))
    if order != "frame":
        doc.get(1).geometry.absolute_position = (170, 80)
    if order in ("after", "both"):
        setattr(doc.get(4), field, (60, 70, 160, 170))
        if depth == 2:
            setattr(doc.get(9), field, (6, 14, 66, 74))
    return doc


def watch_controls(hooks):
    apply = LogicalGeometry.apply
    seen = []

    def trace(self, command, *args, **kwargs):
        if hasattr(command, "owner"):
            seen.append(command.owner)
        else:
            seen.extend(command.targets)
        return apply(self, command, *args, **kwargs)

    hooks.setattr(LogicalGeometry, "apply", trace)
    return seen


@pytest.mark.parametrize("field", ["bounds_in_parent", "bounding_box"])
@pytest.mark.parametrize("read", ["field", "absolute", "origin"])
@pytest.mark.parametrize(
    ("depth", "order", "local", "absolute"),
    [
        (1, "frame", (10, 10), (120, 45)),
        (1, "before", (60, 45), (170, 80)),
        (1, "after", (160, 65), (220, 135)),
        (1, "both", (60, 45), (120, 115)),
        (2, "frame", (10, 10), (131, 52)),
        (2, "before", (49, 38), (170, 80)),
        (2, "after", (155, 59), (221, 143)),
        (2, "both", (49, 38), (115, 122)),
    ],
)
def test_absolute_target_uses_its_own_cell_revision(
    depth, order, local, absolute, read, field, monkeypatch
):
    baseline = table(depth, field, order)
    expected = baseline.to_string(), baseline.to_svg(strict=True)
    doc = table(depth, field, order)
    atom = doc.get(1)
    with monkeypatch.context() as hooks:
        seen = watch_controls(hooks)
        if read == "origin":
            assert atom.geometry.page_space.origin == Point2D(
                absolute[0] - local[0], absolute[1] - local[1]
            )
        if read == "field":
            assert atom.position == Point2D(*local)
        doc.clear_geometry_cache()
        assert atom.geometry.absolute_position == Point2D(*absolute)
        assert atom.position == Point2D(*local)
        assert doc.layout_pending and {doc.get(10), doc.get(11)}.isdisjoint(seen)
    assert (doc.to_string(), doc.to_svg(strict=True)) == expected
    doc.clear_geometry_cache()
    assert (doc.to_string(), doc.to_svg(strict=True)) == expected
    reopened = CDXMLDocument.from_string(doc.to_string())
    assert reopened.get(1).geometry.absolute_position == Point2D(*absolute)
    assert reopened.get(11).geometry.absolute_position == Point2D(223, 33)
    assert reopened.to_svg(strict=True) == expected[1]


@pytest.mark.parametrize("absolute", [True, False])
def test_cell_placements_are_evaluated_only_for_the_requested_space(absolute, monkeypatch):
    doc = table(2, "bounds_in_parent", "frame")
    atom, other = doc.get(1), doc.get(11)
    outer = doc.pages[0].geometry.page_space
    atom.geometry.translate(2, 3)
    seen = watch_controls(monkeypatch)
    assert atom.geometry.position == Point2D(12, 13)
    assert seen == [atom]
    if absolute:
        assert atom.geometry.absolute_position == Point2D(133, 55)
    else:
        assert atom.geometry.position_in(outer) == Point2D(133, 55)
    assert len(seen) == 3 and set(seen) == {atom, doc.get(4), doc.get(9)}
    assert doc.layout_pending
    assert doc.geometry(atom, other).position == Point2D(178, 44)
    assert len(seen) == 5 and set(seen[3:]) == {other, doc.get(10)}
    assert not doc.layout_pending


def test_cross_cell_target_uses_the_shared_origin_at_its_own_revision():
    doc = table(2, "bounds_in_parent", "frame")
    atom, other = doc.get(1), doc.get(11)
    atom.geometry.translate(2, 3)
    doc.geometry(atom, other).position = (200, 100)
    doc.get(4).bounds_in_parent = (118, 45, 218, 145)
    assert atom.position == Point2D(34, 69)
    assert atom.geometry.absolute_position == Point2D(163, 121)
    assert doc.geometry(atom, other).position == Point2D(204, 105)
    reopened = CDXMLDocument.from_string(doc.to_string())
    assert reopened.geometry(reopened.get(1), reopened.get(11)).position == Point2D(204, 105)
    assert reopened.to_svg(strict=True) == doc.to_svg(strict=True)


@pytest.mark.parametrize("fixed", [False, True])
def test_relative_target_in_a_cell_measures_an_unset_parent_origin_in_order(fixed):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><table><page BoundsInParent="10 15 110 115"><fragment id="6">'
        '<n id="1" p="10 10"/><n id="2" p="30 30"/><b B="1" E="2"/>'
        "</fragment></page></table></page></CDXML>"
    )
    if fixed:
        doc.get(6).geometry.set_local_origin((15, 18))
    doc.get(2).geometry.translate(27, 22)
    atom = doc.get(1)
    atom.geometry.relative_position = (9, 12)
    assert atom.position == (Point2D(24, 30) if fixed else Point2D(42.5, 43))
    if fixed:
        assert doc.layout_pending
    doc.clear_geometry_cache()
    assert atom.geometry.relative_position == Point2D(9, 12)
    expected = Point2D(34, 45) if fixed else Point2D(52.5, 58)
    assert atom.geometry.absolute_position == expected
    reopened = CDXMLDocument.from_string(doc.to_string())
    assert reopened.get(1).geometry.absolute_position == expected
    assert reopened.to_svg(strict=True) == doc.to_svg(strict=True)
