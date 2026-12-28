"""Projection, live XML handles and indexed edits share the OM's logical version."""

from __future__ import annotations

import gc
from weakref import ref

import pytest
from lxml import etree
from tests.unit.layout.test_transactions import SOURCE

from cdxml_om import CDXMLDocument, MutationError, Node, ObjectRegistry, Point2D
from cdxml_om.geometry import resolve_page

TAGGED_BOND = (
    '<CDXML BoundingBox="0 -0.3 80 20"><page><fragment id="10" BoundingBox="0 -0.3 80 20">'
    '<n id="1" p="0 0"/><n id="2" p="10 0"/><n id="8" p="80 0"/>'
    '<b id="3" B="1" E="2"><objecttag id="4" Name="x" Tracking="yes" '
    'PositioningType="offset" PositioningOffset="2 3">'
    '<t id="5" p="7 3" BoundingBox="7 0 14 5"><s>X</s></t></objecttag></b>'
    "</fragment></page></CDXML>"
)


def test_ungroup_releases_the_former_parent_of_a_measured_text_frame():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group id="4"><t id="1" p="10 30" BoundingBox="10 22 30 32">'
        "<s>ABC</s></t></group></page></CDXML>"
    )
    group, text = doc.get(4), doc.get(1)
    former = ref(group)
    text.geometry.translate(5, 4)
    doc.ungroup(group)
    del group
    doc.clear_geometry_cache()
    gc.collect()
    assert former() is None
    assert text.position == Point2D(15, 34)
    assert text.bounding_box.left == 15


@pytest.mark.parametrize("new_x", [4, 80])
def test_retargeting_an_endpoint_rebinds_its_tag_even_when_the_center_stays_put(new_x):
    doc = CDXMLDocument.from_string(TAGGED_BOND)
    first, label, replacement = doc.get(1), doc.get(5), doc.get(8)
    former = ref(first)
    first.geometry.translate(4, 0)
    replacement.position = (new_x, 0)
    assert label.position == Point2D(9, 3)
    doc.clear_geometry_cache()
    doc.get(3).begin = replacement
    assert label.position == Point2D((new_x + 10) / 2 + 2, 3)
    first.parent.nodes.remove(first)
    del first
    doc.clear_geometry_cache()
    gc.collect()
    assert former() is None
    replacement.geometry.translate(10, 0)
    assert label.position == doc.get(4).geometry.position == Point2D((new_x + 20) / 2 + 2, 3)
    assert not doc.validate().errors


@pytest.mark.parametrize("action", ["rename", "detach"])
def test_an_intentionally_dangling_bond_keeps_its_last_label_until_repair(action):
    doc = CDXMLDocument.from_string(TAGGED_BOND)
    node, label = doc.get(1), doc.get(5)
    node.geometry.translate(4, 0)
    assert label.position == Point2D(9, 3)
    doc.clear_geometry_cache()
    if action == "rename":
        doc.rename_id(node, 12, update_references=False)
    else:
        node.parent.nodes.remove(node)
    xml = doc.to_string()
    doc.clear_geometry_cache()
    assert doc.to_string() == xml
    assert label.position == Point2D(9, 3)
    assert any(issue.code == "dangling-reference" for issue in doc.validate().errors)
    if action == "detach":
        node = doc.get(10).nodes.create(position=(4, 0))
    doc.get(3).begin = node
    doc.clear_geometry_cache()
    doc.get(3).geometry.translate(3, 2)
    assert label.position == doc.get(4).geometry.position == Point2D(12, 5)
    assert not doc.validate().errors
    assert doc.to_svg(strict=True) == CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True)


