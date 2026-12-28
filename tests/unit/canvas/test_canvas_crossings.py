"""The current network owns the broad phase. Reconnect only the affected strokes."""

from __future__ import annotations

from collections import Counter

import pytest

from cdxml_om import Bond
from cdxml_om.canvas import Atom, Canvas
from cdxml_om.core.fields import RefListField
from cdxml_om.geometry.structure.crossings import Crossing


@pytest.mark.parametrize("size", [10, 100, 1000])
def test_reading_crossing_relationships_tracks_incident_bonds_only(size, monkeypatch):
    nodes = "".join(f'<n id="{i}" p="{10 * i} 50"/>' for i in range(1, size + 1))
    edges = "".join(f'<b id="{i + size}" B="{i}" E="{i + 1}"/>' for i in range(1, size))
    canvas = Canvas.from_string(
        f"<CDXML><page><fragment>{nodes}{edges}</fragment></page></CDXML>", unit="pt"
    )
    canvas.to_svg()
    mid = size // 2 + 1
    calls = Counter()
    original = RefListField.__get__
    interval = Crossing.interval

    def access(field, obj, owner=None):
        if isinstance(obj, Bond) and field is Bond.crossing_bonds:
            calls[obj.id] += 1
        return original(field, obj, owner)

    def intersect(segment, *args):
        calls["geometry"] += 1
        return interval(segment, *args)

    with monkeypatch.context() as hooks:
        hooks.setattr(RefListField, "__get__", access)
        hooks.setattr(Crossing, "interval", intersect)
        canvas.get(mid).translate(1, 5)
        canvas.layout()
    assert set(calls) <= {mid - 1 + size, mid + size}
    assert sum(calls.values()) <= 2


@pytest.mark.parametrize("reopen", [True, False])
@pytest.mark.parametrize("length", [80, 25000])
@pytest.mark.parametrize("start", [-80, 32])
def test_crossings_move_across_cells_and_large_bonds_keep_their_full_extent(start, length, reopen):
    c = Canvas(unit="pt")
    molecule = c.add_page(width=500, height=160).molecule()
    a, b, x, y = [
        molecule.atom("C", at=point)
        for point in [(start, 32), (start + length, 32), (start - 60, 16), (start - 60, 48)]
    ]
    molecule.bond(a, b)
    molecule.bond(x, y)
    c.to_svg()
    if reopen:
        c = Canvas.from_string(c.to_cdxml(), unit="pt")
        a, b, x, y = c.find(Atom)

    for offset in (10, length - 10, length + 50, length // 2, -45):
        x.position = (start + offset, 16)
        y.position = (start + offset, 48)
        doc = c.to_document()
        first, second = tuple(doc.find(Bond))
        if 0 < offset < length:
            assert first.crossing_bonds == (second,)
            assert second.crossing_bonds == (first,)
        else:
            assert not first.crossing_bonds and not second.crossing_bonds
        assert c.to_svg() == Canvas.from_string(doc.to_string()).to_svg()


def test_move_outside_an_old_one_way_crossing():
    source = (
        '<CDXML><page><fragment><n id="1" p="0 0"/><n id="2" p="20 20"/>'
        '<n id="3" p="20 0"/><n id="4" p="0 20"/>'
        '<b id="5" B="1" E="2" CrossingBonds="6"/><b id="6" B="3" E="4"/>'
        "</fragment></page></CDXML>"
    )
    c = Canvas.from_string(source, unit="pt")
    c.get(3).translate(120, 0)
    c.get(4).translate(120, 0)
    assert all(not b.crossing_bonds for b in c.to_document().find(Bond))


def _crosses(a, b, c, d):
    """Independent strict-interior intersection test using oriented triangle areas."""

    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


@pytest.mark.parametrize("reopen", [True, False])
def test_incremental_crossings_against_all_pairs_including_rollback(monkeypatch, reopen):
    from random import Random

    from cdxml_om.canvas.adapters.roles import Relations

    random = Random(713)
    canvas = Canvas(unit="pt")
    molecule = canvas.add_page(width=480, height=400).molecule()

    def point():
        return random.randrange(-96, 480), random.randrange(-96, 400)

    for _ in range(18):
        molecule.bond(molecule.atom("C", at=point()), molecule.atom("C", at=point()))
    canvas.to_svg()
    if reopen:
        canvas = Canvas.from_string(canvas.to_cdxml(), unit="pt")

    def refuse(self):
        raise RuntimeError("discard this revision")

    for step in range(16):
        for atom in random.sample(canvas.find(Atom), 3):
            atom.position = point()
        if step in (4, 10):
            with monkeypatch.context() as hooks:
                hooks.setattr(Relations, "finish", refuse)
                with pytest.raises(RuntimeError, match="discard this revision"):
                    canvas.layout()
        doc = canvas.to_document()
        links = {
            bond: tuple((n.position.x, n.position.y) for n in (bond.begin, bond.end))
            for bond in doc.find(Bond)
        }
        for one, segment in links.items():
            expected = {two for two, pair in links.items() if _crosses(*segment, *pair)}
            assert set(one.crossing_bonds) == expected
        assert Canvas.from_string(doc.to_string()).to_svg() == canvas.to_svg()
