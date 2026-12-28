"""Painting order and effective path colours must survive arbitrary layout reads."""

from __future__ import annotations

from xml.etree import ElementTree as ET

import pytest

from cdxml_om.canvas import Canvas, Level, Molecule, Text


def observe(c, mode):
    if mode == "reopen":
        return Canvas.from_string(c.to_cdxml(), unit="pt")
    if mode == "branch":
        return Canvas.from_document(c.to_document(), unit="pt")
    if mode == "preview":
        c.to_svg()
    return c


def visible_labels(c):
    return [
        "".join(item.itertext())
        for item in ET.fromstring(c.to_svg()).iter()
        if item.get("data-cdxml-tag") == "t"
    ]


@pytest.mark.parametrize("mode", ["direct", "preview", "reopen", "branch"])
@pytest.mark.parametrize("first", [True, False])
def test_attach_keeps_the_original_stacking_of_coincident_captions(mode, first):
    c = Canvas(unit="pt")
    group = c.add_page(width=300, height=220).group(at=(50, 50))

    def red():
        group.text("Red", color="red", at=(80, 50), size=16)

    if first:
        red()
    level = group.energy_profile(width=25).level(at=(80, 70))
    level.text("Blue", color="blue", at=(0, -20), size=16)
    if not first:
        red()
    c = observe(c, mode)
    (level,) = c.find(Level)
    label = next(i for i in c.find(Text) if i.value == "Red")
    level.attach(label)
    level.translate(7, 9)
    expected = ["Red", "Blue"] if first else ["Blue", "Red"]
    for view in (c, observe(c, "reopen")):
        assert visible_labels(view) == expected
        (owner,) = view.find(Level)
        assert [t.value for t in owner.children] == expected
        assert all(t.page_position == pytest.approx((137, 109)) for t in owner.children)


@pytest.mark.parametrize("mode", ["direct", "preview", "reopen", "branch"])
@pytest.mark.parametrize("under", ["fragment", "stroke", "level"])
def test_adding_a_bond_to_an_older_molecule_paints_it_after_a_later_sibling(mode, under):
    c = Canvas(unit="pt")
    p = c.add_page(width=300, height=260)
    m = p.molecule()
    m.atom("C", at=(30, 100))
    m.atom("C", at=(200, 100))
    if under == "fragment":
        other = p.molecule()
        other.bond(
            other.atom("C", at=(100, 50)),
            other.atom("C", at=(100, 180)),
            style="bold",
            color="blue",
        )
    elif under == "stroke":
        p.line((30, 100), (200, 100), color="blue")
    else:
        p.energy_profile(width=100).level(at=(100, 100), color="blue")
    c = observe(c, mode)
    m = c.find(Molecule)[0]
    m.bond(*m.atoms, style="bold", color="red")
    for view in (c, observe(c, "reopen")):
        colors = [
            tag.get("stroke") for tag in ET.fromstring(view.to_svg()).iter() if tag.get("stroke")
        ]
        assert colors == ["#0000ff"] * (2 if under == "level" else 1) + ["#ff0000"]


@pytest.mark.parametrize("existing", [5, 4, 0, -1])
def test_imported_stacking_and_sibling_order_are_unchanged_after_attachment(existing):
    source = (
        '<CDXML><page><t id="1" p="25 40" Z="4"><s>Red</s></t>'
        f'<t id="2" p="25 40" Z="{existing}"><s>Blue</s></t></page></CDXML>'
    )
    c = Canvas.from_string(source, unit="pt")
    prior = visible_labels(c)
    level = c.pages[0].energy_profile(width=20).level(at=(25, 60))
    level.attach(c.get(2))
    level.attach(c.get(1))
    level.text("Next", at=(0, -20))
    for view in (c, observe(c, "reopen")):
        assert visible_labels(view) == prior + ["Next"]
        (owner,) = view.find(Level)
        assert [t.value for t in owner.children] == prior + ["Next"]
        doc = view.to_document()
        assert (doc.get(1).z, doc.get(2).z) == (4, existing)


@pytest.mark.parametrize("container", ["group", "molecule", "energy_profile"])
def test_empty_containers_do_not_shift_subsequent_layers(container):
    def draw(mode):
        c = Canvas(unit="pt")
        page = c.add_page(width=200, height=120)
        page.text("First", at=(25, 40))
        if container == "energy_profile":
            page.energy_profile(width=20)
        elif container == "molecule":
            page.molecule()
        else:
            page.group(at=(5, 15))
        current = observe(c, mode)
        last = current.pages[0].line((15, 30), (45, 30))
        doc = current.to_document()
        return doc.get(current.object_id(last)).z

    assert draw("direct") == draw("preview") == draw("reopen") == 2