def test_failed_reference_change_restores_the_label_and_its_original_drivers(monkeypatch):
    from cdxml_om.layout.scene import Scene

    doc = CDXMLDocument.from_string(TAGGED_BOND)
    first, text = doc.get(1), doc.get(5)
    first.geometry.translate(4, 0)
    saved = doc.to_string(), doc.to_svg(strict=True), doc.geometry_version
    doc.clear_geometry_cache()
    publish = Scene.publish

    def fail(scene, owner, *args):
        publish(scene, owner, *args)
        if owner is text:
            raise RuntimeError("after changing the label constraint")

    with monkeypatch.context() as m:
        m.setattr(Scene, "publish", fail)
        with pytest.raises(MutationError, match="rolled back"):
            doc.rename_id(first, 12, update_references=False)
    doc.clear_geometry_cache()
    assert saved == (doc.to_string(), doc.to_svg(strict=True), doc.geometry_version)
    assert doc.get(3).begin is first and text.position == Point2D(9, 3)
    first.geometry.translate(2, 0)
    assert text.position == Point2D(10, 3)


def test_output_projection_preserves_unknown_payload_and_validation_identity(tmp_path):
    source = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<!--pre--><?vendor first?><!DOCTYPE CDXML [<!ENTITY m "marker">]>'
        '<CDXML xmlns:v="urn:vendor"><page><fragment>'
        '<n id="1" p="1.00, 2" Vendor="old"/><n id="2" p="bad input"/>'
        '<v:extra v:mode="ignore">left&m;<![CDATA[<kept>]]><!--inside--></v:extra>'
        "</fragment></page></CDXML><!--end--><?vendor last?>"
    )
    doc = CDXMLDocument.from_string(source)
    a, b = doc.find(Node)
    original = doc.to_string()
    a.geometry.translate(3, 4)
    assert a.raw_attributes["p"] == "4.00, 6"
    assert not doc._objects.raw_exposed
    assert any(issue.element is b for issue in doc.validate().errors)
    assert doc.to_string() == original.replace('p="1.00, 2"', 'p="4.00, 6"')
    assert doc._tree.find(".//n").get("p") == "1.00, 2"
    b.position = (2, 3)
    assert not any(i.element is b for i in doc.validate().errors)
    b.geometry.translate(5, 7)
    path = tmp_path / "repaired.cdxml"
    doc.to_file(path)
    assert CDXMLDocument.from_file(path).get(Node, 2).position == Point2D(7, 10)


def test_inverse_translation_skips_copy_but_explicit_default_still_projects(monkeypatch):
    from cdxml_om.core.registry import versions

    doc = CDXMLDocument.from_string(
        '<!DOCTYPE CDXML [<!ATTLIST n p CDATA "1.0 2.0">]>'
        '<CDXML><page><fragment><n id="1" p="0 0"/><n id="2"/></fragment></page></CDXML>'
    )
    source = doc.to_string()
    atom = doc.get(1)
    atom.geometry.translate(4, 7)
    assert atom.position == Point2D(4, 7)
    atom.geometry.translate(-4, -7)
    with monkeypatch.context() as m:
        m.setattr(versions, "deepcopy", lambda _: pytest.fail("copied an unchanged tree"))
        assert doc.to_string() == source
        doc.clear_geometry_cache()
        assert doc.to_string() == source
    other = doc.get(2)
    other.position = (1, 2)
    assert '<n id="2" p="1.0 2.0"/>' in doc.to_string()
    assert "p" not in doc._tree.findall(".//n")[1].keys()


def test_sparse_projection_maps_validation_findings_through_unedited_branches():
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="0 0"/></fragment>'
        '<!--before--><?vendor page?><group><fragment><n id="2" p="bad"/>'
        + "".join(f'<n id="{i}" p="5 {i}"/>' for i in range(3, 100))
        + "</fragment></group></page></CDXML>"
    )
    doc.get(1).geometry.translate(1, 2)
    assert 'p="1 2"' in doc.to_string()
    projection = doc._fields.layout.projection._cached
    assert len(projection.original) == 2  # Only the root and one changed node.
    assert any(issue.element is doc.get(2) for issue in doc.validate().errors)
    assert len(projection.original) < 10


