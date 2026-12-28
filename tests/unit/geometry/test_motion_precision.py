"""Fusing drags must preserve the exact typed inputs across observation boundaries."""

import pytest
from tests.unit.geometry.test_control_dependencies import track
from tests.unit.geometry.test_selection_constraints import check_save

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.layout.logical import LogicalGeometry


def document(target, kind):
    position = "11.1234567891 20"
    extra = ""
    if kind == "dual":
        extra = f' xyz="{position} 9"'
        position = "11 20"
    label = (
        '<t p="7.1234567891 23.9" BoundingBox="7.1234567891 16 15.1234567891 25">'
        '<s size="10" face="96">O</s></t>'
        if kind == "label"
        else ""
    )
    contents = (
        f'<fragment id="2"><n id="1" p="{position}" Element="8" NeedsClean="yes"{extra}>'
        f"{label}</n></fragment>"
    )
    if target == "group":
        contents = f'<group id="3">{contents}</group>'
    doc = CDXMLDocument.from_string(f"<CDXML><page>{contents}</page></CDXML>")
    return doc, doc.get({"atom": 1, "fragment": 2, "group": 3}[target])


@pytest.mark.parametrize("target", ["atom", "fragment", "group"])
@pytest.mark.parametrize("kind", ["plain", "label", "dual"])
def test_a_prior_pose_or_a_second_control_retains_each_rounding_step(target, kind):
    def edit(observe):
        doc, owner = document(target, kind)
        if target != "atom":
            owner.geometry.translate(11.1234567891, 0)
            doc.to_svg(strict=True)
        owner.geometry.translate(0.33333333, 0)
        if observe:
            doc.to_string()
        owner.geometry.translate(1e-8, 0)
        doc.clear_geometry_cache()
        atom = doc.get(1)
        check_save(doc)
        return atom.position, atom.xyz, doc.to_string(), doc.to_svg(strict=True)

    assert edit(False) == edit(True)


@pytest.mark.parametrize("target", ["atom", "fragment", "group"])
def test_exact_drags_of_an_independent_point_or_a_closed_scope_still_combine(monkeypatch, target):
    doc, owner = document(target, "plain")
    doc.get(1).position = (10, 20)
    doc.to_string()
    with monkeypatch.context() as hooks:
        calls = track(hooks, (LogicalGeometry, "apply"))
        for _ in range(12):
            owner.geometry.translate(1, 2)
        assert doc.get(1).position == Point2D(22, 44)
        assert calls[LogicalGeometry] == 1
    check_save(doc)


def test_an_absolute_point_in_tiny_inherited_axes_must_check_each_inverse():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="10 20"/><n id="2" p="25 30"/>'
        '<b B="1" E="2"/></fragment></page></CDXML>'
    )
    atom = doc.get(1)
    doc.pages[0].geometry.scale(1e-200, origin=(0, 0))
    before = doc.to_string()
    # Both the point and its square are finite. Transforming this input back
    # to the parent's original axes still overflows.
    atom.position = (1e150, 20)
    atom.position = (15, 30)
    with pytest.raises(MutationError, match="finite"):
        doc.to_string()
    assert doc.to_string() == before
    atom.position = (15, 30)
    check_save(doc)
