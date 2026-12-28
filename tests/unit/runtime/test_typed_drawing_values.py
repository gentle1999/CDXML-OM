"""Application-facing values, their original XML spellings and numeric edits."""

from __future__ import annotations

import math

import pytest

from cdxml_om import (
    Arrow,
    ArrowheadType,
    Bond,
    CDXMLDocument,
    CodecError,
    Curve,
    EnhancedStereoGroup,
    Graphic,
    LineHeightMode,
    LineType,
    MutationError,
    Node,
    OvalStyle,
    RectangleStyle,
    Spectrum,
    TagType,
    TextRun,
)


def test_numbers_and_binary_inputs_are_decoded_lazily_without_normalizing_the_source() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML MacPrintInfo="00Af 80" RxnAutonumberConditions="No" ResidueWrapCount="0040" '
        'ResidueBlockCount="010" '
        'RxnAutonumberStart="002" ChemPropMolWt="Mass: "><page bgalpha=".0">'
        '<fragment><n id="0007" AtomID="0017" ExternalConnectionNum="01"/></fragment>'
        '<arrow ArrowheadWidth="0375.00" ArrowheadCenterSize="1.313e3" FadePercent="0" '
        'ArrowShaftSpacing="0300" ArrowEquilibriumRatio="50.25" alpha=".375" Unknown="0001"/>'
        '<embeddedobject PNG="00aa BBff"/></page></CDXML>'
    )
    original = doc.to_string()
    root = doc.root
    page = doc.pages[0]
    arrow = page.arrows[0]
    node = doc.get(Node, 7)
    assert node is not None
    assert (node.id, node.id_text, node.atom_id, node.external_connection_num) == (7, "0007", 17, 1)
    assert root.rxn_autonumber_conditions is False
    assert (root.rxn_autonumber_start, root.residue_wrap_count) == (2, 40)
    assert root.residue_block_count == 10
    assert root.chem_prop_mol_wt == "Mass: "
    assert root.mac_print_info == bytes([0, 175, 128])
    assert page.embedded_objects[0].png == bytes([0, 170, 187, 255])
    assert page.bgalpha == 0.0 and arrow.alpha == 0.375
    assert arrow.arrowhead_width == 375.0 and type(arrow.arrowhead_width) is float
    assert (arrow.arrowhead_center_size, arrow.arrow_shaft_spacing) == (1313.0, 300.0)
    assert (arrow.arrow_equilibrium_ratio, arrow.fade_percent) == (50.25, 0.0)
    assert doc.to_string() == original
    arrow.arrow_shaft_spacing = 175.5
    node.atom_id = 18
    page.embedded_objects[0].png = bytes([0, 255, 10])
    serialized = doc.to_string()
    for token in ('id="0007"', 'Unknown="0001"', 'ArrowheadWidth="0375.00"', 'PNG="00FF0A"'):
        assert token in serialized
    other = CDXMLDocument.from_string(serialized)
    assert other.pages[0].arrows[0].arrow_shaft_spacing == 175.5
    assert other.pages[0].embedded_objects[0].png == bytes([0, 255, 10])
    assert other.pages[0].fragments[0].nodes[0].atom_id == 18
    assert other.get(Node, 7) is not None


def test_is_explicit_distinguishes_zero_and_defaults_without_resolving_references() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" AtomID="0"/><b B="1" E="999"/></fragment>'
        '<t><s/></t><curve ArrowHeadType="Solid"/></page></CDXML>'
    )
    page = doc.pages[0]
    fragment = page.fragments[0]
    node = fragment.nodes[0]
    assert node.is_explicit(Node.atom_id) and node.atom_id == 0
    assert not node.is_explicit(Node.element) and node.element == 6
    node.element = 6
    assert node.is_explicit(Node.element)
    node.element = None
    assert not node.is_explicit(Node.element)
    assert fragment.bonds[0].is_explicit(Bond.end)
    with pytest.raises(MutationError, match="does not belong"):
        node.is_explicit(Bond.begin)
    run = page.texts[0].runs[0]
    assert not run.is_explicit(TextRun.content)
    run.content = " "
    assert run.is_explicit(TextRun.content)
    curve = page.curves[0]
    assert curve.is_explicit(Curve.arrowhead_type)
    assert curve.arrowhead_type is ArrowheadType.SOLID
    curve.arrowhead_type = None
    assert not curve.is_explicit(Curve.arrowhead_type)


