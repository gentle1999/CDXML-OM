"""Context-sensitive fields are decoded once and rebound atomically with their discriminator."""

import pytest

from cdxml_om import Annotation, CDXMLDocument, CodecError, MutationError, PlasmidMarker, TagType
from cdxml_om.canvas.adapters.roles import default_width, local_axes, magnification, orientation
from cdxml_om.core.markers import Hint, LocalAxes
from cdxml_om.core.models import unwrap
from cdxml_om.core.views import NumericValue, SpectrumSamples
from cdxml_om.geometry.coordinates.inputs import InitialParameter, Unreadable


def _map(attributes):
    return CDXMLDocument.from_string(
        '<CDXML><page><plasmidmap NumberBasePairs="100" RingRadius="3276800" p="80 55">'
        f'<plasmidmarker id="2" Name="marker" {attributes}/></plasmidmap></page></CDXML>'
    )


def _spectrum(data):
    return CDXMLDocument.from_string(
        '<CDXML><page><spectrum id="3" XLow="0" XSpacing="1" BoundingBox="0 0 300 150">'
        f"{data}</spectrum></page></CDXML>"
    )


def _unreachable(*_args, **_kwargs):
    pytest.fail("reading a managed value parsed its original spelling again")


def _fact(owner, key):
    return owner.document._fields.layout._controls.read(unwrap(owner), owner.__spec_id__, key)


@pytest.mark.parametrize(("kind", "value"), [(TagType.LONG, 35), (TagType.DOUBLE, 33.5)])
@pytest.mark.parametrize("observe", [True, False])
def test_tag_type_and_value_are_one_input_in_every_read_order(kind, value, observe):
    doc = _map('TagType="String" Value="0001"')
    marker = doc.get(PlasmidMarker, 2)
    before = doc.to_string(), doc.to_svg(strict=True)
    with doc.transaction() as tx:
        marker.value = "025"
        if observe:
            tx.flush()
            assert marker.value == "025"
            assert marker.numeric_value == 25
            doc.clear_geometry_cache()
        marker.tag_type = kind
        assert type(marker.value) is type(value)
        assert marker.value == 25
        marker.value = value
        assert marker.value == marker.numeric_value == value
        assert _fact(marker, PlasmidMarker.value.property_id) == InitialParameter(value, True)
        tx.flush()
        reopened = CDXMLDocument.from_string(doc.to_string())
        assert reopened.get(PlasmidMarker, 2).value == value
        assert doc.to_svg(strict=True) == reopened.to_svg(strict=True)
        tx.rollback()
    assert (marker.value, marker.tag_type) == ("0001", TagType.STRING)
    assert (doc.to_string(), doc.to_svg(strict=True)) == before


def test_type_validation_uses_latest_value_and_rollback_restores_measurement():
    doc = _map('TagType="String" Value="0010"')
    marker = doc.get(PlasmidMarker, 2)
    before = doc.to_string(), doc.to_svg(strict=True)
    with pytest.raises(MutationError, match="INT32"), doc.transaction():
        marker.value = "12.5"
        assert marker.numeric_value == 12.5
        doc.flush()
        marker.tag_type = TagType.LONG
    assert marker.value == "0010" and marker.numeric_value == 10
    assert (doc.to_string(), doc.to_svg(strict=True)) == before


@pytest.mark.parametrize(("kind", "value"), [("Long", 0), ("Double", 0.0), ("String", "0")])
def test_absent_marker_value_respects_context_without_emitting_a_default(kind, value):
    doc = _map(f'TagType="{kind}"')
    marker = doc.get(PlasmidMarker, 2)
    initial = doc.to_string()
    assert not marker.is_explicit(PlasmidMarker.value)
    assert marker.value == value and type(marker.value) is type(value)
    assert marker.numeric_value == 0
    assert doc.to_string() == initial
    marker.tag_type = TagType.DOUBLE
    assert type(marker.value) is float
    assert not marker.is_explicit(PlasmidMarker.value)
    assert ' Value="' not in doc.to_string()


