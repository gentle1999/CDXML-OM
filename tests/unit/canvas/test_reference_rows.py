"""Ordered molecular relations and sparse intersection hints survive new identities."""

from __future__ import annotations

import pytest

from cdxml_om import Bond, CDXMLDocument, Fragment, Node
from cdxml_om.canvas import Canvas, EnergyProfile
from cdxml_om.canvas.adapters.session import Session


def projections(board):
    original = board.to_document()
    rebuilt = board.rebuild().to_document()
    for doc in (original, rebuilt, CDXMLDocument.from_string(rebuilt.to_string())):
        assert not doc.validate().errors
        yield doc


@pytest.mark.parametrize("placed", [False, True])
@pytest.mark.parametrize("explicit", [False, True])
def test_empty_ordered_rows_stay_distinct_from_optional_ones(placed, explicit):
    point = 'p="15 30"' if placed else ""
    connections = 'ConnectionOrder=""' if explicit else ""
    neighbors = 'Attachments="" BondOrdering=""' if explicit else ""
    contacts = 'BondCircularOrdering="" CrossingBonds=""' if explicit else ""
    board = Canvas.from_string(
        f"<CDXML><page><fragment {connections}>"
        f'<n id="1" {point} {neighbors}/><n id="2" p="40 30"/>'
        f'<b id="3" B="1" E="2" {contacts}/></fragment></page></CDXML>',
        unit="pt",
    )
    board.get(2).translate(3, 7)
    for doc in projections(board):
        graph = doc.pages[0].fragments[0]
        link = graph.bonds[0]
        for item, field in (
            (graph, Fragment.connection_order),
            (link.begin, Node.bond_ordering),
            (link.begin, Node.attachments),
            (link, Bond.bond_circular_ordering),
            (link, Bond.crossing_bonds),
        ):
            assert item.is_explicit(field) is explicit
            assert field.__get__(item) == ()
        assert not link.end.is_explicit(Node.bond_ordering)


@pytest.mark.parametrize("placed", [False, True])
def test_null_and_repeated_slots_bind_to_the_same_logical_targets(placed):
    point = 'p="15 30"' if placed else ""
    board = Canvas.from_string(
        '<CDXML><page><fragment ConnectionOrder="2 3 1 2">'
        f'<n id="1" {point} BondOrdering="5 0 5 0" Attachments="3 2 3"/>'
        '<n id="2" p="40 30"/><n id="3" p="45 60"/>'
        '<b id="5" B="1" E="2" BondCircularOrdering="0 6 0 6"/>'
        '<b id="6" B="2" E="3" BondCircularOrdering="5 0 5 0"/>'
        "</fragment></page></CDXML>",
        unit="pt",
    )
    board.get(2).translate(5, -7)
    for doc in projections(board):
        graph = doc.pages[0].fragments[0]
        first, second = graph.connection_order[:2]
        bridge = next(b for b in graph.bonds if b.begin is first)
        other = next(b for b in graph.bonds if b.end is first)
        terminal = other.begin
        assert graph.connection_order == (first, second, terminal, first)
        assert terminal.attachments == (second, first, second)
        assert terminal.bond_ordering == (other, None, other, None)
        assert bridge.bond_circular_ordering == (other, None, other, None)
        assert other.bond_circular_ordering == (None, bridge, None, bridge)


def _row(bonds, origin):
    if not origin.is_explicit(Bond.crossing_bonds):
        return None
    row = tuple(bonds.index(target) for target in origin.crossing_bonds)
    for target in bonds:
        matches = [
            ref
            for ref in origin.document.references_to(target)
            if ref.property_id == Bond.crossing_bonds.property_id and ref.source is origin
        ]
        assert len(matches) == int(bonds.index(target) in row)
    return row


def _check(board, *rows):
    for doc in projections(board):
        bonds = tuple(doc.find(Bond))
        assert tuple(_row(bonds, edge) for edge in bonds) == rows


@pytest.mark.parametrize("motion", ["symbol", "scale", "rotate"])
def test_non_positional_atom_changes_keep_one_way_hints_across_both_apis(motion):
    xml = (
        '<CDXML><page><fragment><n id="1" p="10 40"/><n id="2" p="100 40"/>'
        '<n id="3" p="40 20"/><n id="4" p="40 70"/>'
        '<b id="5" B="1" E="2" CrossingBonds="6 6"/><b id="6" B="3" E="4"/>'
        "</fragment></page></CDXML>"
    )
    board, native = Canvas.from_string(xml, unit="pt"), CDXMLDocument.from_string(xml)
    if motion == "symbol":
        board.get(3).symbol = "N"
        native.get(3).element = 7
    elif motion == "scale":
        board.get(3).scale(1.3)
        native.get(3).geometry.scale(1.3)
    else:
        board.get(3).rotate(32)
        native.get(3).geometry.rotate(32)
    rows = tuple(_row(tuple(native.find(Bond)), bond) for bond in native.find(Bond))
    assert rows == ((1, 1), None)
    _check(board, *rows)


