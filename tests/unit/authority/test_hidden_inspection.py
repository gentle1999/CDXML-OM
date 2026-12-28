"""A read-only inspection must never require a hidden atom's visible graph vertex."""

import pytest

from cdxml_om import CDXMLDocument, Point2D


def scene(mode):
    flag = {"present": "", "hidden": ' Visible="no"', "replaced": ' SupersededBy="7"'}[mode]
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><fragment><n id="1" p="10 10" Element="8"{flag}>'
        '<t p="7 13"><s size="10">O</s></t></n></fragment>'
        '<arrow id="7" Head3D="10 50 0" Tail3D="45 50 0"/></page></CDXML>'
    )
    assert not doc.validate().issues
    return doc


@pytest.mark.parametrize("mode", ["present", "hidden", "replaced"])
@pytest.mark.parametrize("loading", ["attribute", "live"])
def test_hidden_geometry_selection(mode, loading):
    doc = scene(mode if loading == "attribute" else "present")
    atom, arrow = doc.get(1), doc.get(7)
    if loading == "live":
        doc.to_svg(strict=True)
        if mode == "hidden":
            atom.visible = False
        if mode == "replaced":
            atom.superseded_by = arrow
    before = doc.to_string(), doc.to_svg(strict=True)
    assert atom.geometry.position == Point2D(10, 10)
    local = atom.geometry.bounds
    assert atom.geometry.absolute_bounds == local
    selection = doc.geometry(atom, arrow)
    assert selection.bounds is not None
    assert selection.position is not None
    doc.clear_geometry_cache()
    assert before == (doc.to_string(), doc.to_svg(strict=True))
    assert not doc.validate().issues


@pytest.mark.parametrize("mode", ["present", "hidden", "replaced"])
def test_implicit_pivot_of_mixed_selection(mode):
    doc = scene(mode)
    selected = doc.geometry(doc.get(1), doc.get(7))
    selected.rotate(30)
    xml = doc.to_string()
    assert not doc.validate().issues
    assert CDXMLDocument.from_string(xml).to_svg(strict=True) == doc.to_svg(strict=True)