def test_labels_preserve_numeric_spelling_while_geometry_uses_imported_numbers(monkeypatch):
    doc = _map('Value="025"')
    marker = doc.get(PlasmidMarker, 2)
    before = doc.to_string()
    monkeypatch.setattr(NumericValue, "_number", _unreachable)
    assert marker.value == "025" and marker.numeric_value == 25
    assert "025" in doc.to_svg(strict=True)
    doc.clear_geometry_cache()
    assert marker.numeric_value == 25
    assert doc.to_string() == before


@pytest.mark.parametrize("observe", [False, True])
def test_spectrum_text_tails_and_mixed_content_are_one_measurement(monkeypatch, observe):
    doc = _spectrum('.50 <annotation Keyword="note" Content="9"/>-2e1 <!--keep--> 4')
    spectrum = doc.get(3)
    before = doc.to_string()
    with monkeypatch.context() as hook:
        hook.setattr(SpectrumSamples, "_number", _unreachable)
        assert spectrum.samples == (0.5, -20, 4)
        assert spectrum.data == ".50 -2e1  4"
        preview = doc.to_svg(strict=True)
        doc.clear_geometry_cache()
        assert doc.to_svg(strict=True) == preview
    assert doc.to_string() == before
    with doc.transaction() as tx:
        spectrum.samples = [3, 0, 1, 0]
        if observe:
            tx.flush()
            assert spectrum.samples == (3, 0, 1, 0)
            assert doc.to_svg(strict=True) != preview
        spectrum.data = "6   .005 9"
        with monkeypatch.context() as hook:
            hook.setattr(SpectrumSamples, "_number", _unreachable)
            tx.flush()
            doc.clear_geometry_cache()
            assert spectrum.samples == (6, 0.005, 9)
            assert spectrum.data == "6   .005 9"
        assert doc.to_svg(strict=True) == CDXMLDocument.from_string(doc.to_string()).to_svg(
            strict=True
        )
        tx.rollback()
    assert spectrum.samples == (0.5, -20, 4)
    assert (doc.to_string(), doc.to_svg(strict=True)) == (before, preview)


def test_non_numeric_spectrum_preserves_its_diagnostic_and_repair_is_reversible():
    doc = _spectrum("1 1_2 3")
    spectrum = doc.get(3)
    before = doc.to_string()
    assert isinstance(_fact(spectrum, "spectrum.data"), Unreadable)
    with doc.transaction() as tx:
        spectrum.samples = [1, 2, 3]
        assert spectrum.samples == (1, 2, 3)
        tx.rollback()
    assert spectrum.data == "1 1_2 3"
    with pytest.raises(CodecError) as issue:
        _ = spectrum.samples
    assert issue.value.raw_value == spectrum.data
    assert doc.to_string() == before


def _group(annotations):
    return CDXMLDocument.from_string(
        f'<CDXML><page><group id="1">{annotations}'
        '<fragment><n id="2" p="1 2"/></fragment></group></page></CDXML>'
    )


def test_managed_local_transform_uses_typed_basis_and_typed_edits(monkeypatch):
    doc = _group('<annotation Keyword="cdxml-om.local-cm" Content="1.00 02 -30 4"/>')
    group = doc.get(1)
    row = group.annotations[0]
    key = Annotation.content.property_id
    before = doc.to_string()
    assert _fact(row, key) == InitialParameter(LocalAxes(1, 2, 330, 4), True)
    monkeypatch.setattr(LocalAxes, "parse", _unreachable)
    assert row.content == "1.00 02 -30 4"
    with doc.transaction() as tx:
        group.geometry.rotate(45, origin=(0, 0))
        assert local_axes(group).angle == 15
        tx.flush()
        rule = doc._fields.layout.model.scene.get(row, key)
        assert isinstance(rule.control.value, LocalAxes)
        assert rule.control.value.encode() == row.content
        doc.clear_geometry_cache()
        assert local_axes(group).zoom == 4
        tx.rollback()
    assert local_axes(group).angle == 330
    assert doc.to_string() == before