@pytest.mark.parametrize(
    ("source", "original"),
    [("", None), ('CrossingBonds=""', ()), ('CrossingBonds="6 6"', (1, 1))],
)
@pytest.mark.parametrize("preview", [False, True])
def test_only_contacts_between_unchanged_endpoints_keep_their_authored_direction(
    source, original, preview
):
    board = Canvas.from_string(
        '<CDXML><page><fragment><n id="1" p="10 40"/><n id="2" p="100 40"/>'
        '<n id="3" p="40 20"/><n id="4" p="40 70"/>'
        f'<b id="5" B="1" E="2" {source}/><b id="6" B="3" E="4" CrossingBonds=""/>'
        "</fragment></page></CDXML>",
        unit="pt",
    )
    _check(board, original, ())
    driver = board.get(3)
    driver.translate(0, 30)
    if preview:
        _check(board, () if original == () else None, ())
    driver.translate(0, -20)
    _check(board, original or (1,), (0,))
    driver.translate(0, -10)
    _check(board, original, ())
    driver.molecule.translate(3.25, -1.875)
    _check(board, original, ())


@pytest.mark.parametrize("unplaced", [False, True])
def test_restored_order_includes_nonlocal_repeated_peers_and_new_local_contacts(unplaced):
    point = "" if unplaced else 'p="130 20"'
    board = Canvas.from_string(
        '<CDXML><page><fragment><n id="1" p="10 40"/><n id="2" p="100 40"/>'
        '<n id="3" p="40 20"/><n id="4" p="40 70"/>'
        '<n id="7" p="70 50"/><n id="8" p="70 70"/>'
        '<b id="5" B="1" E="2" CrossingBonds="11 6 11 6"/>'
        '<b id="6" B="3" E="4"/><b id="12" B="7" E="8"/></fragment>'
        f'<fragment><n id="9" {point}/><n id="10" p="130 70"/>'
        '<b id="11" B="9" E="10"/></fragment></page></CDXML>',
        unit="pt",
    )
    _check(board, (3, 1, 3, 1), None, None, None)
    board.get(3).translate(0, 30)
    board.get(7).translate(0, -30)
    _check(board, (3, 3, 2), None, (0,), None)
    board.get(3).translate(0, -30)
    _check(board, (3, 1, 3, 1, 2), None, (0,), None)
    board.get(7).translate(0, 30)
    _check(board, (3, 1, 3, 1), None, None, None)


def _paired_fragments(*, foreign, spanning):
    upper, right = '<n id="3" p="40 20"/>', '<n id="2" p="100 40"/>'
    edges = '<b id="5" B="1" E="2" CrossingBonds="6 6"/><b id="6" B="3" E="4" CrossingBonds=""/>'
    return (
        '<CDXML><page><group id="9"><fragment id="7">'
        f'<n id="1" p="10 40"/>{upper if spanning else right}'
        f"{edges if foreign else ''}</fragment>"
        f'<fragment id="8">{right if spanning else upper}<n id="4" p="40 70"/></fragment>'
        f"{'' if foreign else edges}</group></page></CDXML>"
    )


@pytest.mark.parametrize(
    ("motion", "args", "inverse"),
    [
        ("translate", (3.25, -1.875), (-3.25, 1.875)),
        ("rotate", (32,), (-32,)),
        ("scale", (1.3,), (1 / 1.3,)),
    ],
)
@pytest.mark.parametrize("foreign", [False, True], ids=["in-group", "in-fragment"])
@pytest.mark.parametrize("spanning", [False, True], ids=["two-local", "two-spanning"])
def test_grouped_crossings_follow_relative_motion_of_all_four_endpoints(
    foreign, spanning, motion, args, inverse
):
    xml = _paired_fragments(foreign=foreign, spanning=spanning)
    board = Canvas.from_string(xml, unit="pt")
    group, fragment = board.get(9), board.get(7)
    getattr(group, motion)(*args)
    _check(board, (1, 1), ())
    getattr(fragment, motion)(*args)
    _check(board, (1, 1), (0,))
    getattr(fragment, motion)(*inverse)
    _check(board, (1, 1), ())


