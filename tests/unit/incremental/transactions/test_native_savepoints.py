"""The native tree, logical inputs, indexes and retained handles roll back together."""

from itertools import product

import pytest

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.geometry.operations.controls.molecules import AtomControls

_SOURCE = (
    '<CDXML><colortable><color r="1" g="0" b="0"/><color r="0" g="1" b="0"/></colortable>'
    '<fonttable><font id="5" name="A"/><font id="6" name="B"/></fonttable>'
    '<page id="10" BoundingBox="0 0 200 120"><t id="13" p="90 30"><s font="5" color="2">x</s>'
    '<annotation Keyword="cdxml-om.level" Content="15"/></t>'
    '<fragment id="18"><n id="14" p="10 20"/><n id="15" p="30 20"/>'
    '<n id="17" p="50 22"/><b id="16" B="14" E="15"/></fragment>'
    '<graphic id="19" GraphicType="Line" BoundingBox="25 85 80 95"/></page>'
    '<page id="20"><group id="21"><arrow Visible="no" Head3D="0 0 0" Tail3D="0 40 0"/>'
    "</group></page></CDXML>"
)


def _check_links(doc, key, font, color):
    bond = doc.get(16)
    assert bond.end is doc.get(key)
    (note,) = doc.get(13).annotations
    assert note.raw_attributes["Content"] == str(key)
    run = doc.get(13).runs[0]
    assert (run.font_id, run.color) == (font, color)
    assert run.font_resource is doc.fonts[0]
    assert run.color_resource is doc.colors[color - 2]
    assert not doc.validate().errors


def _outer(doc):
    doc.get(14).geometry.translate(3, 1)
    doc.rename_id(doc.get(15), 25)
    doc.rename_font_id(doc.fonts[0], 7)
    doc.get(13).runs[0].content = "outer"


def _inner(doc):
    doc.get(14).geometry.translate(7, 2)
    doc.get(13).runs[0].content = "inner"
    doc.rename_id(doc.get(25), 35)
    doc.rename_font_id(doc.fonts[0], 8)
    doc.move_color(doc.colors[0], 3)
    doc.delete(doc.get(19))
    fragment = doc.get(18)
    created = fragment.nodes.create(position=(60, 50))
    fragment.bonds.create(begin=doc.get(17), end=created)
    return created


@pytest.mark.parametrize(
    "parent_commit,child_commit,observe", tuple(product((False, True), repeat=3))
)
def test_native_savepoints_restore_tree_reference_resource_and_position_together(
    parent_commit, child_commit, observe
):
    expected = CDXMLDocument.from_string(_SOURCE)
    if parent_commit:
        _outer(expected)
        if child_commit:
            _inner(expected)

    doc = CDXMLDocument.from_string(_SOURCE)
    assert not doc.validate().errors
    node, font, line = doc.get(15), doc.fonts[0], doc.get(19)
    nodes = doc.get(18).nodes
    with doc.transaction() as parent:
        parent_view = doc.objects.transaction
        _outer(doc)
        with doc.begin_nested() as child:
            child_view = doc.objects.transaction
            assert child_view.active and not parent_view.active
            inserted = _inner(doc)
            key = inserted.id
            if observe:
                _check_links(doc, 35, 8, 3)
                child.flush()
                assert doc.get(14).position == Point2D(20, 23)
                snapshot = doc.copy()
                held = snapshot.to_string()
                doc.clear_geometry_cache()
            if not child_commit:
                child.rollback()
        assert doc.objects.transaction is parent_view and parent_view.active
        assert not child_view.active
        child_view.close()
        assert node is doc.get(35 if child_commit else 25)
        assert font is doc.fonts[0] and len(nodes) == (4 if child_commit else 3)
        _check_links(doc, *((35, 8, 3) if child_commit else (25, 7, 2)))
        if not parent_commit:
            parent.rollback()
    assert not parent_view.active and doc.objects.transaction is None
    assert doc.to_string() == expected.to_string()
    assert doc.to_svg(strict=True) == expected.to_svg(strict=True)
    if observe:
        assert snapshot.to_string() == held
        _check_links(snapshot, 35, 8, 3)
    if parent_commit and child_commit:
        assert doc.get(key) is inserted and doc.get(19) is None
    else:
        assert doc.get(key) is None and doc.get(19) is line
        assert not doc.objects.ids.document.is_reserved(key)
        assert nodes.create(position=(4, 5)).id == key
        with pytest.raises(MutationError):
            inserted.position = (10, 20)


@pytest.mark.parametrize("action", ["commit", "rollback"])
@pytest.mark.parametrize("parent_end", ["commit", "rollback"])
def test_reservations_are_local_and_batches_do_not_cross_a_saved_boundary(action, parent_end):
    doc = CDXMLDocument.from_string(_SOURCE)
    ids = doc.objects.ids
    serial = ids.document
    parent = doc.begin()
    assert serial.allocate() == 1
    before = ids.batch()
    before.claim(4)
    child = doc.begin_nested()
    with pytest.raises(RuntimeError, match="another transaction"):
        before.claim(9)
    batch = ids.batch()
    batch.claim(5)
    assert serial.allocate() == 2
    assert doc.font_table.fonts.create(name="child").id == 1
    getattr(child, action)()
    assert not serial.is_reserved(4) and not serial.is_reserved(5)
    with pytest.raises(RuntimeError, match="another transaction"):
        batch.claim(7)
    assert serial.next_available() == (3 if action == "commit" else 2)
    assert doc.font_table.fonts.create(name="parent").id == (2 if action == "commit" else 1)
    getattr(parent, parent_end)()
    if parent_end == "rollback":
        assert serial.next_available() == 1 and len(doc.fonts) == 2
    else:
        assert serial.is_reserved(1)
        assert serial.is_reserved(2) is (action == "commit")
    with doc.transaction():
        with doc.begin_nested():
            assert serial.allocate() == (
                1 if parent_end == "rollback" else (3 if action == "commit" else 2)
            )


