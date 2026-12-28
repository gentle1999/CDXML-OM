"""A point edit after an inherited motion must not expand the entire drawing."""

from contextlib import nullcontext

import pytest
from tests.unit.geometry.test_control_dependencies import track
from tests.unit.geometry.test_sparse_geometry import molecules
from tests.unit.observation.native.test_native_pending_work import chain, check_output

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.geometry.operations.local import LocalControl
from cdxml_om.geometry.page.selection import Contents
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.engine import Solver


def _group(count=12):
    return CDXMLDocument.from_string(
        '<CDXML><page><group id="10"><group id="11">'
        f"{molecules(count)}</group></group></page></CDXML>"
    )


@pytest.mark.parametrize("transaction", [True, False])
@pytest.mark.parametrize("kind", ["translate", "position", "field"])
@pytest.mark.parametrize(
    "pose,wanted",
    [
        ({"offset": (11, 5)}, Point2D(13, 8)),
        ({"degrees": 90}, Point2D(0, 1)),
        ({"factor": 1.5}, Point2D(2, 4)),
    ],
)
def test_point_read_leaves_the_moved_subtree_for_its_next_ink_consumer(
    monkeypatch, transaction, kind, pose, wanted
):
    doc = _group()
    doc.to_svg(strict=True)
    atom = doc.get(1)
    with doc.transaction() if transaction else nullcontext():
        with monkeypatch.context() as hooks:
            work = track(
                hooks,
                (LocalControl, "project"),
                (Solver, "_publish"),
                (Contents, "indexed"),
                (Network, "rebuild"),
            )
            doc.get(10).geometry.transform(origin=(0, 0), **pose)
            if kind == "translate":
                atom.geometry.translate(2, 1)
            elif kind == "position":
                atom.geometry.position = wanted
            else:
                atom.position = wanted
            assert atom.position == atom.geometry.position == wanted
            assert work[LocalControl] <= 2
            assert work[Solver] == 1
            assert not work[Contents] and not work[Network]
            assert doc.pages[0] in doc._fields.layout.model.drawing._moved
    check_output(doc)


@pytest.mark.parametrize("prior", [False, True])
@pytest.mark.parametrize("boundary", ["flush", "evict", "paint", "rollback", "translate"])
def test_a_late_local_origin_reads_the_original_controls_even_after_repeated_edits(prior, boundary):
    def write(freeze):
        doc = _group(4)
        parent, nested, atom = doc.get(10), doc.get(11), doc.get(1)
        scopes = parent, nested, atom.parent
        if prior:
            atom.geometry.translate(-3, 4)
        parent.geometry.transform(origin=(4, 7), degrees=33, factor=1.25)
        if freeze:
            for scope in scopes:
                _ = scope.geometry.local_space
        atom.geometry.translate(2, 1)
        atom.geometry.position = (-6, 17)
        assert atom.position == Point2D(-6, 17)
        if boundary == "flush":
            doc.flush()
        elif boundary == "evict":
            doc.clear_geometry_cache()
        elif boundary == "paint":
            doc.to_svg(strict=True)
        elif boundary == "rollback":
            with doc.transaction() as tx:
                doc.get(2).geometry.translate(-50, 4)
                tx.flush()
                _ = parent.geometry.local_space
                tx.rollback()
        else:
            nested.geometry.translate(-11, 9)
        atom.geometry.translate(4, 12)
        doc.clear_geometry_cache()
        centers = tuple(scope.geometry.local_space.origin for scope in scopes)
        atom.geometry.relative_position = (5, 8)
        return centers, atom.position, check_output(doc)

    assert write(False) == write(True)


@pytest.mark.parametrize("warm", [True, False])
@pytest.mark.parametrize("abort", [True, False])
def test_a_transaction_point_read_can_defer_an_unmeasured_contact_graph(monkeypatch, warm, abort):
    doc = chain(24, contact=35, warm=warm)
    atom, peer = doc.get(1), doc.get(2)
    with doc.transaction() as tx:
        with monkeypatch.context() as hooks:
            calls = track(
                hooks,
                (LocalControl, "project"),
                (Network, "add_node"),
                (Contents, "indexed"),
            )
            atom.parent.parent.geometry.rotate(90, origin=(0, 0))
            doc.geometry(atom, peer).translate(10, 0)
            assert atom.position == Point2D(-30, 25)
            assert peer.position == Point2D(-30, 50)
            assert calls[LocalControl] <= 2 and not calls[Network] and not calls[Contents]
        if abort:
            tx.rollback()
    assert not doc._fields.layout._links
    assert doc.get(902).crossing_bonds == (() if abort else (doc.get(1002),))
    check_output(doc)


@pytest.mark.parametrize("fail", [True, False])
def test_contact_commit_flushes_both_hosts_and_abort_restores_the_older_one(monkeypatch, fail):
    def pair(start):
        return (
            f'<fragment id="{start}"><n id="{start + 1}" p="25 40"/>'
            f'<n id="{start + 2}" p="50 40"/><b id="{start + 3}" B="{start + 1}" '
            f'E="{start + 2}"/><n id="{start + 4}" p="35 20"/>'
            f'<n id="{start + 5}" p="35 35"/><b id="{start + 6}" B="{start + 4}" '
            f'E="{start + 5}" Z="2"/></fragment>'
        )

    doc = CDXMLDocument.from_string(f"<CDXML><page>{pair(10)}{pair(20)}</page></CDXML>")
    first, old = doc.get(10), doc.get(20)
    doc.geometry(doc.get(21), doc.get(22)).translate(0, -10)
    assert doc.get(21).position == Point2D(25, 30)
    links = doc._fields.layout._links
    assert set(links._cold) == {old}

    def reject(*args, **kwargs):
        raise ValueError("measurement failed after the point read")

    failure = pytest.raises(MutationError, match="crossing projection") if fail else nullcontext()
    with monkeypatch.context() as hooks, failure, doc.transaction():
        doc.geometry(doc.get(11), doc.get(12)).translate(0, -10)
        assert doc.get(11).position == Point2D(25, 30)
        assert set(links._cold) == {first, old}
        if fail:
            hooks.setattr(Network, "add_node", reject)
    assert set(links._cold) == ({old} if fail else set())
    assert doc.get(11).position == Point2D(25, 40 if fail else 30)
    assert doc.get(16).crossing_bonds == (() if fail else (doc.get(13),))
    assert doc.get(26).crossing_bonds == (doc.get(23),)
    check_output(doc)
