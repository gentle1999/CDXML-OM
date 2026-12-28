"""Logical attachments cross storage groups without duplicating motion or identities."""

from math import cos, radians, sin

import pytest
from tests.exports import marked_cdxml
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Annotation, CDXMLDocument, Graphic
from cdxml_om.canvas import Atom, Canvas, Component, Group
from cdxml_om.canvas.adapters.dependencies import NONE, Relation, ports

_SOURCE = (
    '<CDXML><page id="1" BoundingBox="0 0 200 160">'
    '<group id="11"><fragment id="2"><n id="3" p="10 60"/><n id="4" p="30 60"/>'
    '<b id="5" B="3" E="4"/></fragment>'
    '<graphic id="7" GraphicType="Oval" BoundingBox="53 19 71 31"/></group>'
    '<group id="12"><graphic id="6" GraphicType="Oval" BoundingBox="18 18 28 28"/>'
    '<graphic id="8" GraphicType="Oval" BoundingBox="15 88 26 99"/></group>'
    "</page></CDXML>"
)


def _handles(board):
    first, parent, second = board.find(Component)
    return board.find(Atom)[0], parent, first, second


def _link(board, reverse=False):
    root, parent, first, second = _handles(board)
    pairs = [(parent, root), (first, parent), (second, parent)]
    for child, driver in reversed(pairs) if reverse else pairs:
        child.follow(driver)


def _agree(board):
    projection = board.flush()
    fresh = board.rebuild()
    reopened = Canvas.from_string(projection.to_cdxml(), unit="pt")
    picture = svg_without_cdxml_ids(projection.to_svg())
    for state in projection, fresh, reopened.layout(), reopened.rebuild():
        assert state.to_document().validate().is_valid
        assert svg_without_cdxml_ids(state.to_svg()) == picture
    return reopened


def _gesture(board, index, method):
    handles = _handles(board)
    target = handles[index]
    center = target.page_position
    before = [item.page_position for item in handles]
    angle = radians(15 if method == "rotate" else 0)
    zoom = 1.2 if method == "scale" else 1.0
    dx, dy = (7, 2) if method == "translate" else (0, 0)
    if method == "translate":
        target.translate(dx, dy)
    elif method == "rotate":
        target.rotate(15)
    else:
        target.scale(zoom)
    for k, (item, (x, y)) in enumerate(zip(handles, before, strict=True)):
        if k == index or index < 2 and k > index:
            u, v = x - center[0], y - center[1]
            x = center[0] + dx + zoom * (u * cos(angle) - v * sin(angle))
            y = center[1] + dy + zoom * (u * sin(angle) + v * cos(angle))
        assert item.page_position == pytest.approx((x, y))


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("method", ["translate", "rotate", "scale"])
@pytest.mark.parametrize("index", [0, 1, 2], ids=["root", "branch", "leaf"])
def test_followers_use_the_entire_driver_path_once_per_flush(reverse, method, index):
    board = Canvas.from_string(_SOURCE, unit="pt")
    with board.transaction():
        _link(board, reverse)
        for _ in range(2):
            _gesture(board, index, method)
            _agree(board)


@pytest.mark.parametrize("source", ["retained", "rebuilt"])
@pytest.mark.parametrize("storage", [0, 1])
def test_group_motion_and_later_driver_edits_survive_reopening(source, storage):
    board = Canvas.from_string(_SOURCE, unit="pt")
    _link(board, reverse=True)
    group = board.find(Group)[storage]
    group.rotate(15, origin=(0, 0))
    group.translate(6, 7)
    group.scale(1.1)
    _agree(board)
    drawing = board.layout() if source == "retained" else board.rebuild()
    resumed = Canvas.from_document(drawing.to_document(), unit="pt")
    for item, before in zip(_handles(resumed), _handles(board), strict=True):
        assert item.page_position == pytest.approx(before.page_position)
    _gesture(resumed, 0, "rotate")
    _agree(resumed)
    _gesture(resumed, 1, "scale")
    _agree(resumed)