@pytest.mark.parametrize("entry", ["element", "tree", "objects"])
def test_raw_access_synchronizes_existing_handles_until_reindex(entry):
    doc = CDXMLDocument.from_string(SOURCE)
    atom = doc.get(Node, 11)
    atom.geometry.translate(30, 2)
    assert doc.layout_pending
    if entry == "element":
        live = atom.raw_element
        root = live.getroottree().getroot()
    else:
        tree = doc.tree if entry == "tree" else doc.objects.tree
        root = tree.getroot()
        live = tree.find(".//n")
    assert not doc.layout_pending
    assert live.get("p") == "30 2"
    atom.geometry.translate(-20, 0)
    assert live.get("p") == "10 2"
    assert doc.wrap(live) is atom
    atom.parent.nodes.create(position=(100, 10))
    assert float(root.get("BoundingBox").split()[2]) == doc.root.bounding_box.right
    live.set("p", "91 9")
    assert resolve_page(doc.pages[0])[atom].anchor == Point2D(91, 9)
    doc.reindex()
    atom.geometry.translate(1, 2)
    assert doc.layout_pending
    assert atom.position == Point2D(92, 11)
    assert doc.get(11) is atom


@pytest.mark.parametrize("exception", [RuntimeError, KeyboardInterrupt])
def test_last_xml_write_failure_also_rolls_back_live_logical_state(monkeypatch, exception):
    doc = CDXMLDocument.from_string(SOURCE)
    atom = doc.get(Node, 11)
    live = atom.raw_element
    root = doc.tree.getroot()
    original = doc.to_string()
    previous = atom.position
    version = doc.geometry_version
    update = ObjectRegistry.update_property

    def fail_late(registry, element, key):
        update(registry, element, key)
        if element is root:
            assert live.get("p") != "0 0"
            raise exception("after writing dependent crop")

    with monkeypatch.context() as m:
        m.setattr(ObjectRegistry, "update_property", fail_late)
        with pytest.raises(MutationError if exception is RuntimeError else exception):
            atom.position = (-10, 2)
    assert doc.geometry_version == version
    assert doc.to_string() == original and atom.position == previous
    assert live.get("p") == "0 0"
    assert atom.parent.bonds[0].begin is atom and doc.references_to(atom)
    atom.position = (3, 4)
    assert live.get("p") == "3.0 4.0"


def test_membership_changes_release_plans_but_detached_handles_keep_their_last_location():
    doc = CDXMLDocument.from_string(SOURCE)
    atom = doc.get(Node, 11)
    fragment = atom.parent
    atom.geometry.translate(10, 5)
    assert resolve_page(doc.pages[0])[atom].anchor == Point2D(10, 5)
    doc.to_string()
    doc.delete(fragment)
    assert atom.position == Point2D(10, 5) and doc.get(11) is None
    assert "Vendor" not in doc.to_string()
    gone = ref(atom), ref(fragment)
    del atom, fragment
    gc.collect()
    assert all(w() is None for w in gone)


def test_detaching_a_fragment_only_encodes_its_own_pending_controls(monkeypatch):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="10 20"/></fragment>'
        '<fragment><n id="2" p="40 20"/></fragment></page></CDXML>'
    )
    departing, retained = doc.find(Node)
    doc.geometry(departing, retained).translate(4, 6)
    assert doc.layout_pending
    projection = doc._fields.layout.projection
    encode = projection.attribute
    touched = []

    def record(value):
        touched.append(value.field.owner)
        return encode(value)

    monkeypatch.setattr(projection, "attribute", record)
    doc.delete(departing.parent)
    assert touched == [departing]
    assert departing.position == Point2D(14, 26)
    assert retained.position == Point2D(44, 26)
    assert doc._tree.find(".//n").get("p") == "40 20"
    assert CDXMLDocument.from_string(doc.to_string()).get(Node, 2).position == retained.position


def test_disabling_layout_materializes_previous_edits_once_before_a_single_field_patch():
    doc = CDXMLDocument.from_string(SOURCE)
    node = doc.get(Node, 11)
    node.geometry.translate(3, 5)
    doc.auto_layout = False
    assert not doc.layout_pending
    before = doc.to_string()
    node.position = (2, 4)
    assert doc.to_string() == before.replace('p="3 5"', 'p="2.0 4.0"')
    doc.auto_layout = True
    assert node.position == Point2D(2, 4)
    assert etree.tostring(doc._tree.find(".//n")).startswith(b'<n id="11" p="2.0 4.0"')


