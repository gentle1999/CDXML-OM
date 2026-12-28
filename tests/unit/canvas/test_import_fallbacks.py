"""Invalid or ambiguous source data must not create spurious logical ownership."""

from __future__ import annotations

import pytest
from tests.exports import marked_cdxml

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import (
    Atom,
    Bond,
    Canvas,
    Component,
    EnergyProfile,
    EquilibriumArrow,
    Group,
    Molecule,
    Stroke,
    Text,
)
from cdxml_om.canvas.coordinates import Space


def note(key: str, value: str) -> str:
    return f'<annotation Keyword="cdxml-om.{key}" Content="{value}"/>'


def load(body: str, attributes: str = "") -> Canvas:
    def diagnostics(doc: CDXMLDocument):
        return [(i.code, i.property_id, i.message) for i in doc.validate().issues]

    source = (
        f'<CDXML><page id="1" {attributes}>{body}'
        '<t id="900" p="10 20"><s>unrelated</s></t></page></CDXML>'
    )
    native = CDXMLDocument.from_string(source)
    expected = native.to_string()
    issues = diagnostics(native)
    for canvas in (Canvas.from_document(native), Canvas.from_string(source)):
        assert canvas.to_cdxml() == marked_cdxml(native)
        assert isinstance(canvas.get(900), Text)
        assert diagnostics(canvas.to_document()) == issues
        # A failed specialized reader must not leave any detached identities.
        ctx = canvas._session._ctx
        assert ctx is not None
        reachable = set(canvas.find(Space) + canvas.find(Bond))
        assert set(ctx.objects) <= reachable
        assert set(ctx.logical.values()) <= reachable
        assert set(ctx.captions) <= reachable
        assert set(ctx.rails) <= reachable
    assert native.to_string() == expected
    return canvas


@pytest.mark.parametrize(
    "attributes, size",
    [
        ('Width="-4" Height="72"', (21, 2.54)),
        ('Width="72" Height="missing"', (2.54, 29.7)),
        ('Width="144" Height="72" BoundingBox="broken"', (5.08, 2.54)),
    ],
)
def test_bad_page_dimensions_do_not_discard_other_valid_axes(attributes, size):
    assert load("", attributes).pages[0].size == pytest.approx(size)


@pytest.mark.parametrize(
    "source",
    [
        '<graphic GraphicType="Novel" BoundingBox="10 20 40 22"/>',
        '<arrow Head3D="40 20 0" Tail3D="unresolved"/>',
        '<t p="3 4" Z="bad"><s>bad index</s></t>',
        '<t p="4"><s>missing y</s></t>',
        '<graphic SupersededBy="99" Visible="no"/>',
        '<t p="0 0"><s size="abc">unmeasurable</s></t>',
    ],
)
def test_unreadable_attributes_stay_in_the_native_document(source):
    load(source)


@pytest.mark.parametrize(
    "source",
    [
        '<arrow id="2" Head3D="40 20 0" Tail3D="10 20 0" ArrowheadHead="Unknown"/>',
        '<graphic id="2" GraphicType="Rectangle" RectangleType="RoundEdge"'
        ' CornerRadius="-3" BoundingBox="10 20 40 22"/>',
        '<t id="2" p="10 20" color="bad"><s>custom</s></t>',
    ],
)
def test_locatable_unknown_forms_still_expose_their_native_anchor(source):
    canvas = load(source)
    canvas.unit = "pt"
    item = canvas.get(2)
    assert isinstance(item, Component)
    x, y = item.page_position
    item.translate(2, 4)
    reopened = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    assert reopened.get(2).page_position == pytest.approx((x + 2, y + 4))


def test_recover_valid_members_even_if_native_group_measurement_is_unavailable():
    canvas = load(
        '<group id="2"><t p="10 5" color="bad"><s>bad index</s></t>'
        '<t id="3" p="12 5"><s>valid</s></t></group>'
    )
    assert isinstance(canvas.get(2), Group)
    assert canvas.get(3).parent is canvas.get(2)
    assert canvas.get(3).page_position == pytest.approx((12 * 2.54 / 72, 5 * 2.54 / 72))


