"""Logical path boundaries, container frames and native pen inheritance."""

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Bond
from cdxml_om.canvas import Canvas, EnergyProfile, Molecule, Stroke


def imported(
    *, reverse: bool = False, root: str = "", page: str = "", resources: str = ""
) -> Canvas:
    """Three rails, with source order independent of the geometric direction."""
    atoms = "".join(
        f'<n id="{i}" p="{20 * i} {y}"/>'
        for i, y in enumerate((40, 40, 40, 20, 20, 20, 70, 70, 70), 1)
    )
    halves = [(1, 2), (2, 3), (4, 5), (5, 6), (7, 8), (8, 9)]
    routes = [(3, 4), (6, 7)]
    if reverse:
        halves.reverse()
        routes = [(7, 6), (4, 3)]
    bonds = "".join(f'<b B="{a}" E="{b}" Display="Bold"/>' for a, b in halves)
    bonds += "".join(f'<b B="{a}" E="{b}" Vendor="keep"/>' for a, b in routes)
    return Canvas.from_string(
        f'<CDXML {root}>{resources}<page {page}><fragment id="20">'
        f"{atoms}{bonds}</fragment></page></CDXML>",
        unit="pt",
    )


def reopen(c):
    q = Canvas.from_string(c.to_cdxml(), unit="pt")
    assert q.to_svg() == c.to_svg()
    return q


def paths(p):
    return [tuple(p.levels.index(level) for level in route.levels) for route in p.paths]


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("preview", [False, True])
def test_appending_paths_keeps_breaks_and_does_not_reorder_imported_bonds(reverse, preview):
    c = imported(reverse=reverse)
    p = c.get(20)
    assert isinstance(p, EnergyProfile)
    assert paths(p) == [(0, 1, 2)]
    original = [(b.begin.id, b.end.id) for b in c.to_document().get(20).bonds]
    added = p.level(at=(245, 60))
    if preview:
        c.to_svg()
    p.path(p.levels[2], added)
    q = reopen(c)
    profile = q.get(20)
    assert paths(profile) == [(0, 1, 2), (2, 3)]
    assert profile.default_width == pytest.approx(40)
    assert q.to_cdxml().count('Vendor="keep"') == 2
    edges = [(b.begin.id, b.end.id) for b in q.to_document().get(20).bonds]
    assert edges[: len(original)] == original
    assert ("cdxml-om.path-order" in q.to_cdxml()) == reverse

    profile.path(profile.levels[3], profile.level(at=(310, 40)))
    profile.path(*profile.levels[:2])
    profile.path(*profile.levels[:2], color="red")
    saved = reopen(q).get(20)
    assert paths(saved) == [(0, 1, 2), (2, 3), (3, 4), (0, 1), (0, 1)]
    assert [r.color for r in saved.paths] == [r.color for r in profile.paths]


@pytest.mark.parametrize("bad", ["0 0 1", "1 0 3", "1 2", "bogus"])
def test_stale_order_metadata_cannot_invent_or_duplicate_a_native_segment(bad):
    c = imported(reverse=True)
    p = c.get(20)
    p.path(p.levels[-1], p.level(at=(245, 60)))
    xml = c.to_cdxml()
    assert 'Keyword="cdxml-om.path-order" Content="1 0 2"' in xml
    source = xml.replace('Content="1 0 2"', f'Content="{bad}"')
    q = Canvas.from_string(source, unit="pt")
    assert paths(q.get(20)) == [(0, 1, 2, 3)]
    assert q.to_cdxml() == source


@pytest.mark.parametrize("reverse", [True, False])
def test_imported_first_width_edit_preserves_the_default_for_future_levels(reverse):
    c = imported(reverse=reverse)
    c.get(20).levels[0].width = 60
    p = reopen(c).get(20)
    assert (p.default_width, p.levels[0].width) == pytest.approx((40, 60))
    assert p.level(at=(300, 100)).width == pytest.approx(40)