@pytest.mark.parametrize("commit_first", [False, True])
def test_rollback_restores_follow_registrations_and_group_offsets(commit_first):
    board = Canvas.from_string(_SOURCE, unit="pt")
    if commit_first:
        _link(board)
    before = board.to_cdxml()
    original = [item.page_position for item in _handles(board)]
    board.begin()
    if not commit_first:
        _link(board, reverse=True)
    board.find(Group)[1].translate(-5, 9)
    _gesture(board, 0, "rotate")
    _agree(board)
    _gesture(board, 1, "translate")
    _agree(board)
    board.rollback()
    assert board.to_cdxml() == before
    for item, point in zip(_handles(board), original, strict=True):
        assert item.page_position == pytest.approx(point)
    if commit_first:
        _gesture(board, 0, "translate")
    else:
        _handles(board)[0].translate(8, 5)
        for item, point in zip(_handles(board)[1:], original[1:], strict=True):
            assert item.page_position == pytest.approx(point)
    _agree(board)


@pytest.mark.parametrize("change", ["self", "loop", "rebind", "same", "other-page"])
def test_invalid_drivers_and_repeated_binds_cannot_change_existing_links(change):
    board = Canvas.from_string(_SOURCE, unit="pt")
    root, branch, leaf, sibling = _handles(board)
    leaf.follow(branch)
    if change == "other-page":
        target = board.add_page(width=100, height=100).text("x", at=(10, 20))
    else:
        target = {"self": branch, "loop": leaf, "rebind": root, "same": branch}[change]
    branch.translate(4, 7)
    before = board.to_cdxml()
    point = leaf.page_position
    if change == "same":
        leaf.follow(target)
    else:
        member = leaf if change == "rebind" else branch
        with pytest.raises(ValueError, match="cycle|different driver|same page"):
            member.follow(target)
    assert board.to_cdxml() == before
    assert leaf.page_position == pytest.approx(point)
    branch.translate(4, 7)
    assert leaf.page_position == pytest.approx((point[0] + 4, point[1] + 7))
    assert sibling.page_position == pytest.approx((20.5, 93.5))
    _agree(board)


@pytest.mark.parametrize("forward", [False, True])
@pytest.mark.parametrize(
    "links",
    [
        {6: (7, 7)},
        {6: (7, 8)},
        {6: (999,)},
        {6: ("invalid",)},
        {6: (6,)},
        {6: (7,), 7: (6,), 8: (6,)},
        {6: (7,), 7: (8,), 8: (6,)},
    ],
    ids=["duplicate", "ambiguous", "missing", "invalid", "self", "pair-and-dependent", "cycle"],
)
def test_ambiguous_or_cyclic_source_links_never_bind_partial_paths(links, forward):
    def element(key):
        markers = "".join(
            f'<annotation Keyword="cdxml-om.follow" Content="{target}"/>'
            for target in links.get(key, ())
        )
        x = 12 * key
        return (
            f'<graphic id="{key}" GraphicType="Oval" BoundingBox="{x} 12 {x + 8} 28">'
            f"{markers}</graphic>"
        )

    body = "".join(element(key) for key in ((6, 7, 8) if forward else (8, 7, 6)))
    source = f'<CDXML><page id="1" BoundingBox="0 0 200 160">{body}</page></CDXML>'
    document = CDXMLDocument.from_string(source)
    before = document.to_string()
    board = Canvas.from_document(document, unit="pt")
    for item in board.find(Component):
        assert item._attachment is None
        assert item.world.zoom == 1
    assert document.to_string() == before
    assert board.to_cdxml() == marked_cdxml(document)