def test_presence_reports_conflicting_attribute_spellings() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><curve ArrowheadType="Hollow" ArrowHeadType="Solid"/></page></CDXML>'
    )
    with pytest.raises(CodecError, match="conflicting XML spellings"):
        doc.pages[0].curves[0].is_explicit(Curve.arrowhead_type)


def test_typed_creation_and_invalid_edits_are_atomic() -> None:
    doc = CDXMLDocument.new()
    page = doc.pages.create(alpha=0.0)
    arrow = page.arrows.create(arrowhead_width=250, arrow_shaft_spacing=300.25)
    assert arrow.arrowhead_width == 250.0
    image = page.embedded_objects.create(png=b"\x00\xff")
    assert image.png == b"\x00\xff"
    before = doc.to_string()
    for obj, field, bad in (
        (arrow, "arrowhead_width", "250"),
        (arrow, "arrow_shaft_spacing", True),
        (arrow, "arrow_equilibrium_ratio", math.inf),
        (image, "png", "00FF"),
        (doc.root, "mac_print_info", bytearray([255])),
        (doc.root, "rxn_autonumber_conditions", 0),
        (doc.root, "residue_wrap_count", 2.5),
        (doc.root, "residue_block_count", 2.5),
        (page, "alpha", math.nan),
    ):
        with pytest.raises(MutationError):
            setattr(obj, field, bad)
        assert doc.to_string() == before
    with pytest.raises(MutationError):
        page.arrows.create_many([{"arrowhead_width": 1}, {"arrowhead_width": math.inf}])
    assert doc.to_string() == before
    arrow.arrowhead_width = None
    assert not arrow.is_explicit(Arrow.arrowhead_width)


def test_malformed_values_are_preserved_for_diagnostics_and_can_be_repaired() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><arrow ArrowheadWidth="na"/><embeddedobject PNG="f"/></page></CDXML>'
    )
    before = doc.to_string()
    page = doc.pages[0]
    with pytest.raises(CodecError) as width:
        _ = page.arrows[0].arrowhead_width
    assert width.value.raw_value == "na"
    with pytest.raises(CodecError) as png:
        _ = page.embedded_objects[0].png
    assert png.value.raw_value == "f"
    assert not doc.validate().is_valid
    assert doc.to_string() == before
    page.arrows[0].arrowhead_width = 0.35
    page.embedded_objects[0].png = b"\x0f"
    assert doc.validate().is_valid


def test_show_prime_labels_has_no_assumed_default() -> None:
    doc = CDXMLDocument.new()
    assert doc.root.show_prime_labels is None
    doc.root.show_prime_labels = False
    assert 'ShowPrimeLabels="no"' in doc.to_string()
    doc.root.show_prime_labels = True
    assert 'ShowPrimeLabels="yes"' in doc.to_string()
    assert CDXMLDocument.from_string(doc.to_string()).root.show_prime_labels is True
    doc.root.show_prime_labels = None
    assert "ShowPrimeLabels" not in doc.to_string()


def test_tag_numeric_view_keeps_context_and_original_text() -> None:
    page = CDXMLDocument.new().pages.create()
    tag = page.object_tags.create(name="mass", value="0025")
    assert tag.numeric_value == 25 and tag.value == "0025"
    tag.tag_type = TagType.LONG
    assert type(tag.numeric_value) is int and tag.value == 25
    tag.tag_type = TagType.DOUBLE
    tag.value = 0.125
    assert tag.numeric_value == 0.125
    with pytest.raises(MutationError):
        tag.numeric_value = 10
    tag.tag_type = TagType.STRING
    tag.value = "not a quantity"
    with pytest.raises(CodecError):
        _ = tag.numeric_value
    assert tag.value == "not a quantity"