def _sheet(offset, target, *, placed):
    first, last, bond = 1 + offset, 2 + offset, 5 + offset
    at = 'p="5 15"' if placed else ""
    atoms = bonds = order = ""
    if target is not None:
        a, b, other = 1 + target, 2 + target, 5 + target
        atoms = f'Attachments="{a} {b} {a}" BondOrdering="{other} 0 {bond} {other}"'
        bonds = f'CrossingBonds="{other} {other}" BondCircularOrdering="0 {other} {bond} 0 {other}"'
        order = f'ConnectionOrder="{a} {b} {a}"'
    return (
        f'<page id="{9 + offset}"><fragment id="{7 + offset}" {order}>'
        f'<n id="{first}" {at} {atoms}/><n id="{last}" p="55 40"/>'
        f'<b id="{bond}" B="{first}" E="{last}" {bonds}/></fragment></page>'
    )


@pytest.mark.parametrize("placed", [False, True], ids=["site", "atom"])
@pytest.mark.parametrize("cycle", [False, True], ids=["one-way", "cycle"])
@pytest.mark.parametrize("reverse", [False, True], ids=["later-page", "earlier-page"])
def test_cross_page_rows_bind_after_all_targets_exist(placed, cycle, reverse):
    source = _sheet(0, 10, placed=placed)
    target = _sheet(10, 0 if cycle else None, placed=placed)
    contents = target + source if reverse else source + target
    board = Canvas.from_string(f"<CDXML>{contents}</CDXML>", unit="pt")
    board.get(2).translate(3, 7)
    # A page projection made in a blank document needs the referenced page.
    mirror = Session()
    separate = mirror.solve(board.pages, page=2 if reverse else 1)
    assert mirror.stats.pages == (1, 2)
    assert board.last_layout.revision == 0
    for doc in (separate.to_document(), *projections(board)):
        start, end = reversed(doc.pages) if reverse else doc.pages
        for owner, peer in [(start, end), (end, start)] if cycle else [(start, end)]:
            one, two = owner.fragments[0], peer.fragments[0]
            bond, other = one.bonds[0], two.bonds[0]
            a, b = other.begin, other.end
            assert one.connection_order == (a, b, a)
            assert bond.begin.attachments == (a, b, a)
            assert bond.begin.bond_ordering == (other, None, bond, other)
            assert bond.crossing_bonds == (other, other)
            assert bond.bond_circular_ordering == (None, other, bond, None, other)
            assert any(ref.source is bond for ref in doc.references_to(other))


def test_blank_projection_follows_only_outgoing_transitive_dependencies():
    board = Canvas.from_string(
        "<CDXML>"
        + _sheet(0, 20, placed=True)
        + '<page id="19"><geometry id="41" BasisObjects="1"/></page>'
        + _sheet(20, None, placed=True).replace("<page ", '<page SplitterPositions="31 32" ')
        + _sheet(30, None, placed=True)
        + "</CDXML>",
        unit="pt",
    )
    # Neither the existing projection nor a fresh one needs incoming sources.
    board.get(2).translate(3, 7)
    board.get(32).translate(5, 2)
    board.to_svg(page=1)
    assert board.last_layout.pages == (1,)
    mirror = Session()
    fresh = mirror.solve(board.pages, page=1).to_document()
    assert mirror.stats.pages == (1, 3, 4)
    assert not fresh.pages[1].geometries
    one, three, four = (fresh.pages[i].fragments[0] for i in (0, 2, 3))
    assert one.bonds[0].crossing_bonds == (three.bonds[0], three.bonds[0])
    assert fresh.pages[2].splitter_positions == tuple(four.nodes)
    assert four.bonds[0].end.position.x == 60
    board.layout()
    assert board.last_layout.pages == (4,)


def _profile(*, crossing):
    board = Canvas(unit="pt")
    page = board.add_page(width=320, height=200)
    profile = page.energy_profile(width=30)
    profile.path(profile.level(at=(30, 40)), profile.level(at=(180, 150)))
    if crossing:
        profile.path(profile.level(at=(30, 150)), profile.level(at=(180, 40)))
    else:
        graph = page.molecule()
        graph.bond(graph.atom("C", at=(210, 40)), graph.atom("O", at=(240, 110)))
    return board.to_document()