@pytest.mark.parametrize("failure", ["flush", "commit-after-read", "read", "explicit"])
@pytest.mark.parametrize("nested", [1, 2])
def test_failed_native_read_cannot_publish_or_poison_the_parent(failure, nested):
    doc = CDXMLDocument.from_string(_SOURCE)
    expected = CDXMLDocument.from_string(_SOURCE)
    _outer(expected)
    with doc.transaction() as root:
        _outer(doc)
        first = doc.begin_nested() if nested == 2 else root
        original = doc.to_string()
        previous = doc.geometry_version
        failed = doc.begin_nested()
        _inner(doc)
        failed.flush()
        doc.get(21).geometry.rotate(35)
        if failure == "flush":
            with pytest.raises(MutationError, match="origin"):
                failed.flush()
        else:
            with pytest.raises(MutationError, match="origin"):
                doc.to_string()
            if failure == "read":
                failed.rollback()
            else:
                if failure == "explicit":
                    with pytest.raises(MutationError, match="failed layout read"):
                        doc.begin_nested()
                with pytest.raises(MutationError, match="failed layout read"):
                    failed.commit()
        assert first.active and not failed.active and doc.in_transaction
        assert doc.geometry_version == previous
        assert doc.to_string() == original
        with doc.begin_nested():
            doc.get(14).geometry.translate(1, 2)
        if first is not root:
            first.commit()
    expected.get(14).geometry.translate(1, 2)
    assert doc.to_string() == expected.to_string()


def test_a_failed_outer_read_must_still_abort_after_savepoint_entry_is_refused():
    doc = CDXMLDocument.from_string(_SOURCE)
    original = doc.to_string()
    parent = doc.begin()
    _outer(doc)
    parent.flush()
    doc.get(21).geometry.rotate(40)
    with pytest.raises(MutationError, match="origin"):
        doc.to_string()
    with pytest.raises(MutationError, match="failed layout read"):
        doc.begin_nested()
    assert parent.active and not doc.in_nested_transaction
    with pytest.raises(MutationError, match="failed layout read"):
        parent.commit()
    assert not parent.active and doc.to_string() == original


def test_native_savepoint_creation_and_release_do_not_clone_or_drain_unrelated_work(monkeypatch):
    doc = CDXMLDocument.from_string(_SOURCE)
    group = doc.get(21)
    saved = doc.to_string()
    doc.get(14).geometry.translate(3, 4)
    revision = doc.geometry_version
    pending = tuple(doc._fields.layout.model.schedule._requests)

    def forbidden(*args, **kwargs):
        pytest.fail("a savepoint copied the document")

    with monkeypatch.context() as hook:
        hook.setattr(CDXMLDocument, "copy", forbidden)
        with doc.transaction() as tx:
            for _ in range(4):
                with doc.begin_nested():
                    group.geometry.rotate(30)
            assert doc.layout_pending
            tx.rollback()
    assert doc.geometry_version == revision and doc.layout_pending
    assert tuple(doc._fields.layout.model.schedule._requests) == pending
    assert doc.get(14).position == Point2D(13, 24)
    assert saved != doc.to_string()


@pytest.mark.parametrize("observe", ["none", "control", "page"])
@pytest.mark.parametrize("accept", [False, True])
@pytest.mark.parametrize("replace", [False, True])
def test_an_unrelated_child_never_projects_the_parents_pending_atom_twice(
    observe, accept, replace, monkeypatch
):
    doc = CDXMLDocument.from_string(
        '<CDXML><page><fragment><n id="1" p="10 10"/><n id="2" p="30 10"/>'
        '<b id="3" B="1" E="2"/></fragment></page>'
        '<page><fragment><n id="4" p="30 20"/><n id="5" p="50 20"/>'
        '<b id="6" B="4" E="5"/></fragment></page></CDXML>'
    )
    first, second, independent = (doc.get(i) for i in (1, 2, 4))
    visits = []
    place = AtomControls.place

    def placing(controls, *args, **kwargs):
        visits.append(controls.item)
        return place(controls, *args, **kwargs)

    monkeypatch.setattr(AtomControls, "place", placing)
    first.geometry.position = (15, 8)
    with doc.transaction() as root:
        second.geometry.position = (36, 11)
        for i in range(3):
            with doc.begin_nested() as child:
                independent.geometry.position = (34 + i, 18)
                if observe == "page":
                    doc.to_svg(page=2)
                elif observe == "control":
                    assert independent.position == Point2D(34 + i, 18)
                if not accept:
                    child.rollback()
        assert all(item is independent for item in visits)
        if replace:
            first.geometry.position = (19, 9)
        root.flush()
        root.flush()
    assert first.position == (Point2D(19, 9) if replace else Point2D(15, 8))
    assert second.position == Point2D(36, 11)
    assert independent.position == (Point2D(36, 18) if accept else Point2D(30, 20))
    assert visits.count(first) == visits.count(second) == 1
    assert visits.count(independent) == (int(accept) if observe == "none" else 3)