def test_a_molecule_shaped_like_a_profile_keeps_its_graph_identity():
    c = Canvas(unit="pt")
    m = c.add_page(width=300, height=140).molecule()
    atoms = [m.atom("C", at=(x, 30)) for x in range(10, 130, 20)]
    for i in range(5):
        m.bond(atoms[i], atoms[i + 1], style="solid" if i == 2 else "bold")
    q = reopen(c)
    assert not q.find(EnergyProfile)
    other = q.get(c.object_id(m))
    assert isinstance(other, Molecule)
    assert other.atoms == tuple(q.get(c.object_id(a)) for a in atoms)


@pytest.mark.parametrize("operation", ["move", "link", "element"])
def test_an_imported_molecule_does_not_become_a_profile_when_edited(operation):
    atoms = '<n id="1" p="20 30"/>'
    if operation == "move":
        atoms = '<n id="1" p="20 45"/>'
    if operation == "element":
        atoms = '<n id="1" p="20 30" Element="8"/>'
    atoms += "".join(f'<n id="{i}" p="{20 * i} 30"/>' for i in range(2, 7))
    bonds = "".join(f'<b B="{i}" E="{i + 1}" Display="Bold"/>' for i in (1, 2, 4, 5))
    if operation != "link":
        bonds += '<b B="3" E="4"/>'
    c = Canvas.from_string(
        f'<CDXML><page><fragment id="20">{atoms}{bonds}</fragment></page></CDXML>',
        unit="pt",
    )
    assert isinstance(c.get(20), Molecule)
    assert "cdxml-om.role" not in c.to_cdxml()
    if operation == "move":
        c.get(1).position = (20, 30)
    elif operation == "link":
        c.get(20).bond(c.get(3), c.get(4))
    else:
        c.get(1).symbol = "C"
    assert isinstance(reopen(c).get(20), Molecule)


@pytest.mark.parametrize("kind", ["molecule", "profile", "nested"])
def test_translation_of_an_external_container_preserves_subsequent_local_placement(kind):
    if kind == "profile":
        c = imported()
    else:
        body = (
            '<fragment id="20"><n id="2" p="15 20"/><n id="3" p="40 20"/>'
            '<b B="2" E="3"/></fragment>'
        )
        if kind == "nested":
            body = f'<group id="10">{body}</group>'
        c = Canvas.from_string(f"<CDXML><page>{body}</page></CDXML>", unit="pt")
    if kind == "nested":
        assert c.get(10).position == pytest.approx((27.5, 20))
        c.get(10).translate(6, 5)
    c.get(20).translate(10, 12)
    q = reopen(c)
    for board in (c, q):
        graph = board.get(20)
        assert graph.position == pytest.approx((10, 12))
        if isinstance(graph, EnergyProfile):
            item = graph.level(at=(40, 40))
        else:
            item = graph.atom("O", at=(40, 40))
        point = board.to_document().get(board.object_id(item)).position
        xy = (83.5, 77) if kind == "nested" else (50, 52)
        assert item.page_position == pytest.approx(xy)
        assert (point.x, point.y) == pytest.approx(xy)


@pytest.mark.parametrize("margin", [0, 2])
def test_inherited_graph_pens_are_scaled_identically_before_or_after_layout(margin):
    def draw(mode):
        c = Canvas.from_string(
            f'<CDXML LineWidth="1.5" BoldWidth="3.5" HashSpacing="3.8" MarginWidth="{margin}">'
            '<page id="1" Width="600" Height="450"/></CDXML>',
            unit="pt",
        )
        p = c.pages[0]
        m = p.molecule()
        m.bond(m.atom("C", at=(10, 20)), m.atom("C", at=(60, 20)))
        e = p.energy_profile(width=20)
        e.path(e.level(at=(20, 50)), e.level(at=(80, 90)))
        d = p.stage_divider(at=(110, 40), height=45)
        if mode == "preview":
            c.to_svg()
        if mode == "reopen":
            c = reopen(c)
            m, e, d = c.find(Molecule)[0], c.find(EnergyProfile)[0], c.find(Stroke)[0]
        for item in (m, e, d):
            item.scale(2)
        pens = [
            (b.line_width, b.bold_width, b.hash_spacing, b.margin_width)
            for b in c.to_document().find(Bond)
        ]
        assert pens == [(3.0, 7.0, 7.6, 2 * margin)] * 7
        return svg_without_cdxml_ids(c.to_svg())

    assert draw("new") == draw("preview") == draw("reopen")


