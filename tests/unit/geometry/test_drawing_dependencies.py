"""An axis-aligned frame and a pair of directed handles need different motion rules."""

from unittest.mock import patch

import pytest
from tests.unit.geometry.test_control_dependencies import track
from tests.unit.geometry.test_origin_dependencies import SCENE
from tests.unit.geometry.test_sparse_geometry import molecules

from cdxml_om import BoundingBox, CDXMLDocument, Point2D
from cdxml_om.core.editing.sources import SourceIndex
from cdxml_om.geometry.operations import Composition
from cdxml_om.geometry.operations.local import LocalControl

SAMPLES = {
    "arrow": '<arrow id="9" Head3D="80 40 2" Tail3D="40 40 3"/>',
    "line": '<graphic id="9" GraphicType="Line" BoundingBox="80 40 40 40"/>',
    "arc": '<graphic id="9" GraphicType="Arc" AngularSize="90" BoundingBox="80 40 40 40"/>',
    "curve": '<curve id="9" CurvePoints="5 18 10 10 15 12 40 30 45 45 50 60"/>',
    "spatial-curve": (
        '<curve id="9" CurvePoints3D="5 18 1 10 10 1 15 12 1 40 30 1 45 45 1 50 60 1"/>'
    ),
    "rectangle": '<graphic id="9" GraphicType="Rectangle" BoundingBox="80 80 40 40"/>',
    "framed-arrow": (
        '<arrow id="9" Head3D="80 40 2" Tail3D="40 40 3" BoundingBox="40 39.7 80 40.3"/>'
    ),
    "framed-line": (
        '<graphic id="9" GraphicType="Line" Head3D="80 40 2" Tail3D="40 40 3" '
        'BoundingBox="40 39.7 80 40.3"/>'
    ),
    "framed-curve": (
        '<curve id="9" BoundingBox="7 8 50 56" CurvePoints="5 18 10 10 15 12 40 30 45 45 50 60"/>'
    ),
}


def drawing(name):
    return CDXMLDocument.from_string(
        f'<CDXML><page><group id="10">{molecules(8)}{SAMPLES[name]}</group></page></CDXML>'
    )


def edit_part(shape, name):
    if "curve" in name:
        shape.geometry.points = [(p.x + 10, p.y - 4) for p in shape.geometry.points]
    elif name == "rectangle":
        shape.geometry.translate(3, 2)
    else:
        shape.geometry.head = (90, 18)


def probe(shape, name):
    if "curve" in name:
        return shape.geometry.points
    if name == "rectangle":
        return shape.geometry.position
    return shape.geometry.head


def sample(monkeypatch, name, operation, prior, *, warm=False, count=False):
    doc = drawing(name)
    part, group = doc.get(9), doc.get(10)
    if warm:
        doc.to_svg(strict=True)
    if "child" in prior:
        edit_part(part, name)
    if "parent" in prior:
        group.geometry.translate(3, 2)
    if prior:
        doc.to_string()

    with monkeypatch.context() as hooks:
        calls = track(hooks, (Composition, "visit"), (LocalControl, "project"))
        if operation == "scale":
            group.geometry.scale(1.5, origin=(1, 4))
        elif operation == "drag":
            group.geometry.translate(12, 4)
        else:
            group.geometry.rotate(operation, origin=(1, 4))
        point = doc.get(1).position
        independent = name in {"arrow", "line", "arc", "curve", "spatial-curve"}
        if count and independent:
            assert calls == {LocalControl: 1}
        calls.clear()
        handle = probe(part, name)
        if count and independent:
            assert calls == {LocalControl: 1}

    xml, svg = doc.to_string(), doc.to_svg(strict=True)
    doc.clear_geometry_cache()
    assert xml == doc.to_string()
    assert svg == doc.to_svg(strict=True) == CDXMLDocument.from_string(xml).to_svg(strict=True)
    return xml, svg, point, handle


@pytest.mark.parametrize("name", SAMPLES)
@pytest.mark.parametrize("operation", ["drag", "scale", 90, 33])
@pytest.mark.parametrize("prior", ["", "child", "parent", "child parent"])
def test_inherited_shapes_agree_with_component_measurements(monkeypatch, name, operation, prior):
    expected = sample(monkeypatch, name, operation, prior, count=True)
    assert expected == sample(monkeypatch, name, operation, prior, warm=True)
    with patch.object(SourceIndex, "uniform", return_value=False):
        assert expected == sample(monkeypatch, name, operation, prior)


def snapshot(doc):
    saved = doc.to_string(), doc.to_svg(strict=True)
    doc.clear_geometry_cache()
    assert (doc.to_string(), doc.to_svg(strict=True)) == saved
    return saved


@pytest.mark.parametrize("outer", [False, True])
@pytest.mark.parametrize("inner", [False, True])
@pytest.mark.parametrize("label", [False, True])
def test_fractional_drags_preserve_frame_edges_and_upright_labels(outer, inner, label):
    source = SCENE
    if outer:
        source = source.replace('id="14">', 'id="14" BoundingBox="0 0 250 110">')
    if inner:
        source = source.replace('id="11">', 'id="11" BoundingBox="-20 -10 100 110">')
    if label:
        source = source.replace(
            '<n id="3" p="10 60"/>',
            '<n id="3" p="10 60" Element="8">'
            '<t id="19" p="7.3 63" BoundingBox="7 55 13 65"><s>O</s></t></n>',
        )

    def draw():
        doc = CDXMLDocument.from_string(source)
        host = doc.get(14)
        dx, dy = 1.34567890123, -2.23456789016
        host.geometry.translate(dx, dy)
        doc.get(1).geometry.translate(12, 6)
        host.geometry.translate(dx, dy)
        if outer:
            assert host.bounding_box == BoundingBox(2 * dx, 2 * dy, 250 + 2 * dx, 110 + 2 * dy)
        if inner:
            assert doc.get(11).bounding_box == BoundingBox(
                -20 + 2 * dx, -10 + 2 * dy, 100 + 2 * dx, 110 + 2 * dy
            )
        if label:
            text = doc.get(19)
            assert text.position == Point2D(7.3 + 2 * dx, 63 + 2 * dy)
            assert text.bounding_box == BoundingBox(
                7 + 2 * dx, 55 + 2 * dy, 13 + 2 * dx, 65 + 2 * dy
            )
        return snapshot(doc)

    expected = draw()
    with patch.object(SourceIndex, "uniform", return_value=False):
        assert draw() == expected


@pytest.mark.parametrize("nested", [True, False])
def test_an_expanded_motion_projects_the_same_local_controls_as_inheritance(nested):
    def draw():
        source = SCENE.replace('p="10 20"', 'p="10 20" xyz="10.1 20.2 3"')
        if nested:
            source = source.replace('id="11">', 'id="11" BoundingBox="-20 -10 100 110">')
        doc = CDXMLDocument.from_string(source)
        host, a, b = doc.get(14), doc.get(1), doc.get(2)
        if nested:
            # The inner turn needs the original control in its pre-translation axes.
            host.geometry.translate(23, 7)
            a.position = (72, 15)
            doc.get(13).geometry.rotate(12, origin=(0, 0))
        else:
            host.geometry.rotate(33, origin=(11.5, 31.75))
            doc.geometry(a, b).relative_position = (15, 11)
            at_rest = b.position
            host.geometry.translate(-23, -7)
            a.position = (72, 15)
            host.geometry.translate(23, 7)
            assert b.position == at_rest
        return snapshot(doc)

    expected = draw()
    with patch.object(SourceIndex, "uniform", return_value=False):
        assert draw() == expected
