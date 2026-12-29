"""Shared styles, line starts and label attachments under typed edits."""

from __future__ import annotations

from cdxml_om import (
    BondOrder,
    BoundingBox,
    CDXMLDocument,
    Fragment,
    Justification,
    Node,
    Point2D,
    Text,
)
from cdxml_om.layout import measure_fragment, measure_text


def test_independent_measurement_of_a_new_drawing_has_no_side_effects() -> None:
    doc = CDXMLDocument.new()
    page = doc.pages.create()
    fragment = page.fragments.create()
    a = fragment.nodes.create(position=(0, 0))
    b = fragment.nodes.create(position=(20, 0))
    fragment.bonds.create(begin=a, end=b, order=BondOrder.DOUBLE)
    text = page.texts.create(position=(0, 35))
    text.runs.create(content="Molecule", size=11)
    original = doc.to_string()
    assert measure_fragment(fragment) == BoundingBox(0, -2.1, 20, 2.1)
    assert measure_text(text) == BoundingBox(0, 25.15, 44.02, 37.7)
    assert doc.to_string() == original
    b.position = (30, 0)
    assert measure_fragment(fragment) == BoundingBox(0, -3, 30, 3)
    assert fragment.bounding_box is None
    fragment.bounding_box = measure_fragment(fragment)
    text.bounding_box = measure_text(text)
    b.position = (40, 0)
    assert fragment.bounding_box == BoundingBox(0, -3.9, 40, 3.9)
    old = text.bounding_box
    text.runs[0].content += "s"
    assert text.bounding_box == measure_text(text)
    assert text.bounding_box.right > old.right


def test_reflow_follows_baseline_alignment_rotation_and_explicit_line_height() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML CaptionSize="11" BoundingBox="0 -9.85 28.13 2.70"><page>'
        '<t p="0 0" BoundingBox="0 -9.85 28.13 2.70" LineHeight="15"><s>Alpha</s></t>'
        "</page></CDXML>"
    )
    text = doc.texts[0]
    text.position = (30, 25)
    assert text.bounding_box == doc.root.bounding_box == BoundingBox(30, 15.15, 58.13, 27.7)
    text.justification = Justification.RIGHT
    assert text.bounding_box == doc.root.bounding_box == BoundingBox(1.87, 15.15, 30, 27.7)
    text.rotation_angle = -90 * 65536
    assert text.bounding_box == doc.root.bounding_box == BoundingBox(20.15, 25, 32.7, 53.13)
    text.rotation_angle = None
    text.runs[0].content += "\nX"
    assert text.bounding_box == doc.root.bounding_box == BoundingBox(1.87, 15.15, 30, 42.7)
    run = text.runs.create(content="Y")
    assert text.bounding_box == doc.root.bounding_box == BoundingBox(1.87, 15.15, 30, 42.7)
    run.size = 35
    assert doc.root.bounding_box.left < 1.87
    assert doc.root.bounding_box == text.bounding_box
    text.runs.remove(run)
    assert text.bounding_box == doc.root.bounding_box == BoundingBox(1.87, 15.15, 30, 42.7)


def test_formula_context_survives_soft_wraps_but_resets_at_hard_breaks() -> None:
    doc = CDXMLDocument.new()
    text = doc.pages.create().texts.create(position=(50, 50))
    text.runs.create(content="Hi", size=12)
    last = text.runs.create(content="2O", size=12, face=96)
    text.justification = Justification.CENTER
    text.line_starts = (0, 2)
    wrapped = text.bounding_box
    assert wrapped.left < 50 < wrapped.right
    assert wrapped == measure_text(text)
    text.line_starts = None
    assert text.bounding_box.bottom < wrapped.bottom
    assert text.bounding_box.left < wrapped.left
    last.content = "\n2O"
    # After a soft wrap ChemDraw still lowers the count in Hi2O. A hard
    # break starts a new term and leaves its leading coefficient full-size.
    hard = text.bounding_box
    assert hard.left < wrapped.left and hard.bottom < wrapped.bottom
    assert hard == measure_text(text)
    last.face = 0
    assert text.bounding_box == hard
    last.content = "2O"
    text.line_starts = (0, 2)
    assert text.bounding_box == hard


def test_node_and_bond_callouts_obey_their_tracking_modes() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment id="1">'
        '<n id="2" p="0 0">'
        '<objecttag Name="moving"><t p="-2 -8"><s>A</s></t></objecttag>'
        '<objecttag Name="manual" Tracking="no"><t p="-2 8"><s>B</s></t></objecttag>'
        '</n><n id="3" p="20 0"/><b id="4" B="2" E="3">'
        '<objecttag Name="query"><t p="9 7" BoundingBox="9 2 11 8"><s>C</s></t></objecttag>'
        '<objecttag Name="manual" PositioningType="absolute"><t p="12 -5"><s>D</s></t></objecttag>'
        "</b></fragment></page></CDXML>"
    )
    doc.find(Node)[0].position = (-6, 0)
    moved, locked, query, absolute = doc.find(Text)
    assert moved.position == Point2D(-8, -8)
    assert locked.position == Point2D(-2, 8)
    assert query.position == Point2D(6, 7)
    assert query.bounding_box == BoundingBox(6, 2, 8, 8)
    assert absolute.position == Point2D(12, -5)