@pytest.mark.parametrize("kind", ["atom", "level"])
@pytest.mark.parametrize("stage", ["new", "preview", "reopen"])
@pytest.mark.parametrize("append", [False, True])
def test_opposing_transforms_preserve_local_axes_and_scale_each_edge_once(kind, stage, append):
    c = Canvas(unit="pt")
    g = c.add_page(width=800, height=600).group(at=(250, 240))
    if kind == "atom":
        graph = g.molecule(at=(20, 20))
        a = graph.atom("Cl", at=(15, 15))
        b = graph.atom("C", at=(80, 15))
        connect = graph.bond
    else:
        graph = g.energy_profile(at=(20, 20), width=25)
        a = graph.level(at=(15, 15))
        b = graph.level(at=(80, 15))
        connect = graph.path
    if not append:
        connect(a, b)
    if stage != "new":
        c.layout()
    if stage == "reopen":
        keys = [c.object_id(i) for i in (g, graph, a, b)]
        c = reopen(c)
        g, graph, a, b = (c.get(key) for key in keys)
    g.rotate(15)
    g.scale(4)
    graph.rotate(55)
    graph.scale(0.5)
    a.rotate(-70)
    a.scale(0.5)
    if append:
        if kind == "atom":
            graph.bond(a, b)
        else:
            graph.path(a, b)
    doc = c.to_document()
    pens = [
        (edge.line_width or doc.root.line_width) / doc.root.line_width for edge in doc.find(Bond)
    ]
    # The profile owns the connector. Only the two bold halves inherit a level's scale.
    assert pens == pytest.approx([2] if kind == "atom" else [1, 1, 2, 2, 2])
    q = reopen(c)
    for item in (g, graph, a, b):
        other = q.get(c.object_id(item))
        assert other.local.angle == pytest.approx(item.local.angle, abs=1e-8)
        assert other.local.zoom == pytest.approx(item.local.zoom)
        assert other.position == pytest.approx(item.position)
        assert other.to_page((12, 5)) == pytest.approx(item.to_page((12, 5)))
    for board, parent in [(c, graph), (q, q.get(c.object_id(graph)))]:
        if kind == "atom":
            added = parent.atom("N", at=(150, 40))
        else:
            added = parent.level(at=(150, 40))
        native = board.to_document().get(board.object_id(added))
        assert (native.position.x, native.position.y) == pytest.approx(graph.to_page((150, 40)))


@pytest.mark.parametrize(
    ("root", "page", "colors", "lengths"),
    [
        ("", "", (None, 0), [3]),
        ('color="2"', "", (None, 0), [2, 2]),
        ('color="2"', 'color="0"', (None, 0), [3]),
        ("", 'color="2"', (None, 0), [2, 2]),
        ("", 'color="2"', (None, 3), [3]),
        ("", "", (2, 3), [3]),
        ("", "", (None, 4), [3]),
    ],
)
def test_paths_match_the_actual_foreground_before_and_after_appending(root, page, colors, lengths):
    c = imported(
        root=root,
        page=page,
        resources=(
            '<colortable><color r="1" g="0" b="0"/>'
            '<color r="1" g="0" b="0"/><color r="0" g="0" b="0"/></colortable>'
        ),
    )
    doc = c.to_document()
    for edge, color in zip(doc.get(20).bonds[-2:], colors, strict=True):
        edge.color = color
    c = Canvas.from_document(doc, unit="pt")
    profile = c.get(20)
    assert [len(path.levels) for path in profile.paths] == lengths
    for n in range(2):
        profile.path(profile.levels[-1], profile.level(at=(220 + 60 * n, 20)))
        loaded = reopen(c)
        assert paths(loaded.get(20)) == paths(profile)
        assert [path.color for path in loaded.get(20).paths] == [
            path.color for path in profile.paths
        ]
        c, profile = loaded, loaded.get(20)