@pytest.mark.parametrize(
    "member",
    [
        '<n id="6" p="10 30" NodeType="VendorAtom"/>',
        '<n id="6" p="bad"/>',
        '<n id="6" p="10 30"/><b B="5" E="6" Display="Unknown"/>',
    ],
)
def test_unreadable_graph_members_do_not_orphan_other_atoms(member):
    canvas = load(f'<fragment id="4"><n id="5" p="10 15"/>{member}</fragment>')
    molecule = canvas.get(4)
    assert isinstance(molecule, Molecule)
    assert isinstance(canvas.get(5), Atom)
    assert canvas.get(5).molecule is molecule


@pytest.mark.parametrize(
    "end, color",
    [("9", ""), ("6", 'color="bad"')],
)
def test_incomplete_profile_retains_its_independent_atoms(end, color):
    canvas = load(
        f'<fragment id="2"><n id="4" p="10 15"/><n id="5" p="15 15" {color}/>'
        f'<n id="6" p="20 15"/><b B="4" E="5" Display="Bold"/><b B="5" E="{end}" Display="Bold"/>'
        + note("role", "energy-profile")
        + '</fragment><fragment id="8"><n id="9"/></fragment>'
    )
    assert not canvas.find(EnergyProfile)
    assert isinstance(canvas.get(2), Molecule)
    assert isinstance(canvas.get(4), Atom)
    assert isinstance(canvas.get(6), Atom)


@pytest.mark.parametrize(
    "roles, expected",
    [
        ("", EnergyProfile),
        (note("role", "vendor"), Molecule),
        (note("role", "energy-profile") + note("role", "stage-divider"), Molecule),
    ],
)
def test_only_unmarked_graphs_can_be_recognized_by_shape(roles, expected):
    canvas = load(
        '<fragment id="2"><n id="4" p="10 15"/><n id="5" p="15 15"/><n id="6" p="20 15"/>'
        '<n id="7" p="30 5"/><n id="8" p="35 5"/><n id="9" p="40 5"/>'
        '<b B="4" E="5" Display="Bold"/><b B="5" E="6" Display="Bold"/><b B="6" E="7"/>'
        '<b B="7" E="8" Display="Bold"/><b B="8" E="9" Display="Bold"/>' + roles + "</fragment>"
    )
    assert isinstance(canvas.get(2), expected)


EQUILIBRIUM = (
    '<arrow id="3" Tail3D="10 10 0" Head3D="100 10 0" '
    'ArrowheadHead="HalfLeft" ArrowheadTail="HalfLeft"/>'
)


@pytest.mark.parametrize(
    "text",
    [
        '<t id="5" p="20 5" color="bad"><s>B</s>',
        '<t id="5" p="20 5" Visible="no"><s>B</s>',
        '<t id="5" p="20 5"><s>B</s>' + note("side", "below"),
        '<t id="5" p="20 5">',
    ],
)
def test_bad_arrow_caption_does_not_take_ownership_of_its_siblings(text):
    canvas = load(
        f'<group id="2">{EQUILIBRIUM}<t id="4" p="12 5"><s>A</s>'
        + note("side", "above")
        + "</t>"
        + text
        + note("side", "above")
        + "</t></group>"
    )
    assert isinstance(canvas.get(2), Group)
    assert isinstance(canvas.get(3), EquilibriumArrow)
    assert isinstance(canvas.get(4), Text)
    assert canvas.get(4).parent is canvas.get(2)
    assert not canvas.get(3).labels


def test_group_with_its_own_axes_is_not_the_container_of_an_equilibrium_label():
    canvas = load(f'<group id="2">{EQUILIBRIUM}' + note("local-cm", "1 2 0 1") + "</group>")
    assert isinstance(canvas.get(2), Group)
    assert canvas.get(2).position == pytest.approx((1, 2))
    assert canvas.get(3).parent is canvas.get(2)


@pytest.mark.parametrize(
    "change",
    ["ambiguous", "missing", "extra", "external", "element", "order", "duplicate"],
)
def test_inconsistent_divider_hint_cannot_take_over_a_chemical_graph(change):
    extra = note("role", "energy-profile") if change == "ambiguous" else ""
    if change == "duplicate":
        extra = note("role", "stage-divider")
    element = 'Element="8"' if change == "element" else ""
    nodes = f'<n id="5" p="10 15" {element}/>'
    if change != "missing":
        nodes += '<n id="6" p="10 30"/>'
    if change == "extra":
        nodes += '<n id="7" p="10 35"/>'
    outside = ""
    if change == "external":
        outside, nodes = f'<fragment id="3">{nodes}</fragment>', ""
    order = 'Order="2"' if change == "order" else ""
    canvas = load(
        outside
        + f'<fragment id="4">{nodes}<b B="5" E="6" Display="Dash" {order}/>'
        + note("role", "stage-divider")
        + extra
        + "</fragment>"
    )
    assert isinstance(canvas.get(4), Molecule)
    assert isinstance(canvas.get(5), Atom)
    assert not canvas.find(Stroke)