def test_interleaved_typed_and_indexed_attribute_insertions_keep_their_order():
    doc = CDXMLDocument.new()
    page = doc.pages.create()
    page.bounding_box = (1, 2, 33, 44)
    page.width_pages = 1
    page.bounds_in_parent = (0, 0, 32, 42)
    page.height_pages = 2
    before = doc.to_string()
    assert tuple(page.raw_attributes) == (
        "id",
        "BoundingBox",
        "WidthPages",
        "BoundsInParent",
        "HeightPages",
    )
    assert "BoundingBox" not in doc._tree.find("page").keys()
    assert tuple(page.raw_element.keys()) == tuple(page.raw_attributes)
    assert doc.to_string() == before


@pytest.mark.parametrize(
    "operation,immediate",
    [
        ("move", False),
        ("field", False),
        ("size", False),
        ("pen", False),
        ("caption", False),
        ("label", False),
        ("content", True),
        ("endpoint", True),
        ("insert", True),
        ("group", True),
    ],
)
def test_interrupted_solve_preserves_previously_published_state_and_indexes(
    monkeypatch, operation, immediate
):
    from cdxml_om import Bond, Fragment, Graphic, Text
    from cdxml_om.layout import Reflow

    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="0 -1 60 55" LineWidth="2"><page>'
        '<fragment id="10" BoundingBox="0 -1 60 55"><n id="1" p="0 0"/><n id="2" p="40 0"/>'
        '<n id="4" p="55 30"/><b id="3" B="1" E="2"/></fragment>'
        '<t id="7" p="5 50" BoundingBox="5 42 16 52"><s size="10">hi</s></t>'
        '<graphic id="8" GraphicType="Line" BoundingBox="10 10 35 10"/>'
        "</page></CDXML>"
    )
    node = doc.get(Node, 1)
    node.geometry.translate(-2, 1)
    original = doc.to_string()
    source = etree.tostring(doc._tree)
    before = doc.to_svg(strict=True)
    version = doc.geometry_version
    bond = doc.get(Bond, 3)
    text = doc.get(Text, 7)
    graphic = doc.get(Graphic, 8)
    fragment = doc.get(Fragment, 10)
    refs = doc.references_to(bond.end)
    target = bond.end
    apply = {
        "move": lambda: node.geometry.translate(14, 23),
        "field": lambda: setattr(node, "position", (14, 23)),
        "size": lambda: setattr(text.runs[0], "size", 24),
        "pen": lambda: setattr(graphic, "line_width", 10),
        "caption": lambda: setattr(doc.root, "caption_size", 24),
        "label": lambda: setattr(doc.root, "label_size", 24),
        "content": lambda: setattr(text.runs[0], "content", "changed"),
        "endpoint": lambda: setattr(bond, "end", doc.get(Node, 4)),
        "insert": lambda: fragment.nodes.create(position=(85, 10)),
        "group": lambda: doc.group(graphic, text),
    }[operation]
    solve = Reflow.__call__

    def interrupt(*args, **kwargs):
        solve(*args, **kwargs)
        raise KeyboardInterrupt("after solve")

    with monkeypatch.context() as m:
        m.setattr(Reflow, "__call__", interrupt)
        with pytest.raises(KeyboardInterrupt, match="after solve"):
            apply()
            assert not immediate and doc.layout_pending
            doc.to_string()
    assert not doc.layout_pending and doc.geometry_version == version
    assert doc.to_string() == original
    assert etree.tostring(doc._tree) == source
    assert doc.to_svg(strict=True) == before
    assert doc.get(Node, 1) is node and node.position == Point2D(-2, 1)
    assert doc.get(3) is bond and bond.end is target and doc.references_to(target) == refs
    assert not doc.validate().errors
    apply()
    assert doc.to_string() != original
