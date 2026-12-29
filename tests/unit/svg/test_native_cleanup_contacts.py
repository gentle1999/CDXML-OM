"""Track midlines and staggered returns observed in the native Save As controls."""

from dataclasses import astuple
from math import dist
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from tests.roundtrip.cleanup_cases import read, source
from tests.unit.rdkit.coordination_cases import PERSPECTIVE

from cdxml_om import Bond, CDXMLDocument, Connectivity, DoublePosition, ExternalConnectionType, Node
from cdxml_om.geometry.text.metrics import measure_frame


@pytest.mark.parametrize("sample", ("S0", "S1", "S2"))
def test_label_baselines_on_ordinary_and_crossed_terminal_doubles(sample):
    # Twelve fragments per sheet. The 2nd sheet changes percentage and
    # font size; the 3rd supplies absolute double-bond spacing.
    raw = read(f"terminal/{sample}.cdxml")
    result = ET.fromstring(CDXMLDocument.from_string(raw).to_svg(strict=True))
    saved = ET.fromstring(read(f"terminal/{sample}-save.cdxml"))
    labels = {
        item.get("data-cdxml-id"): t
        for item in result.iter()
        if (t := item.find("{*}text")) is not None
    }
    assert len(saved.findall("page/fragment")) == 12
    # Resolve IDs inside the originating file only. The native editor can
    # renumber the drawing and turn an implicit label into explicit text.
    checked = 0
    for node, native in zip(
        ET.fromstring(raw).findall("page/fragment/n"), saved.findall("page/fragment/n"), strict=True
    ):
        if (target := native.find("t")) is None:
            assert node.get("id") not in labels
            continue
        key = node.find("t").get("id") if node.find("t") is not None else node.get("id")
        label = labels[key]
        formula = "".join(target.itertext()).strip()
        if target.get("LabelAlignment") == "Right" and formula == "OH":
            formula = "HO"
        assert "".join(label.itertext()) == formula
        x, y = map(float, target.get("p").split())
        if label.get("text-anchor") == "middle":
            left, _, right, _ = map(float, target.get("BoundingBox").split())
            x = (left + right) / 2
        assert (float(label.get("x")), float(label.get("y"))) == pytest.approx((x, y), abs=0.025)
        checked += 1
    assert checked == len(labels) == 17


def _warm(doc):
    live = doc.to_svg(strict=True)
    assert live == CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True)
    return ET.fromstring(live)


def test_shortest_chelate_arrow_has_room_for_its_shaft_and_tip_after_native_save():
    def lengths(raw):
        svg = _warm(CDXMLDocument.from_string(raw))
        for bond in ET.fromstring(raw).findall(".//b[@Order='dative']"):
            g = svg.find(f".//*[@data-cdxml-id='{bond.get('id')}']")
            shaft = g.find("{*}line")
            start = float(shaft.get("x1")), float(shaft.get("y1"))
            # The first L in the closed head goes from a corner to the tip.
            tip = g.find("{*}path").get("d").split(" L ")[1]
            yield dist(start, tuple(map(float, tip.split())))

    assert min(lengths(read("clearance/before.cdxml"))) < 2.71
    for raw in (
        source("Schelate", "clean"),
        source("Schelate", "project-again"),
        read("reproject/Schelate-save-again.cdxml"),
        read("reclean/Schelate-save-again.cdxml"),
    ):
        visible = list(lengths(raw))
        assert len(visible) == 6 and min(visible) > 3


def _stack(svg):
    (group,) = [node for node in svg.iter() if len(node.findall("{*}text")) == 2]
    return {"".join(t.itertext()): t for t in group.findall("{*}text")}


@pytest.mark.parametrize("size", [10, 12, 14])
@pytest.mark.parametrize("face", ["SNH", "Sreg"])
def test_stacked_labels_above_and_below_match_native_frames_at_each_size(size, face):
    def native(suffix):
        return CDXMLDocument.from_string(read(f"stacks/{face}{size}{suffix}.cdxml"))

    def positions(doc):
        for group in _warm(doc).iter():
            texts = group.findall("{*}text")
            if len(texts) == 2:
                yield {"".join(t.itertext()): float(t.get("y")) for t in texts}

    plain = list(positions(native("")))
    assert len(plain) == 8
    for suffix in ("-save", "-save-again"):
        saved = native(suffix)
        labels = [n.texts[0] for n in saved.find(Node) if n.element == 7]
        for index, (label, calculated, actual) in enumerate(
            zip(labels, plain, positions(saved), strict=True)
        ):
            hydrogen = ("H", "H", "H2+", "H2")[index % 4]
            assert actual.keys() == {"N", hydrogen}
            assert (actual["N"] < actual[hydrogen]) == (index < 4)
            assert calculated == pytest.approx(actual, abs=0.12)
            assert astuple(measure_frame(label)) == pytest.approx(
                astuple(label.bounding_box), abs=0.08
            )


