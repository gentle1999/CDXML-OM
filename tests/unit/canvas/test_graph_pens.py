"""A graph's strokes are resolved from local lengths, including inherited defaults."""

from collections import Counter

import pytest

from cdxml_om.canvas import Canvas
from cdxml_om.canvas.adapters import edits
from cdxml_om.canvas.adapters.graph import profile as energy


def _scene():
    canvas = Canvas(unit="pt")
    group = canvas.add_page(width=750, height=560).group(at=(35, 18))
    group.scale(1.2)
    graph = group.molecule(at=(35, 40))
    graph.scale(1.25)
    edge = graph.bond(graph.atom("C", at=(10, 25)), graph.atom("O", at=(67, 25)))
    profile = group.energy_profile(at=(50, 85), width=32)
    profile.scale(0.75)
    level = profile.level(at=(20, 35))
    level.scale(1.25)
    profile.path(level, profile.level(at=(95, 90)), profile.level(at=(185, 20)))
    divider = group.stage_divider(at=(250, 30), height=80)
    divider.scale(1.5)
    doc = canvas.to_document()
    fragment = doc.get(canvas.object_id(profile))
    edges = (
        doc.get(canvas.object_id(edge)),
        *fragment.bonds[:2],
        *fragment.bonds[-2:],
        doc.get(canvas.object_id(divider)).bonds[0],
    )
    for i, link in enumerate(edges):
        link.line_width = 0.65 + 0.21 * i
        link.bold_width = 1.25 + 0.8 * i
        link.margin_width = 0.125 * i
        link.hash_spacing = 1.7 + i
    # A pre-scaled graph can still use a document default. An explicit value
    # equal to another default must retain its own independent identity.
    edges[0].line_width = None
    edges[0].bold_width = doc.root.bold_width
    ids = tuple(canvas.object_id(obj) for obj in (group, graph, profile, level, divider))
    return doc, ids, tuple(n.id for n in edges)


def _dimensions(link):
    return link.line_width, link.bold_width, link.margin_width, link.hash_spacing


def test_recovered_dimensions_belong_to_the_individual_arm_and_route_segment():
    doc, ids, edges = _scene()
    source = doc.to_string()
    canvas = Canvas.from_string(source, unit="mm")
    _, graph, profile, level, divider = (canvas.get(key) for key in ids)
    (route,) = profile.paths
    pens = (graph.bonds[0].pen, *level.pens, *route.pens, divider.divider_pen)
    owners = (graph, level, level, profile, profile, divider)
    for key, pen, owner in zip(edges, pens, owners, strict=True):
        zoom = owner.world.zoom
        values = pen.line_cm, pen.bold_cm, pen.margin_cm, pen.spacing_cm
        for stored, value in zip(_dimensions(doc.get(key)), values, strict=True):
            if stored is None:
                assert value is None
                assert pen.inherited_zoom == pytest.approx(zoom)
            else:
                assert value == pytest.approx(stored * 2.54 / (72 * zoom))
    assert canvas.to_cdxml() == source


def _history(mode):
    doc, ids, edges = _scene()
    canvas = Canvas.from_document(doc, unit="pt")
    before = [_dimensions(doc.get(key)) for key in edges]
    for i, factor in enumerate((1.3141592653, 1 / 1.3141592653, 0.5, 2, 1.75, 1 / 1.75, 1.3)):
        if mode == "disturbed":
            # Artificially alter only the private projection. An absolute
            # solve must discard that drift for every independently bound part.
            for key in edges:
                stale = canvas._session._ctx.doc.get(key)
                stale.line_width = 9.5
                stale.bold_width = 13.5
                stale.margin_width = 4.5
                stale.hash_spacing = 0.12345
        for key in ids:
            canvas.get(key).scale(factor)
        if mode == "direct":
            continue
        if mode == "string":
            canvas = Canvas.from_string(canvas.to_cdxml(), unit="pt")
        elif mode == "document":
            canvas = Canvas.from_document(canvas.to_document(), unit="pt")
        else:
            canvas.to_svg()
        if i % 2:
            saved = canvas.to_document()
            actual = [_dimensions(saved.get(key)) for key in edges]
            inherited = None if mode in ("preview", "disturbed") else doc.root.line_width
            expected = [(inherited, *before[0][1:]), *before[1:]]
            for row, original in zip(actual, expected, strict=True):
                assert row == pytest.approx(original, abs=1e-11)
    result = canvas.to_document()
    assert not result.validate().errors
    after = [_dimensions(result.get(key)) for key in edges]
    for index, (prior, current) in enumerate(zip(before, after, strict=True)):
        factor = 1.3 ** (3 if index in (1, 2) else 2)
        expected = tuple(factor * (v if v is not None else doc.root.line_width) for v in prior)
        assert current == pytest.approx(expected, abs=1e-11)
    return after, canvas.to_svg()


