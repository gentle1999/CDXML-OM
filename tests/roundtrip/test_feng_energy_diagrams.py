"""Offline regressions for the ChemDraw exports of Feng et al., figures S27 and S31."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from lxml import etree

from cdxml_om import (
    Arrow,
    Bond,
    BuiltinColor,
    CDXMLDocument,
    CDXMLElement,
    ColoredMolecularArea,
    Fragment,
    Graphic,
    GraphicType,
    MutationError,
    Node,
    NodeType,
    ObjectDeletionError,
    Point2D,
    Point3D,
    Text,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures/literature/feng-2026"
S27 = FIXTURES / "FigS27.cdxml"
S31 = FIXTURES / "FigS31.cdxml"


def _source_tree(path: Path) -> etree.ElementTree:
    # Parse the export independently so a lossy first read cannot redefine the baseline.
    parser = etree.XMLParser(load_dtd=False, resolve_entities=False, no_network=True)
    return etree.parse(str(path), parser)


def _assert_document(doc: CDXMLDocument, expected: etree.ElementTree) -> None:
    assert not doc.validate().issues
    # C14N preserves child order, text and attribute values but omits the DOCTYPE.
    assert doc.tree.docinfo.doctype == expected.docinfo.doctype
    assert etree.tostring(doc.tree, method="c14n") == etree.tostring(expected, method="c14n")


def _check_links(source: CDXMLElement, attribute: str, *targets: CDXMLElement | None) -> None:
    """Check ordered slots against the XML and both directions of the document index."""
    ids = source.raw_attributes.get(attribute, "").split()
    assert len(ids) == len(targets), (source.raw_attributes.get("id"), attribute)
    for token, target in zip(ids, targets, strict=True):
        if token == "0":  # Null slots in BondOrdering and BondCircularOrdering.
            assert target is None
            continue
        assert target is not None and target.raw_attributes["id"] == token
        assert source.document.get(int(token)) is target
        assert any(
            ref.source is source and ref.target_id == int(token)
            for ref in source.document.references_to(target)
        ), (source.raw_attributes.get("id"), attribute, token)


@pytest.mark.parametrize(
    "source, digest, top_level, nested, node_count, bond_count",
    [
        pytest.param(
            S27,
            "84ae68d326d4834797ffc1e6cc9ab3eaeca5297273864feb8d91d7e5ffb9cb2b",
            27,
            46,
            548,
            542,
            id="S27",
        ),
        pytest.param(
            S31,
            "c3c920757a2321ffd2eb52e4302d7c1d35ad78a26f2c65e8d1323f7038157004",
            17,
            31,
            404,
            397,
            id="S31",
        ),
    ],
)
def test_two_round_trips_preserve_the_complete_document_and_nested_fragments(
    source: Path,
    digest: str,
    top_level: int,
    nested: int,
    node_count: int,
    bond_count: int,
    tmp_path: Path,
) -> None:
    assert hashlib.sha256(source.read_bytes()).hexdigest() == digest
    expected = _source_tree(source)
    doc = CDXMLDocument.from_file(source)
    _assert_document(doc, expected)
    doc = CDXMLDocument.from_string(doc.to_string())
    _assert_document(doc, expected)
    output = tmp_path / source.name
    doc.to_file(output)
    doc = CDXMLDocument.from_file(output)
    _assert_document(doc, expected)

    (page,) = doc.pages
    assert len(page.fragments) == top_level
    fragments = doc.find(Fragment)
    assert len(fragments) == top_level + nested
    assert [f for f in fragments if f.parent is page] == list(page.fragments)
    expanded = [f for node in doc.find(Node) for f in node.fragments]
    assert len(expanded) == nested
    assert expanded == [f for f in fragments if isinstance(f.parent, Node)]
    for fragment in expanded:
        assert isinstance(fragment.parent, Node)
        assert fragment.parent.node_type in (NodeType.NICKNAME, NodeType.FRAGMENT)

    assert sum(len(f.nodes) for f in fragments) == len(doc.find(Node)) == node_count
    assert sum(len(f.bonds) for f in fragments) == len(doc.find(Bond)) == bond_count
    for fragment in fragments:
        for node in fragment.nodes:
            assert node.parent is fragment
            assert node.position == Point2D(*map(float, node.raw_attributes["p"].split()))
            _check_links(node, "BondOrdering", *node.bond_ordering)
        for bond in fragment.bonds:
            assert bond.begin.parent is bond.end.parent is fragment
            _check_links(bond, "B", bond.begin)
            _check_links(bond, "E", bond.end)
            _check_links(bond, "BondCircularOrdering", *bond.bond_circular_ordering)
            _check_links(bond, "CrossingBonds", *bond.crossing_bonds)


@pytest.mark.parametrize(
    "source, steps_per_scheme, graphics, arrows",
    [(S27, [1, 1, 2, 1], 37, 25), (S31, [1, 1, 1, 1, 1], 25, 24)],
    ids=["S27", "S31"],
)
def test_reaction_steps_link_legacy_graphics_to_modern_arrows(
    source: Path, steps_per_scheme: list[int], graphics: int, arrows: int
) -> None:
    doc = CDXMLDocument.from_file(source)
    page = doc.pages[0]
    assert len(page.graphics) == graphics
    assert len(page.arrows) == arrows
    assert [len(s.reaction_steps) for s in page.reaction_schemes] == steps_per_scheme
    for scheme in page.reaction_schemes:
        for step in scheme.reaction_steps:
            _check_links(step, "ReactionStepReactants", *step.reactants)
            _check_links(step, "ReactionStepProducts", *step.products)
            _check_links(step, "ReactionStepArrows", *step.arrows)
            _check_links(
                step, "ReactionStepObjectsAboveArrow", *step.reaction_step_objects_above_arrow
            )
            _check_links(
                step, "ReactionStepObjectsBelowArrow", *step.reaction_step_objects_below_arrow
            )
            (legacy,) = step.arrows
            assert isinstance(legacy, Graphic) and isinstance(legacy.superseded_by, Arrow)

    paired: list[Arrow] = []
    for graphic in page.graphics:
        if "SupersededBy" not in graphic.raw_attributes:
            continue
        arrow = graphic.superseded_by
        assert isinstance(arrow, Arrow)
        _check_links(graphic, "SupersededBy", arrow)
        assert arrow.head_3d == Point3D(*map(float, arrow.raw_attributes["Head3D"].split()))
        assert arrow.tail_3d == Point3D(*map(float, arrow.raw_attributes["Tail3D"].split()))
        paired.append(arrow)
    assert len(paired) == arrows and set(paired) == set(page.arrows)


def test_s27_brackets_and_shaded_bond_regions() -> None:
    doc = CDXMLDocument.from_file(S27)
    groups = doc.pages[0].bracketed_groups
    assert len(groups) == 4
    for group in groups:
        members = group.bracketed_object_ids
        _check_links(group, "BracketedObjectIDs", *members)
        assert len(members) == 34
        fragment = members[0].parent
        assert isinstance(fragment, Fragment)
        assert set(members) == set(fragment.nodes)
        assert len(group.bracket_attachments) == 2
        for attachment in group.bracket_attachments:
            bracket = attachment.graphic_id
            _check_links(attachment, "GraphicID", bracket)
            assert isinstance(bracket, Graphic) and bracket.graphic_type is GraphicType.BRACKET

    areas = doc.find(ColoredMolecularArea)
    assert [area.id for area in areas] == [104198, 104205]
    for area in areas:
        assert area.xml_tag == "ColoredMolecularArea"
        assert area.id is not None and doc.get(ColoredMolecularArea, area.id) is area
        assert isinstance(area.parent, Fragment)
        assert area.parent.colored_molecular_areas.all() == [area]
        assert area.bgcolor == 12 and area.bgcolor_resource is doc.colors[10]
        bonds = area.basis_objects
        _check_links(area, "BasisObjects", *bonds)
        assert len(bonds) == len(set(bonds)) == 8
        assert all(isinstance(bond, Bond) and bond.parent is area.parent for bond in bonds)


def test_s27_convert_lowercase_areas_and_edit_color_without_changing_other_content(
    tmp_path: Path,
) -> None:
    expected = _source_tree(S27)
    legacy = _source_tree(S27)
    for area in legacy.iter("ColoredMolecularArea"):
        area.tag = "coloredmoleculararea"
    doc = CDXMLDocument.from_string(etree.tostring(legacy))
    _assert_document(doc, legacy)
    assert doc.normalize_chemdraw_tags() == 2
    _assert_document(doc, expected)

    first, second = doc.find(ColoredMolecularArea)
    first.bgcolor_resource = doc.colors[2]
    assert first.bgcolor == 4 and second.bgcolor == 12
    (edited,) = expected.xpath("//ColoredMolecularArea[@id='104198']")
    edited.set("bgcolor", "4")
    output = tmp_path / S27.name
    doc.to_file(output)
    restored = CDXMLDocument.from_file(output)
    _assert_document(restored, expected)
    assert restored.normalize_chemdraw_tags() == 0


def test_s31_legend_and_mixed_font_transition_state() -> None:
    doc = CDXMLDocument.from_file(S31)
    legend = doc.get(Graphic, 63929)
    assert legend is not None and legend.graphic_type is GraphicType.RECTANGLE
    assert legend.rectangle_type == "RoundEdge Dashed" and legend.corner_radius == 600
    label = doc.get(Text, 86602)
    assert label is not None and label.plain_text == "5TSKa1-2"
    arial, symbol = doc.fonts
    assert (arial.name, symbol.name) == ("Arial", "Symbol")
    # Symbol renders the stored 'a' as alpha. The face flags distinguish super/subscripts.
    assert [(run.content, run.font_resource, run.face) for run in label.runs] == [
        ("5", arial, 65),
        ("TS", arial, 1),
        ("K", arial, 33),
        ("a", symbol, 65),
        ("1-2", arial, 33),
    ]


@pytest.mark.parametrize(
    "source, labels",
    [
        (
            S27,
            {
                49566: ("0.0", 0),
                67846: ("22.7", 0),
                67890: ("-4.0", 0),
                67847: ("21.3", 0),
                80890: ("30.8", 4),
                80899: ("27.9", 8),
                62873: ("-0.4", 0),
            },
        ),
        (
            S31,
            {
                51004: ("0.0", 0),
                51180: ("22.4", 8),
                51010: ("3.2", 8),
                82148: ("24.0", 8),
                51182: ("23.2", 4),
                82156: ("8.1", 4),
                82168: ("23.4", 4),
                74960: ("23.6", 0),
                51024: ("7.6", 0),
                55533: ("25.5", 0),
                82236: ("-1.1", 0),
            },
        ),
    ],
    ids=["S27", "S31"],
)
def test_printed_energy_labels_and_path_colors(
    source: Path, labels: dict[int, tuple[str, int]]
) -> None:
    doc = CDXMLDocument.from_file(source)
    red, blue = doc.colors[2], doc.colors[6]
    assert (red.r, red.g, red.b) == (1, 0, 0)
    assert (blue.r, blue.g, blue.b) == (0, 0, 1)
    resources = {0: BuiltinColor.BLACK, 4: red, 8: blue}
    for text_id, (value, color) in labels.items():
        text = doc.get(Text, text_id)
        assert text is not None and text.parent is doc.pages[0]
        (run,) = text.runs
        assert (run.content, run.color) == (value, color)
        assert run.color_resource is resources[color]
        assert run.font_resource is doc.fonts[0]


@pytest.mark.parametrize(
    "source, text_id, graphic_id, legacy_angle, arrow_id, angle",
    [(S27, 80890, 104144, -90, 104219, -104.3), (S31, 51180, 87185, 90, 87242, 73.2)],
    ids=["S27", "S31"],
)
def test_edit_label_and_fractional_angle_leaves_all_other_xml_untouched(
    source: Path,
    text_id: int,
    graphic_id: int,
    legacy_angle: int,
    arrow_id: int,
    angle: float,
    tmp_path: Path,
) -> None:
    doc = CDXMLDocument.from_file(source)
    doc.auto_layout = False  # Only the two requested XML values should change here.
    text = doc.get(Text, text_id)
    graphic = doc.get(Graphic, graphic_id)
    assert text is not None and graphic is not None
    arrow = graphic.superseded_by
    assert isinstance(arrow, Arrow) and arrow.id == arrow_id
    assert graphic.angular_size == legacy_angle and arrow.angular_size == angle
    text.runs[0].content += "0"
    arrow.angular_size = 72.5

    expected = _source_tree(source)
    (run,) = expected.xpath(f"//t[@id='{text_id}']/s")
    run.text += "0"
    (arc,) = expected.xpath(f"//arrow[@id='{arrow_id}']")
    arc.set("AngularSize", "72.5")
    _assert_document(doc, expected)
    output = tmp_path / source.name
    doc.to_file(output)
    restored = CDXMLDocument.from_file(output)
    _assert_document(restored, expected)
    saved_label = restored.get(Text, text_id)
    assert saved_label is not None and saved_label.plain_text == run.text
    legacy = restored.get(Graphic, graphic_id)
    assert legacy is not None and legacy.angular_size == legacy_angle
    assert isinstance(legacy.superseded_by, Arrow)
    assert legacy.superseded_by.angular_size == 72.5


@pytest.mark.parametrize(
    "source, old_id, incoming",
    [
        pytest.param(
            S27,
            80945,
            {81773: "E", 81780: "B", 81783: "E", 104252: "BracketedObjectIDs"},
            id="S27-bracketed-node",
        ),
        # Only the shaded region refers to 90452. Bond 103904 also occurs in two orderings.
        pytest.param(S27, 90452, {104198: "BasisObjects"}, id="S27-shaded-bond"),
        pytest.param(
            S27,
            103904,
            {
                104205: "BasisObjects",
                103903: "BondCircularOrdering",
                103905: "BondCircularOrdering",
            },
            id="S27-shaded-ordered-bond",
        ),
        pytest.param(S31, 82027, {82173: "CrossingBonds"}, id="S31-crossing-bond"),
        pytest.param(S31, 87184, {87266: "ReactionStepArrows"}, id="S31-step-graphic"),
    ],
)
def test_rename_updates_only_inbound_links_and_keeps_delete_protection(
    source: Path, old_id: int, incoming: dict[int, str]
) -> None:
    doc = CDXMLDocument.from_file(source)
    target = doc.get(old_id)
    assert target is not None
    new_id = 200000
    doc.rename_id(target, new_id)
    assert doc.get(new_id) is target

    # Build the expected changes without consulting the library's reference index.
    expected = _source_tree(source)
    (renamed,) = expected.xpath(f"//*[@id='{old_id}']")
    renamed.set("id", str(new_id))
    for referrer, name in incoming.items():
        (element,) = expected.xpath(f"//*[@id='{referrer}']")
        tokens = element.attrib[name].split()
        tokens[tokens.index(str(old_id))] = str(new_id)
        element.set(name, " ".join(tokens))

    for current in (doc, CDXMLDocument.from_string(doc.to_string())):
        assert current.get(old_id) is None
        renamed_target = current.get(new_id)
        assert renamed_target is not None
        refs = current.references_to(renamed_target)
        assert {ref.source for ref in refs} == {current.get(key) for key in incoming}
        assert all(ref.target_id == new_id for ref in refs)
        with pytest.raises(ObjectDeletionError) as error:
            current.delete(renamed_target)
        assert error.value.target_id == new_id
        assert set(error.value.references) == set(refs)
        assert current.get(new_id) is renamed_target
        assert current.references_to(renamed_target) == refs
        _assert_document(current, expected)


@pytest.mark.parametrize(("path", "count", "shifted"), [(S27, 439, 274), (S31, 445, 287)])
def test_move_unused_color_preserves_every_explicit_rgb_after_reload(
    path: Path, count: int, shifted: int
) -> None:
    def links(tree: etree.ElementTree) -> list[tuple[int, tuple[str, ...]]]:
        palette = [
            tuple(row.attrib[channel] for channel in ("r", "g", "b")) for row in tree.iter("color")
        ]
        result = []
        for element in tree.iter():
            for name in ("color", "bgcolor"):
                if name in element.attrib:
                    index = int(element.attrib[name])
                    rgb = palette[index - 2] if index >= 2 else (str(index),)
                    result.append((index, rgb))
        return result

    original = _source_tree(path)
    before = links(original)
    assert len(before) == count and all(index != 5 for index, _ in before)
    doc = CDXMLDocument.from_file(path)
    yellow = doc.colors[3]
    doc.move_color(yellow, 12)
    assert doc.colors[-1] is yellow
    restored = CDXMLDocument.from_string(doc.to_string())
    assert not restored.validate().issues
    after = links(restored.tree)
    assert sum(x != y for x, y in zip(before, after, strict=True)) == shifted
    assert [rgb for _, rgb in before] == [rgb for _, rgb in after]
    doc.move_color(yellow, 5)
    _assert_document(doc, original)


@pytest.mark.parametrize("path", (S27, S31))
def test_batch_insert_reload_and_remove_restores_original_drawing(path: Path) -> None:
    doc = CDXMLDocument.from_file(path)
    fragment = max(doc.find(Fragment), key=lambda item: len(item.nodes))
    before = doc.to_string()
    old_nodes, old_bonds, arrows = doc.find(Node), doc.find(Bond), doc.find(Arrow)

    nodes = fragment.nodes.create_many({"element": 6, "position": (i * 2, 20)} for i in range(64))
    bonds = fragment.bonds.create_many(
        {"begin": a, "end": b} for a, b in zip(nodes[:-1], nodes[1:], strict=True)
    )
    assert len(doc.find(Node)) == len(old_nodes) + 64
    assert len(doc.find(Bond)) == len(old_bonds) + 63
    assert doc.find(Arrow) == arrows
    assert not doc.validate().issues
    edited = doc.to_string()
    with pytest.raises(ObjectDeletionError):
        doc.delete(nodes[0])
    with pytest.raises(MutationError):
        fragment.nodes.create_many([{"element": 6}, {"id": old_nodes[-1].id}])
    assert doc.to_string() == edited

    restored = CDXMLDocument.from_string(edited)
    assert not restored.validate().issues
    for bond in bonds:
        saved = restored.get(Bond, bond.id)
        assert saved is not None
        assert saved.begin is restored.get(Node, bond.begin.id)
        assert saved.end is restored.get(Node, bond.end.id)
        doc.delete(bond)
    for node in nodes:
        doc.delete(node)
    assert doc.find(Node) == old_nodes and doc.find(Bond) == old_bonds
    assert doc.to_string() == before
    _assert_document(doc, _source_tree(path))


@pytest.mark.parametrize("path", (S27, S31))
def test_reused_coordinate_and_reactant_buffers_keep_each_step_distinct(path: Path) -> None:
    doc = CDXMLDocument.from_file(path)
    before = doc.to_string()
    first, second = doc.pages[0].fragments[:2]
    points = [node.position for node in doc.find(Node)[:3]]
    assert len(set(points)) == 3

    def coordinates():
        xy = []
        for point in points:
            xy[:] = [point.x, point.y]
            yield {"position": xy}

    def reactants():
        targets = []
        for fragment in (first, second):
            targets[:] = [fragment]
            yield {"reactants": targets}

    nodes = first.nodes.create_many(coordinates())
    steps = doc.reaction_schemes[0].reaction_steps.create_many(reactants())
    saved = CDXMLDocument.from_string(doc.to_string())
    assert [saved.get(Node, n.id).position for n in nodes] == points
    for step, fragment in zip(steps, (first, second), strict=True):
        assert saved.get(step.id).reactants == (saved.get(fragment.id),)
    assert not saved.validate().issues
    for item in [*steps, *nodes]:
        doc.delete(item)
    assert doc.to_string() == before