def test_mixed_styles_decode_to_members_and_keep_numeric_codes_distinct() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML LabelLineHeight="auto" CaptionLineHeight="variable"><page>'
        '<graphic RectangleType="RoundEdge Dashed" OvalType=""/>'
        '<graphic RectangleType="0003"/>'
        '<fragment><n EnhancedStereoType="And"/></fragment></page></CDXML>'
    )
    before = doc.to_string()
    page = doc.pages[0]
    shape, other = page.graphics
    assert shape.rectangle_type is RectangleStyle.ROUND_EDGE_DASHED
    assert shape.oval_type is OvalStyle.EMPTY and shape.is_explicit(Graphic.oval_type)
    assert other.oval_type is None and not other.is_explicit(Graphic.oval_type)
    assert type(other.rectangle_type) is int and other.rectangle_type == 3
    assert page.fragments[0].nodes[0].enhanced_stereo_type is EnhancedStereoGroup.AND
    assert doc.root.label_line_height is LineHeightMode.AUTO
    assert doc.root.caption_line_height is LineHeightMode.VARIABLE
    assert doc.to_string() == before
    with pytest.raises(MutationError):
        shape.rectangle_type = LineType.DASHED
    with pytest.raises(MutationError):
        doc.root.label_line_height = LineHeightMode.VARIABLE
    assert doc.to_string() == before
    with pytest.raises(MutationError, match="RectangleStyle"):
        shape.rectangle_type = "Plain"  # type: ignore[assignment]
    with pytest.raises(MutationError, match="OvalStyle"):
        page.graphics.create(oval_type="")  # type: ignore[arg-type]
    assert doc.to_string() == before
    shape.rectangle_type = RectangleStyle.PLAIN
    assert shape.rectangle_type is RectangleStyle.PLAIN
    shape.oval_type = None
    created = page.graphics.create(oval_type=OvalStyle.EMPTY, rectangle_type=RectangleStyle.FILLED)
    assert created.oval_type is OvalStyle.EMPTY
    assert created.rectangle_type is RectangleStyle.FILLED
    restored = CDXMLDocument.from_string(doc.to_string())
    assert restored.pages[0].graphics[0].oval_type is None
    assert restored.pages[0].graphics[2].oval_type is OvalStyle.EMPTY
    assert 'RectangleType="0003"' in restored.to_string()


def test_spectrum_data_and_samples_are_two_views_of_one_series() -> None:
    doc = CDXMLDocument.from_string(
        '<CDXML><page><spectrum XLow="0" XSpacing="1">.50 '
        '<annotation Keyword="label" Content="9"/>-2e1 <!--keep--> 4</spectrum></page></CDXML>'
    )
    (spectrum,) = doc.find(Spectrum)
    before = doc.to_string()
    assert spectrum.samples == (0.5, -20, 4)
    assert spectrum.data == ".50 -2e1  4"
    assert doc.to_string() == before
    series = [0.0, 0.125, -10.75]
    spectrum.samples = series
    series[0] = 9
    assert spectrum.samples == (0, 0.125, -10.75)
    assert spectrum.data == "0.0 0.125 -10.75"
    assert spectrum.annotations[0].content == "9"
    assert "<!--keep-->" in doc.to_string()
    assert (
        CDXMLDocument.from_string(doc.to_string()).pages[0].spectra[0].samples == spectrum.samples
    )
    other = doc.pages[0].spectra.create(data=(0, 1.25, 5))
    assert other.samples == (0, 1.25, 5)
    other.data = "vendor payload"
    assert other.data == "vendor payload"
    with pytest.raises(CodecError) as exc:
        _ = other.samples
    assert exc.value.raw_value == other.data
    before = doc.to_string()
    for bad in ("1 2", b"1", [0, math.nan], [True], ["0"], [10**400]):
        with pytest.raises(MutationError):
            other.samples = bad
        assert doc.to_string() == before
    other.samples = ()
    assert other.samples == () and other.data == ""
    assert not other.is_explicit(Spectrum.data)