@pytest.mark.parametrize("mode", ["preview", "document", "string", "disturbed"])
def test_repeated_scale_and_reversal_agree_on_the_next_scale(mode):
    assert _history(mode) == _history("direct")


def test_outer_magnification_does_not_enter_the_private_definition_plane():
    canvas = Canvas(unit="pt")
    outer = canvas.add_page(width=320, height=240).molecule()
    inner = outer.condensed("R", at=(35, 75))
    edge = inner.bond(inner.atom("C", at=(0, 0)), inner.atom("N", at=(25, 0)))
    outer.scale(3)
    inner.scale(1.5)
    doc = canvas.to_document()
    key = canvas.object_id(edge)
    doc.get(key).line_width = 2.25
    board = Canvas.from_document(doc, unit="pt")
    board.get(canvas.object_id(outer)).scale(4)
    board.get(canvas.object_id(inner)).scale(2)
    assert board.to_document().get(key).line_width == pytest.approx(4.5)


@pytest.mark.parametrize(
    ("parent", "profile", "child"),
    [(2, 0.5, 1), (2, 1, 0.5), (1, 2, 0.5), (1.25, 2, 1.5), (1, 1, 1.25)],
)
def test_profile_motion_resolves_every_changed_part_once_and_preserves_the_local_scale(
    monkeypatch, parent, profile, child
):
    source, ids, _ = _scene()
    canvas = Canvas.from_document(source, unit="pt")
    group, _, graph, level, _ = (canvas.get(key) for key in ids)
    caption = level.text("L", at=(0, -15))
    prior = canvas.to_document()
    bonds = prior.get(ids[2]).bonds
    initial = level.local.zoom
    projected = []
    scale_bond = energy.scale_bond

    def count(link, zoom, pen):
        projected.append(link)
        return scale_bond(link, zoom, pen)

    monkeypatch.setattr(energy, "scale_bond", count)
    group.scale(parent)
    graph.scale(profile)
    level.scale(child)
    level.translate(5, 2)
    saved = canvas.to_document()
    expected = []
    for i, before in enumerate(bonds):
        factor = parent * profile * (child if i < 2 else 1)
        if factor != 1:
            expected.append(before.id)
        assert saved.get(before.id).bold_width == pytest.approx(before.bold_width * factor)
    assert Counter(link.id for link in projected) == Counter(expected)
    opened = Canvas.from_document(saved, unit="pt")
    assert opened.get(ids[3]).local.zoom == pytest.approx(initial * child)
    assert opened.get(canvas.object_id(caption)).page_position == pytest.approx(
        caption.page_position
    )
    for board in (canvas, opened):
        board.get(ids[3]).scale(1.125)
    assert canvas.to_svg() == opened.to_svg()


def test_pure_profile_translation_does_not_schedule_per_level_revisions(monkeypatch):
    source, ids, _ = _scene()
    canvas = Canvas.from_document(source, unit="pt")
    profile = canvas.get(ids[2])
    first = profile.levels[0]
    caption = first.text("A", at=(0, 15))
    canvas.to_svg()

    def unexpected(*args):
        raise AssertionError("a translation must not revisit each level or rescale a pen")

    monkeypatch.setattr(edits, "followers", unexpected)
    monkeypatch.setattr(energy, "scale_bond", unexpected)
    profile.translate(10, 12)
    doc = canvas.to_document()
    assert canvas.last_layout.controls == 1
    for item in (first, caption):
        p = doc.get(canvas.object_id(item)).position
        assert (p.x, p.y) == pytest.approx(item.page_position)
