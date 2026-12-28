"""Re-showing a real S31 dashed bond must update both the old and new contacts."""

from xml.etree import ElementTree

from tests.paths import FIXTURES

from cdxml_om import CDXMLDocument, Point2D

SOURCE = FIXTURES / "literature/feng-2026/FigS31.cdxml"
IDS = (81930, 85948, 85952)
ORIGINAL = {81930: (), 85948: (85952,), 85952: (85948,)}
FINAL = {81930: (85948,), 85948: (81930,), 85952: ()}


def _links(doc):
    return {key: tuple(other.id for other in doc.get(key).crossing_bonds) for key in IDS}


def _crosses(doc, key):
    """Strict segment intersection, independent of the package geometry code."""

    def orient(a, b, c):
        return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)

    first, second = doc.get(85948), doc.get(key)
    a, b = first.begin.position, first.end.position
    c, d = second.begin.position, second.end.position
    return orient(a, b, c) * orient(a, b, d) < 0 and orient(c, d, a) * orient(c, d, b) < 0


def _variant(hide):
    doc = CDXMLDocument.from_file(SOURCE)
    assert not doc.validate().errors and _links(doc) == ORIGINAL
    assert _crosses(doc, 85952) and not _crosses(doc, 81930)
    if hide:
        doc.get(85948).visible = False
    doc.get(81815).geometry.translate(-20, 0)
    doc.get(85948).visible = True
    xml = doc.to_string()
    assert not doc.validate().errors
    assert doc.get(81815).position == Point2D(660, 551.59)
    assert not _crosses(doc, 85952) and _crosses(doc, 81930)
    svg = doc.to_svg(strict=True)
    links = _links(doc)
    reopened = CDXMLDocument.from_string(xml)
    assert _links(reopened) == links
    assert reopened.to_svg(strict=True) == svg
    tree = ElementTree.fromstring(xml)
    assert tree.find(".//b[@id='85948']").get("Visible") == "yes"
    for key in IDS:
        tree.find(f".//b[@id='{key}']").attrib.pop("CrossingBonds", None)
    return ElementTree.tostring(tree), links, svg


def test_s31_shown_bond_replaces_the_prior_crossing_like_a_visible_move():
    normal, baseline, visible_svg = _variant(False)
    restored, links, restored_svg = _variant(True)
    assert normal == restored
    assert baseline == FINAL
    assert links == FINAL
    assert restored_svg == visible_svg