def test_missing_replacement_keeps_an_independently_editable_line():
    canvas = load(
        '<graphic id="4" GraphicType="Line" BoundingBox="10 20 40 22" SupersededBy="44"/>'
    )
    assert isinstance(canvas.get(4), Stroke)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("separate_groups", [False, True])
def test_superseded_chain_resolves_to_one_visible_handle_in_any_order(reverse, separate_groups):
    nodes = [
        '<graphic id="4" GraphicType="Line" BoundingBox="10 20 40 22" SupersededBy="5"/>',
        '<graphic id="5" GraphicType="Line" BoundingBox="10 20 40 22" SupersededBy="6"/>',
        '<arrow id="6" Head3D="40 20 0" Tail3D="10 20 0"/>',
    ]
    if separate_groups:
        nodes = [f"<group>{source}</group>" for source in nodes]
    canvas = load("".join(nodes[::-1] if reverse else nodes))
    assert isinstance(canvas.get(6), Stroke)
    assert canvas.get(4) is canvas.get(5) is canvas.get(6)
    assert canvas.find(Stroke) == (canvas.get(6),)


@pytest.mark.parametrize(
    "hints",
    [
        note("level", "5") + note("level", "8"),
        note("level", "5") + note("level", "5"),
        note("level", "4"),
        note("level", "100000000000000"),
        note("level", "9" * 5000),
    ],
    ids=["conflicting", "duplicate", "side-node", "out-of-range", "invalid-id"],
)
def test_bad_attachment_does_not_make_a_free_label_move_with_an_unrelated_level(hints):
    canvas = load(
        '<t id="3" p="15 10"><s>independent</s>' + hints + "</t>"
        '<fragment id="2"><n id="4" p="10 15"/><n id="5" p="15 15"/><n id="6" p="20 15"/>'
        '<b B="4" E="5" Display="Bold"/><b B="5" E="6" Display="Bold"/>'
        + note("role", "energy-profile")
        + "</fragment>"
    )
    assert isinstance(canvas.get(2), EnergyProfile)
    label = canvas.get(3)
    assert label.parent is canvas.pages[0]
    assert canvas.pages[0].children[0] is label
    canvas.get(5).translate(1, 2)
    after = canvas.to_document().get(3)
    assert (after.position.x, after.position.y) == (15, 10)


def test_stale_level_reference_to_ambiguous_id_remains_free():
    canvas = load(
        '<t id="3" p="15 10"><s>A</s>' + note("level", "4") + "</t>"
        '<t id="4" p="3 4"><s>B</s></t><t id="4" p="7 8"><s>C</s></t>'
    )
    assert canvas.get(3).parent is canvas.pages[0]


@pytest.mark.parametrize("value", ["1e-310", "1e-307", "1e308", "nan", "-5"])
def test_uninvertible_scale_is_ignored(value):
    canvas = load(
        '<group id="4">'
        + note("local-cm", f"0 0 0 {value}")
        + '<t id="5" p="10 20"><s>B</s>'
        + note("scale", value)
        + "</t></group>"
    )
    canvas.unit = "pt"
    assert canvas.get(5).page_position == pytest.approx((10, 20))
    assert canvas.get(5).size == pytest.approx(10)


def test_ambiguous_annotations_survive_independent_edits_and_reject_an_overwrite():
    axes = note("local-cm", "0 0 30 2") + note("local-cm", "2 3 45 3")
    scales = note("scale", "1.2") + note("scale", "3.4")
    canvas = load(f'<group id="2"><t id="3" p="20 30"><s>word</s>{scales}</t>{axes}</group>')
    canvas.get(2).rotate(25)
    saved = canvas.to_cdxml()
    assert axes in saved and scales in saved
    text = canvas.get(3)
    text.scale(2)
    with pytest.raises(ValueError, match=r"ambiguous cdxml-om\.scale"):
        canvas.to_cdxml()
    text.scale(0.5)
    assert canvas.to_cdxml() == saved
