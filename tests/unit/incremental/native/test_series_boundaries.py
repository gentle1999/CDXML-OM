"""Only a complete control chain may hide an intermediate native edit."""

import pytest
from tests.unit.geometry.test_control_dependencies import track
from tests.unit.integrity.native.test_follow_geometry import _chain

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.engine import Solver


def _drawing():
    return CDXMLDocument.from_string(
        '<CDXML><page><group id="20"><fragment>'
        '<n id="1" p="10 30"><t id="9" p="7 34"><s>N</s></t></n>'
        '<n id="2" p="30 30"/><n id="3" p="50 30"/><n id="4" p="70 30"/>'
        '<b id="5" B="1" E="2"/><b id="6" B="2" E="3"/><b id="7" B="3" E="4"/>'
        '</fragment></group><arrow id="21" Head3D="74 42 2" Tail3D="34 55 3" '
        'BoundingBox="0 0 105 80"/></page></CDXML>'
    )


def _snapshot(doc):
    xml, svg = doc.to_string(), doc.to_svg(strict=True)
    assert CDXMLDocument.from_string(xml).to_svg(strict=True) == svg
    doc.clear_geometry_cache()
    assert (xml, svg) == (doc.to_string(), doc.to_svg(strict=True))
    return xml, svg


@pytest.mark.parametrize("field", [True, False])
@pytest.mark.parametrize("warm", [True, False])
def test_distant_pen_in_the_same_component_invalidates_its_own_stroke(field, warm, monkeypatch):
    def edit(doc, flush):
        a = doc.get(1)
        for i in range(4):
            if field:
                a.position = (23, 36 + i)
            else:
                a.geometry.position = (23, 36 + i)
            if flush:
                doc.flush()
            doc.get(7).line_width = 1 + i / 2
            if flush:
                doc.flush()

    actual, expected = _drawing(), _drawing()
    edit(expected, True)
    if warm:
        actual.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"), (Network, "__init__"))
        edit(actual, False)
        actual.flush()
        assert calls[Solver] == 1
        assert calls[Network] == (1 if warm else 2)
    actual_xml, actual_svg = _snapshot(actual)
    assert 'stroke-width="2.5"' in actual_svg
    assert (actual_xml, actual_svg) == _snapshot(expected)


@pytest.mark.parametrize("barrier", ["rotation", "resize", "annotation", "depth", "frame"])
def test_ordered_barriers_match_each_individual_publication(barrier):
    def edit(doc, step):
        item = doc.get(1)
        shaft = doc.get(21)

        def flush():
            if step:
                doc.flush()

        if barrier == "depth":
            shaft.head_3d = (84, 39, 31)
            flush()
            shaft.geometry.head = (63, 22)
            flush()
            assert shaft.head_3d.z == 31
        elif barrier == "frame":
            # A saved shaft frame follows the ink of each pen revision.
            shaft.bold_width = 1
            flush()
            shaft.line_width = 79
            flush()
            shaft.bold_width = 2
            flush()
        else:
            item.geometry.position = (21, 28)
            flush()
            if barrier == "rotation":
                doc.get(20).geometry.rotate(30)
            elif barrier == "resize":
                doc.get(5).geometry.scale(1.25, origin=(20, 27))
            else:
                doc.get(9).position = (28, 42)
            flush()
            item.geometry.position = (11, 41)
        return _snapshot(doc)

    assert edit(_drawing(), False) == edit(_drawing(), True)


@pytest.mark.parametrize("stage", [False, True])
@pytest.mark.parametrize("failure", [KeyboardInterrupt, RuntimeError])
def test_rejected_joint_projection_undoes_the_whole_chain_and_only_that_chain(
    stage, failure, monkeypatch
):
    doc, expected = _drawing(), _drawing()
    doc.to_svg(strict=True)
    for i in range(10):
        doc.get(1).geometry.position = (11, i + 20)
        doc.get(2).geometry.position = (27, i + 30)
    if stage:
        assert doc.get(1).position == Point2D(11, 29)
        assert doc.layout_pending
    doc.get(21).geometry.head = (93, 25)
    expected.get(21).geometry.head = (93, 25)
    publish = Solver._publish

    def reject(*args, **kwargs):
        publish(*args, **kwargs)
        raise failure

    with monkeypatch.context() as hooks:
        hooks.setattr(Solver, "_publish", reject)
        with pytest.raises(KeyboardInterrupt if failure is KeyboardInterrupt else MutationError):
            doc.flush()
    assert doc.layout_pending
    assert doc.get(1).position == Point2D(10, 30)
    assert doc.get(2).position == Point2D(30, 30)
    assert _snapshot(doc) == _snapshot(expected)


@pytest.mark.parametrize(
    "start,old,new,rebind",
    [
        (("head", 43, 58), ("tip", 26, 43), ("tip", 25, 44), "driver"),
        (("head", 39, 62), ("xyz", 21, 26), ("tip", 22, 47), "driver"),
        (("other", 19.75, 37.25), ("field", 13.5, 39.1), ("point", 15.75, 41.25), "driver"),
        (("head", 39, 62), ("field", 16.5, 36.1), ("tip", 20, 49), "keyword"),
        (("head", 40, 61), ("xyz", 16, 26), ("tip", 19, 50), "driver"),
        (("head", 39, 62), ("field", 18.5, 34.1), ("tip", 16, 53), "driver"),
        (("head", 40, 61), ("tip", 18, 51), ("point", 13.75, 43.25), "keyword"),
    ],
)
def test_rebinding_a_follow_edge_keeps_the_overlapping_writer_in_order(start, old, new, rebind):
    # The first and last operations each touch only one molecular component.
    # The middle one also moves its old chain of attached graphics and text.
    source = _chain().to_cdxml()

    def edit(step):
        doc = CDXMLDocument.from_string(source)

        def command(item):
            action, x, y = item
            if action == "head":
                doc.get(5).geometry.head = (x, y)
            elif action == "tip":
                doc.get(5).geometry.tail = (x, y)
            elif action == "xyz":
                doc.get(3).xyz = (x, y, 7)
            elif action == "field":
                doc.get(3).position = (x, y)
            else:
                doc.get(4 if action == "other" else 3).geometry.position = (x, y)
            if step:
                doc.flush()

        command(start)
        command(old)
        link = doc.get(6).annotations[0]
        if rebind == "driver":
            link.content = "4"
        else:
            link.keyword = "vendor"
        if step:
            doc.flush()
        command(new)
        result = _snapshot(doc)
        assert doc.get(3).position == Point2D(*new[1:])
        return result

    assert edit(False) == edit(True)