def test_other_fragments_and_manually_offset_labels_are_not_recentred() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment id="1"><n id="2" p="20 20" Element="8">'
        '<t p="14 23.9" BoundingBox="14 15 22 24"><s size="10" face="96">O</s></t>'
        '</n></fragment><fragment id="3"><n id="4" p="20 50" NeedsClean="yes" Element="8">'
        '<t p="14 53.9" BoundingBox="14 45 22 54"><s size="10" face="96">O</s></t>'
        "</n></fragment></page></CDXML>"
    )
    first, second = doc.find(Fragment)
    before = second.nodes[0].texts[0].bounding_box
    first.nodes[0].position = (47, 7)
    assert first.nodes[0].texts[0].position == Point2D(41, 10.9)
    assert second.nodes[0].texts[0].bounding_box == before


def test_inherited_styles_reflow_only_their_consumers() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML LineWidth="1" CaptionSize="11" BoundingBox="0 -0.5 28.13 32.7">'
        '<page><fragment BoundingBox="0 -0.5 20 0.5">'
        '<n id="1" p="0 0"/><n id="2" p="20 0"/><b id="3" B="1" E="2"/></fragment>'
        '<t p="0 30" BoundingBox="0 20.15 28.13 32.7"><s>Alpha</s></t>'
        '<t p="1 12" BoundingBox="1 1 17 15"><s size="10">X</s></t>'
        "</page></CDXML>"
    )
    inherited, custom = doc.texts
    doc.root.caption_size = 14.0
    assert inherited.bounding_box == BoundingBox(0, 17.45, 35.81, 33.45)
    assert doc.root.bounding_box == BoundingBox(0, -0.5, 35.81, 33.45)
    assert custom.bounding_box == BoundingBox(1, 1, 17, 15)
    doc.root.line_width = 2.0
    assert doc.root.bounding_box == BoundingBox(0, -1, 35.81, 33.45)
    assert doc.find(Fragment)[0].bounding_box == BoundingBox(0, -1, 20, 1)
    doc.root.caption_size = 11.0
    doc.root.line_width = 1.0
    assert doc.root.bounding_box == BoundingBox(0, -0.5, 28.13, 32.7)


def test_unboxed_text_still_constrains_existing_outer_frames() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML CaptionSize="11" BoundingBox="0 -9.85 28.13 2.70"><page>'
        '<group BoundingBox="0 -9.85 28.13 2.70"><t p="0 0"><s>Alpha</s></t></group>'
        "</page></CDXML>"
    )
    text, group = doc.texts[0], doc.pages[0].groups[0]
    text.position = (35, 40)
    assert doc.root.bounding_box == group.bounding_box == BoundingBox(35, 30.15, 63.13, 42.7)
    doc.root.caption_size = 18
    assert doc.root.bounding_box == group.bounding_box == BoundingBox(35, 23.9, 81.04, 44.4)
    assert text.bounding_box is None


def test_font_resource_rename_preserves_override_and_resource_identity() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML CaptionFont="3" CaptionSize="11">'
        '<fonttable><font id="3" name="Arial"/><font id="4" name="Arial"/></fonttable>'
        '<page><t p="0 0" BoundingBox="0 -9.85 28.13 2.70"><s>Alpha</s></t>'
        '<t p="30 0" BoundingBox="30 -9.85 58.13 2.70"><s font="4">Alpha</s></t>'
        "</page></CDXML>"
    )
    inherited, custom = doc.texts
    font = doc.fonts[0]
    font.name = "Times New Roman"
    assert doc.root.caption_font_resource is font
    assert inherited.bounding_box == BoundingBox(0, -9.85, 26.88, 2.95)
    assert custom.bounding_box == BoundingBox(30, -9.85, 58.13, 2.7)


def test_replacing_a_bond_reference_repositions_its_tag() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment id="1"><n id="2" p="0 0"/><n id="3" p="20 0"/>'
        '<n id="4" p="40 0"/><b id="5" B="2" E="3"><objecttag Name="query">'
        '<t p="9 7" BoundingBox="9 2 11 8"><s>Q</s></t></objecttag></b>'
        "</fragment></page></CDXML>"
    )
    frag = doc.find(Fragment)[0]
    bond = frag.bonds[0]
    bond.end = frag.nodes[2]
    assert doc.texts[0].position == Point2D(19, 7)
    assert not doc.references_to(frag.nodes[1])
    bond.end = frag.nodes[1]
    assert doc.texts[0].position == Point2D(9, 7)
    assert not doc.references_to(frag.nodes[2])