@pytest.mark.parametrize("profile_source", [False, True])
def test_ordered_rows_refer_to_members_of_another_adapter_in_both_directions(profile_source):
    doc = _profile(crossing=False)

    def owners(document):
        profile, graph = document.find(Fragment)
        return (profile, graph) if profile_source else (graph, profile)

    source, target = owners(doc)
    left, right = target.nodes[0], target.nodes[-1]
    half, route = target.bonds[0], target.bonds[-1]
    link = source.bonds[0]
    source.connection_order = (right, left, right)
    link.begin.attachments = (right, left, right)
    link.begin.bond_ordering = (route, None, half, route)
    link.bond_circular_ordering = (route, None, half, route)
    link.crossing_bonds = (route, half, route)
    board = Canvas.from_document(doc, unit="pt")
    (profile,) = board.find(EnergyProfile)
    profile.levels[0].width = 40
    for restored in projections(board):
        source, target = owners(restored)
        edge = source.bonds[0]
        a, b, x, y = target.nodes[0], target.nodes[-1], target.bonds[0], target.bonds[-1]
        assert source.connection_order == edge.begin.attachments == (b, a, b)
        assert edge.begin.bond_ordering == edge.bond_circular_ordering == (y, None, x, y)
        assert edge.crossing_bonds == (y, x, y)
        assert any(ref.source is edge for ref in restored.references_to(y))


@pytest.mark.parametrize("ordered", [False, True])
@pytest.mark.parametrize("empty", [False, True])
@pytest.mark.parametrize("motion", ["translate", "rotate", "scale"])
def test_profile_contact_order_is_derived_from_moving_endpoints(ordered, empty, motion):
    source = _profile(crossing=True)
    first, second = source.find(Bond)[-2:]
    first.crossing_bonds = (second, second) if ordered else None
    second.crossing_bonds = () if empty else None
    board = Canvas.from_document(source, unit="pt")
    (profile,) = board.find(EnergyProfile)
    level = profile.levels[0]
    saved = (9, 9) if ordered else None
    reverse = () if empty else None
    arms = (None,) * 8
    if motion == "translate":
        profile.translate(3.25, -1.875)
    elif motion == "rotate":
        profile.rotate(32)
    else:
        profile.scale(1.3)
    _check(board, *arms, saved, reverse)
    level.width = 50
    _check(board, *arms, saved or (9,), (8,))
    level.width = 30
    _check(board, *arms, saved, reverse)
    level.translate(0, 130)
    _check(board, *arms, None, reverse)
    level.translate(0, -130)
    _check(board, *arms, saved, reverse)


def test_address_rollback_keeps_coincident_paths_independent(monkeypatch):
    board = Canvas.from_document(_profile(crossing=True), unit="pt")
    saved = board.to_cdxml()
    ctx = board._session._ctx
    (profile,) = board.find(EnergyProfile)
    original = profile.paths[0]
    profile.path(*original.levels)
    added = profile.paths[-1]
    before = dict(ctx._members), dict(ctx._targets)
    with monkeypatch.context() as hooks:

        def reject(*_):
            assert ctx.target(ctx.routes[added][0]) != ctx.target(ctx.routes[original][0])
            raise RuntimeError("reject appended contact")

        hooks.setattr("cdxml_om.canvas.adapters.session.accept_bindings", reject)
        with pytest.raises(RuntimeError, match="reject appended contact"):
            board.layout()
    assert (ctx._members, ctx._targets) == before
    assert added not in ctx.routes and ctx.doc.to_string() == saved
    board.layout()
    for route in (original, added):
        (edge,) = ctx.routes[route]
        assert ctx.resolve(ctx.target(edge)) is edge
    assert ctx.target(ctx.routes[added][0]) != ctx.target(ctx.routes[original][0])
    _check(board, *((None,) * 8), (9,), (8, 10), (9,))


def test_one_moved_level_needs_no_iteration_over_the_other_contact_rows(monkeypatch):
    board = Canvas.from_document(_profile(crossing=True), unit="pt")
    (profile,) = board.find(EnergyProfile)
    page = board.pages[0]
    ctx = board._session._ctx

    class IndexedOnly(dict):
        def __iter__(self):
            pytest.fail("a local contact update traversed all peers")

        keys = items = values = __iter__

    with monkeypatch.context() as hooks:
        hooks.setattr(page.crossings, "_rows", IndexedOnly(page.crossings.rows))
        hooks.setattr(page.crossings, "_peers", IndexedOnly(page.crossings._peers))
        hooks.setattr(ctx, "_members", IndexedOnly(ctx._members))
        hooks.setattr(ctx, "_targets", IndexedOnly(ctx._targets))
        profile.levels[0].translate(0, 130)
        board.layout()
        assert board.last_layout.controls == 1
        assert all(not link.crossing_bonds for link in ctx.doc.find(Bond))