@pytest.mark.parametrize("observe", [False, True])
def test_overwriting_or_retiring_an_authored_frame_supersedes_its_projection(observe):
    doc = _group('<annotation Keyword="cdxml-om.local-cm" Content="1.00 2 3 4"/>')
    group = doc.get(1)
    row = group.annotations[0]
    before = doc.to_string()
    with doc.transaction() as tx:
        group.geometry.rotate(45, origin=(0, 0))
        if observe:
            assert local_axes(group).angle == 48
            doc.clear_geometry_cache()
        row.keyword = "vendor"
        assert local_axes(group) is None
        assert row.content.split()[2] == "48.0"
        row.content = "-01.0 3 0045 2"
        row.keyword = Hint.AXES.value
        assert local_axes(group).origin == (-1, 3)
        assert local_axes(group).angle == 45
        assert row.content == "-01.0 3 0045 2"
        tx.rollback()
    assert doc.to_string() == before
    assert local_axes(group).angle == 3


@pytest.mark.parametrize(
    "metadata",
    [
        '<annotation Keyword="cdxml-om.local-cm" Content="10 2 3"/>',
        '<annotation Keyword="cdxml-om.local-cm" Content="3 4 0 1e200"/>',
        '<annotation Keyword="cdxml-om.local-cm" Content="10 2 3 4"/>'
        '<annotation Keyword="cdxml-om.local-cm" Content="1 2 3 4"/>',
        '<annotation Keyword="vendor" Content="0001 2 3 4"/>',
    ],
)
def test_unusable_or_unknown_frames_are_opaque(metadata):
    doc = _group(metadata)
    group = doc.get(1)
    assert local_axes(group) is None
    group.geometry.translate(4, -2)
    assert metadata in doc.to_string()
    assert local_axes(group) is None


def test_pose_and_default_width_are_typed_in_both_directions():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment id="4">'
        '<annotation Keyword="cdxml-om.default-width-cm" Content="2.0"/>'
        '<n id="5" p="05 7"><annotation Keyword="cdxml-om.angle" Content="0030"/>'
        '<annotation Keyword="cdxml-om.scale" Content=".5"/></n></fragment></page></CDXML>'
    )
    atom = doc.get(5)
    assert default_width(doc.get(4)) == 2
    assert (orientation(atom), magnification(atom)) == (30, 0.5)
    atom.geometry.rotate(15, origin=(0, 0))
    atom.geometry.scale(3, origin=(0, 0))
    assert (orientation(atom), magnification(atom)) == (45, 1.5)
    for row in atom.annotations:
        key = Annotation.content.property_id
        assert not isinstance(_fact(row, key).value, str)
        rule = doc._fields.layout.model.scene.get(row, key)
        assert not isinstance(rule.control.value, str)
    reopened = CDXMLDocument.from_string(doc.to_string())
    assert (orientation(reopened.get(5)), magnification(reopened.get(5))) == (45, 1.5)


def test_raw_access_bypasses_import_rows_until_reindexed():
    doc = _group('<annotation Keyword="cdxml-om.local-cm" Content="1 2 3 4"/>')
    group = doc.get(1)
    row = group.annotations[0]
    raw = row.raw_element
    raw.set("Content", "5 3 7 1")
    assert local_axes(group).angle == 7
    doc.reindex()
    current = doc.get(1)
    assert local_axes(current).origin == (5, 3)
    spectrum = _spectrum("3 0 1").get(3)
    spectrum.raw_element.text = "7 8 9"
    assert spectrum.samples == (7, 8, 9)


def test_sector_control_tracks_bond_count_and_rejects_wrong_or_duplicate_ordinals():
    from cdxml_om.geometry.structure.tags import saved_sides

    doc = CDXMLDocument.from_string(
        '<CDXML><page><t id="1" p="0 0"><s>x</s>'
        '<annotation Keyword="cdxml-om.sector" Content="03 1 0"/></t></page></CDXML>'
    )
    text = doc.get(1)
    row = text.annotations[0]
    assert saved_sides(text, 3) == (1, 0)
    assert saved_sides(text, 2) is None
    assert row.content == "03 1 0"
    assert not isinstance(_fact(row, Annotation.content.property_id).value, str)
    with doc.transaction() as tx:
        for invalid in ("3 0 0", "3 3 0", "3 -1 2", "3 1", "invalid"):
            row.content = invalid
            assert saved_sides(text, 3) is None
            assert row.content == invalid
        tx.rollback()
    assert saved_sides(text, 3) == (1, 0)
