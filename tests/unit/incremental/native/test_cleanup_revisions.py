"""Cleaning a stored label follows the graph and rules at the motion revision."""

from contextlib import nullcontext

import pytest
from tests.unit.geometry.test_cleanup_dependencies import oxygen, reaction
from tests.unit.geometry.test_control_dependencies import track

from cdxml_om import CDXMLDocument, Point2D
from cdxml_om.geometry.structure.network import Network
from cdxml_om.layout.engine import Solver
from cdxml_om.layout.followers import labels
from cdxml_om.layout.logical import LogicalGeometry


def _source(remote):
    if remote:
        doc = reaction()
        doc.get(201).needs_clean = False
        return doc
    return CDXMLDocument.from_string(
        '<CDXML><page><fragment id="100">'
        '<n id="101" p="10 10" xyz="10 10 1"/><n id="102" p="30 10"/>'
        '<b id="103" B="101" E="102"/>'
        f"{oxygen(201, flag='')}</fragment></page></CDXML>"
    )


def _snapshot(doc):
    xml = doc.to_string()
    reopened = CDXMLDocument.from_string(xml)
    views = tuple(doc.to_svg(page=i + 1, strict=True) for i in range(len(doc.pages)))
    assert views == tuple(reopened.to_svg(page=i + 1, strict=True) for i in range(len(doc.pages)))
    return xml, views


def _move(doc, mode, n):
    atom = doc.get(101)
    if mode == "field":
        atom.position = (14 + n, 19)
    elif mode == "handle":
        doc.get(103).geometry.tail = (14 + n, 19)
    elif mode == "shift":
        atom.geometry.translate(1, 2)
    elif mode == "group":
        doc.get(110).geometry.translate(1, 2)
    else:
        atom.geometry.position = (14 + n, 19)


@pytest.mark.parametrize("remote", [True, False])
@pytest.mark.parametrize("mode", ["field", "point", "handle", "shift"])
@pytest.mark.parametrize("transaction", [True, False])
def test_later_activation_cannot_enlist_an_older_motion(mode, remote, transaction, monkeypatch):
    actual, expected = _source(remote), _source(remote)
    _move(expected, mode, 1)
    expected.flush()
    expected.get(201).needs_clean = True
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"), (labels, "_center_symbol"))
        with actual.transaction() if transaction else nullcontext():
            _move(actual, mode, 1)
            actual.get(201).needs_clean = True
            assert actual.layout_pending and not calls
            assert actual.get(202).position == Point2D(44, 13.9)
            assert actual.layout_pending and not calls
            actual.flush()
            assert calls[labels] == 0
        assert calls[Solver] == 1
    assert _snapshot(actual) == _snapshot(expected)
    for doc in actual, expected:
        _move(doc, mode, 2)
        assert doc.get(202).position == Point2D(46, 13.9)
    assert _snapshot(actual) == _snapshot(expected)


@pytest.mark.parametrize("mode", ["group", "handle", "shift"])
@pytest.mark.parametrize("add", ["switch", "create"])
def test_a_new_remote_constraint_has_no_retroactive_effect(mode, add):
    def edit(step):
        doc = _source(True)
        if add == "create":
            doc.delete(doc.get(202))
            doc.get(201).needs_clean = True
        _move(doc, mode, 1)
        if step:
            doc.flush()
        if add == "create":
            label = doc.get(201).texts.create(position=(44, 13.9), bounding_box=(44, 6, 52, 15))
            label.runs.create(content="O", face=96, size=10)
        else:
            doc.get(201).needs_clean = True
            label = doc.get(202)
        doc.flush()
        assert label.position == Point2D(44, 13.9)
        _move(doc, mode, 2)
        doc.flush()
        assert label.position == Point2D(46, 13.9)
        return _snapshot(doc)

    assert edit(False) == edit(True)


@pytest.mark.parametrize("mode", ["field", "point", "handle", "shift"])
@pytest.mark.parametrize("transaction", [True, False])
def test_one_stationary_partner_needs_one_centering_pass(mode, transaction, monkeypatch):
    actual, expected = reaction(), reaction()
    for page in (1, 2):
        actual.to_svg(page=page, strict=True)
    for i in range(12):
        _move(expected, mode, i)
        expected.flush()
    with monkeypatch.context() as hooks:
        calls = track(
            hooks, (Solver, "_publish"), (Network, "__init__"), (labels, "_center_symbol")
        )
        with actual.transaction() if transaction else nullcontext():
            for i in range(12):
                _move(actual, mode, i)
            assert not calls
            assert actual.get(202).position == Point2D(46, 13.9)
            actual.to_string()
        assert calls[Solver] == calls[labels] == 1
        assert calls[Network] == 2  # one graph per affected page
    assert _snapshot(actual) == _snapshot(expected)


@pytest.mark.parametrize("mode", ["field", "point", "handle"])
def test_an_excursion_and_return_keep_the_first_real_cleanup(mode, monkeypatch):
    actual, expected = reaction(), reaction()

    def edit(doc, flush):
        for i in range(10):
            _move(doc, mode, i)
            if flush:
                doc.flush()
        if mode == "field":
            doc.get(101).position = (10, 10)
        else:
            doc.get(101).geometry.position = (10, 10)
        doc.flush()

    edit(expected, True)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"))
        edit(actual, False)
        assert calls[Solver] == 2
    assert actual.get(202).position == Point2D(46, 13.9)
    assert _snapshot(actual) == _snapshot(expected)


@pytest.mark.parametrize("mode", ["field", "point", "shift"])
@pytest.mark.parametrize("transaction", [True, False])
def test_remote_cleanup_does_not_force_intermediate_point_trials(mode, transaction, monkeypatch):
    def edit(doc, *, step):
        readings = []
        for i in range(12):
            _move(doc, mode, i)
            if step:
                doc.flush()
            atom = doc.get(102)
            if mode == "field":
                atom.position = (55 + i, 11)
            elif mode == "shift":
                atom.geometry.translate(0.5, -0.25)
            else:
                atom.geometry.position = (55 + i, 11)
            if step:
                doc.flush()
            if i in (3, 7, 11):
                readings.append((doc.get(101).position, doc.get(101).xyz))
        return readings

    actual, expected = reaction(), reaction()
    readings = edit(expected, step=True)
    for page in (1, 2, 3):
        actual.to_svg(page=page, strict=True)
    with monkeypatch.context() as hooks:
        calls = track(
            hooks,
            (LogicalGeometry, "_project"),
            (Network, "__init__"),
            (Solver, "_publish"),
            (labels, "_center_symbol"),
        )
        with actual.transaction() if transaction else nullcontext():
            assert edit(actual, step=False) == readings
            assert calls[LogicalGeometry] == 3
            assert calls[Solver] == calls[Network] == calls[labels] == 0
        actual.flush()
        assert calls[Solver] == calls[labels] == 1
        assert calls[Network] == 2
    assert actual.get(202).position == Point2D(46, 13.9)
    assert actual.get(302).position == Point2D(44, 13.9)
    assert _snapshot(actual) == _snapshot(expected)