def test_resizing_an_existing_nh_label_measures_two_rows_from_the_saved_baseline():
    original = CDXMLDocument.from_string(read("stacks/SNH10-save.cdxml"))
    target = CDXMLDocument.from_string(read("stacks/SNH12-save.cdxml"))
    for old, new in zip(original.find(Node), target.find(Node), strict=True):
        if old.element != 7:
            continue
        label, reference = old.texts[0], new.texts[0]
        origin = label.position
        label.runs[0].size = 12
        assert label.position == origin
        a, b = label.bounding_box, reference.bounding_box
        assert a.right - a.left == pytest.approx(b.right - b.left, abs=0.02)
        assert a.bottom - a.top == pytest.approx(b.bottom - b.top, abs=0.07)
    _warm(original)


@pytest.mark.parametrize("mode", ["clean", "native", "project-again"])
def test_chelate_keeps_the_hydrogen_count_with_the_hydrogen(mode):
    doc = CDXMLDocument.from_string(source("Schelate", mode))
    rows = _stack(_warm(doc))
    assert rows.keys() == {"N", "H2"}
    assert rows["N"].get("x") == rows["H2"].get("x")
    assert float(rows["H2"].get("y")) - float(rows["N"].get("y")) == pytest.approx(8.34)
    if mode != "clean":
        ligand = next(
            n
            for n in doc.find(Node)
            if n.texts and n.texts[0].plain_text == "NH2" and n.texts[0].line_starts
        )
        ligand.needs_clean = False
        assert _stack(_warm(doc)).keys() == {"NH", "2"}
        ligand.needs_clean = True
        assert _stack(_warm(doc)).keys() == {"N", "H2"}


@pytest.mark.parametrize(("size", "direction"), [("14.4", 1), ("26", -1)])
def test_stacked_native_line_starts_can_describe_either_bond_side(size, direction):
    with ZipFile(PERSPECTIVE) as archive:
        data = archive.read(f"Assay-Dative-auto-{size}.cdxml")
    doc = CDXMLDocument.from_string(data)
    rows = _stack(_warm(doc))
    assert rows.keys() == {"N", "H2"}
    element = float(rows["N"].get("y"))
    h = float(rows["H2"].get("y"))
    assert (h - element) * direction > 8
    (atom,) = [n for n in doc.find(Node) if n.texts and n.texts[0].line_starts]
    assert min(h, element) == pytest.approx(atom.texts[0].position.y, abs=0.01)
    assert element == pytest.approx(atom.position.y + 3.90, abs=0.06)