@pytest.mark.parametrize("target", ["anonymous", "new-text", "new-level"])
def test_follow_registration_is_published_with_its_driver_and_tracks_renames(target):
    board = Canvas.from_string(_SOURCE.replace(' id="6"', ""), unit="pt")
    _, parent, leaf, sibling = _handles(board)
    page = board.pages[0]
    before = board.to_cdxml()
    board.begin()
    leaf.follow(parent)
    assert "cdxml-om.follow" in board.flush().to_cdxml()
    board.rollback()
    assert board.to_cdxml() == before

    if target == "new-level":
        driver = page.energy_profile(width=22).level(at=(34, 48))
    elif target == "new-text":
        driver = page.text("A", at=(34, 48))
    else:
        driver = parent
    leaf.follow(driver)
    driver.translate(3, 4)
    _agree(board)
    ctx = board._session._ctx
    with ctx.projecting(NONE, item=leaf, reads=ports(Relation.DRIVER, Graphic.id)):
        assert ctx.objects[driver].id is not None
        with pytest.raises(TypeError, match="undeclared projection input owner"):
            _ = ctx.objects[sibling].id
    published = board.to_document()
    owner = published.get(7)
    assert isinstance(owner, Graphic)
    (marker,) = (r for r in owner.annotations if r.keyword == "cdxml-om.follow")
    native = published.get(marker.raw_reference_id(Annotation.content.property_id))
    published.rename_id(native, 1200)
    assert marker.raw_reference_id(Annotation.content.property_id) == 1200
    resumed = Canvas.from_document(published, unit="pt")
    moved = resumed.get(7)
    x, y = moved.page_position
    resumed.get(1200).translate(4, 5)
    assert moved.page_position == pytest.approx((x + 4, y + 5))
    _agree(resumed)


def test_ordinary_charge_attachments_do_not_acquire_authored_markers():
    board = Canvas.from_string(
        '<CDXML><page id="1" BoundingBox="0 0 200 160">'
        '<fragment id="2"><n id="3" p="10 15" Element="11" NumHydrogens="0" Charge="1"/></fragment>'
        '<graphic id="4" BoundingBox="19 7 14 7" GraphicType="Symbol" SymbolType="Plus">'
        '<represent attribute="Charge" object="3"/></graphic></page></CDXML>',
        unit="pt",
    )
    board.get(3).translate(3, 7)
    assert "cdxml-om.follow" not in board.to_cdxml()
    assert "cdxml-om.follow" not in board.rebuild().to_cdxml()
    _agree(board)


def test_owned_atom_marker_cannot_gain_an_incompatible_second_driver():
    board = Canvas.from_string(
        '<CDXML><page id="1" BoundingBox="0 0 200 160">'
        '<fragment id="2"><n id="3" p="10 15" Element="11" NumHydrogens="0" Charge="1"/>'
        '<n id="5" p="50 60"/>'
        '<graphic id="4" BoundingBox="19 7 14 7" GraphicType="Symbol" SymbolType="Plus">'
        '<represent attribute="Charge" object="3"/></graphic></fragment></page></CDXML>',
        unit="pt",
    )
    before = board.to_cdxml()
    mark = board.get(4)
    assert mark.parent is board.get(3)
    mark.follow(board.get(3))
    with pytest.raises(ValueError, match="owning atom"):
        mark.follow(board.get(5))
    assert board.to_cdxml() == before
    board.get(3).translate(7, 4)
    _agree(board)


@pytest.mark.parametrize("warm", [False, True])
@pytest.mark.parametrize("target", ["level", "profile"])
@pytest.mark.parametrize("outcome", ["commit", "rollback"])
def test_adopting_a_driver_extends_only_the_new_frame_path(warm, target, outcome):
    board = Canvas.from_string(_SOURCE, unit="pt")
    _, parent, leaf, sibling = _handles(board)
    page = board.pages[0]
    driver = page.text("driver", at=(40, 40))
    profile = page.energy_profile(width=22)
    level = profile.level(at=(48, 65))
    parent.follow(driver)
    leaf.follow(parent)
    followers = (parent, leaf)
    start = [item.page_position for item in followers]
    fixed = sibling.page_position
    before = board.to_cdxml()
    board.begin()
    level.attach(driver)
    if warm:
        board.flush()
    frame = level if target == "level" else profile
    frame.translate(10, 10)
    for item, (x, y) in zip(followers, start, strict=True):
        assert item.page_position == pytest.approx((x + 10, y + 10))
    assert sibling.page_position == fixed
    _agree(board)

    if outcome == "rollback":
        board.rollback()
        assert driver.parent is page and board.to_cdxml() == before
        frame.translate(4, 8)
        for item, point in zip(followers, start, strict=True):
            assert item.page_position == pytest.approx(point)
        assert all(item.units.changes.change(item) is None for item in followers)
    else:
        board.commit()
        assert driver.parent is level
        frame.translate(4, 8)
        for item, (x, y) in zip(followers, start, strict=True):
            assert item.page_position == pytest.approx((x + 14, y + 18))
    _agree(board)