def test_a_branch_can_change_the_far_label_without_moving_either_double_bond_atom():
    doc = CDXMLDocument.from_string(
        '<CDXML LineWidth=".6" BondLength="20" BondSpacing="18" LabelSize="10">'
        '<page><fragment id="2"><n id="3" p="30 22"/><n id="4" p="40 40"/>'
        '<n id="5" p="60 40" Element="8" NumHydrogens="0"/><b B="3" E="4" id="6"/>'
        '<b B="4" E="5" Order="2" id="7"/></fragment></page></CDXML>'
    )
    branch = doc.find(Node)[0]
    edge = doc.find(Bond)[1]

    def baseline():
        return float(_warm(doc).find(".//{*}text").get("y"))

    assert baseline() == 42.1
    with pytest.raises(RuntimeError, match="rollback"):
        with doc.transaction():
            branch.geometry.position = (30, 58)
            assert baseline() == 45.7
            edge.double_position = DoublePosition.RIGHT
            assert baseline() == 42.1
            edge.bond_spacing = 25
            assert baseline() == 41.4
            edge.double_position = DoublePosition.CENTER
            assert baseline() == 43.9
            raise RuntimeError("rollback")
    assert baseline() == 42.1
    branch.geometry.position = (30, 58)
    assert baseline() == 45.7


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    ("dy", "manual", "automatic"),
    [(0, False, True), (0, True, False), (-1.8, False, False), (3, False, False)],
)
def test_terminal_oxygen_follows_the_rail_midline_only_from_the_atom_anchor(
    reverse, dy, manual, automatic
):
    begin, end = (5, 4) if reverse else (4, 5)
    note = '<annotation Keyword="cdxml-om.role" Content="manual-label"/>' if manual else ""
    doc = CDXMLDocument.from_string(
        '<CDXML LineWidth=".6" BondSpacing="18"><page><fragment id="2">'
        '<n id="3" p="30 22"/><n id="4" p="40 40"/>'
        '<n id="5" p="60 40" Element="8" NumHydrogens="0">'
        f'<t p="56.11 {43.9 + dy}" BoundingBox="56.11 {35.38 + dy} 63.89 {44 + dy}" '
        f'LabelAlignment="Left"><s size="10" face="96">O</s>{note}</t></n>'
        f'<b B="3" E="4" id="6"/><b B="{begin}" E="{end}" Order="2" id="7"/>'
        "</fragment></page></CDXML>"
    )

    def baseline():
        return float(_warm(doc).find(".//{*}text").get("y"))

    raw = doc.to_string()
    assert baseline() == pytest.approx(42.1 if automatic else 43.9 + dy)
    assert doc.to_string() == raw
    doc.get(Node, 3).geometry.position = (30, 58)
    assert baseline() == pytest.approx(45.7 if automatic else 43.9 + dy)
    doc.get(Bond, 7).double_position = DoublePosition.CENTER
    assert baseline() == pytest.approx(43.9 + dy)


@pytest.mark.parametrize("reverse", [False, True])
def test_cyclic_return_and_branch_on_one_side_of_a_terminal_double(reverse):
    begin, end = (2, 1) if reverse else (1, 2)
    doc = CDXMLDocument.from_string(
        '<CDXML BondLength="30" BondSpacing="12" LineWidth="1" LabelSize="10">'
        '<page><fragment><n id="1" p="417.55 536.71"/>'
        '<n id="2" p="417.55 506.71" Element="8" NumHydrogens="0"/>'
        '<n id="3" p="391.57 551.71"/><n id="4" p="71.76 551.71"/>'
        '<b B="1" E="4" Connectivity="Cyclic"/><b B="1" E="3"/>'
        f'<b id="5" B="{begin}" E="{end}" Order="2"/></fragment></page></CDXML>'
    )

    def check(left, right):
        page = _warm(doc)
        rails = page.findall(".//*[@data-cdxml-id='5']/{*}line")
        assert sorted(float(line.get("x1")) for line in rails) == pytest.approx([left, right])
        assert float(page.find(".//{*}text").get("x")) == pytest.approx((left + right) / 2)

    check(413.95, 417.55)
    doc.get(Node, 3).geometry.position = (443.53, 551.71)
    check(415.75, 419.35)
    doc.get(Node, 4).geometry.position = (671.76, 551.71)
    check(417.55, 421.15)


def test_generic_pitch_and_chain_type_invalidate_an_existing_return():
    raw = ET.fromstring(read("connectors/B0.cdxml"))
    page = raw.find("page")
    target = page.findall("fragment")[1]
    for item in list(page):
        if item is not target:
            page.remove(item)
    doc = CDXMLDocument.from_string(ET.tostring(raw))
    a, b, *_ = doc.find(Node)
    first, turn, _ = doc.find(Bond)

    def wraps():
        return _warm(doc).find(".//*[@data-cdxml-tag='b']/{*}path") is not None

    assert wraps()
    a.geometry.translate(-8, 0)
    assert not wraps()
    a.geometry.translate(8, 0)
    assert wraps()
    b.external_connection_type = ExternalConnectionType.PEPTIDE
    assert not wraps()
    b.external_connection_type = ExternalConnectionType.RESIDUE
    assert wraps()
    turn.connectivity = None
    assert not wraps()
    turn.connectivity = Connectivity.STAGGERED
    assert wraps()
    first.visible = False
    assert not wraps()
