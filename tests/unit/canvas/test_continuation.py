"""Run the same logical commands on a live drawing and on its saved native result."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, fields

import pytest
from lxml import etree

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import (
    Atom,
    Canvas,
    EnergyProfile,
    EquilibriumArrow,
    Group,
    Level,
    Molecule,
    Rectangle,
    Stroke,
    Text,
    sub,
    sup,
)


@dataclass
class Diagram:
    outer: Group
    inner: Group
    title: Text
    line: Stroke
    arrow: Stroke
    frame: Rectangle
    arc: Stroke
    divider: Stroke
    equilibrium: EquilibriumArrow
    profile: EnergyProfile
    low: Level
    high: Level
    label: Text
    molecule: Molecule
    carbon: Atom
    oxygen: Atom

    @classmethod
    def draw(cls, canvas):
        page = canvas.add_page(width=600, height=400)
        outer = page.group(at=(80, 40))
        child = outer.group(at=(15, 19))
        title = child.text("B", at=(20, 10), size=10)
        line = child.line((12, 15), (35, 12))
        arrow = child.arrow((25, 25), (50, 25))
        box = child.rectangle(at=(20, 9), size=(35, 65), radius=3)
        arc = child.arc((55, 140), (75, 130), sweep=120)
        divider = child.stage_divider(at=(175, 2), height=100)
        eq = child.equilibrium_arrow(at=(90, 20), length=45, color="blue")
        eq.label("A", side="right", gap=12)
        eq.label("10 °C", side="above", gap=6)
        profile = child.energy_profile(width=28)
        low = profile.level(at=(50, 95))
        high = profile.level(at=(120, 110))
        profile.path(low, high)
        label = low.text("level", at=(-15, -10))
        molecule = child.molecule(at=(200, 180))
        a = molecule.atom("C", at=(10, 10))
        b = molecule.atom("O", at=(35, 25))
        molecule.bond(a, b)
        return cls(
            outer,
            child,
            title,
            line,
            arrow,
            box,
            arc,
            divider,
            eq,
            profile,
            low,
            high,
            label,
            molecule,
            a,
            b,
        )

    def reopen(self, canvas):
        loaded = Canvas.from_string(canvas.to_cdxml(), unit="mm")
        loaded.unit = "pt"
        handles = {}
        for field in fields(self):
            item = getattr(self, field.name)
            match = loaded.get(canvas.object_id(item))
            assert type(match) is type(item)
            for name in ("position", "page_position", "end", "width", "radius", "size", "length"):
                if hasattr(item, name):
                    assert getattr(match, name) == pytest.approx(getattr(item, name), abs=1e-7)
            handles[field.name] = match
        return loaded, Diagram(**handles)


def nested(d):
    d.inner.scale(0.8, origin=(60, 60))
    d.outer.rotate(35)
    d.inner.translate(12, 23)
    d.outer.translate(10, 40)
    d.high.move_to((148, 105))
    d.label.position = (0, -17)
    d.carbon.translate(5, 14)


def resize(d):
    d.outer.rotate(45)
    d.inner.scale(1.1)
    d.inner.rotate(20)
    d.equilibrium.length = 80
    d.frame.size = (14, 16)
    d.arrow.end = (70, 20)
    d.title.scale(2)
    d.low.width = 40


def adjust_equilibrium(d):
    d.equilibrium.length = 75
    d.equilibrium.rotate(35)
    d.equilibrium.scale(0.7)


def customize(d):
    d.oxygen.color = "blue"
    d.arrow.color = "red"
    d.frame.color = "green"
    d.low.color = "cyan"
    d.divider.color = "yellow"
    d.equilibrium.color = "green"


def grow(d):
    extra = d.profile.level(at=(145, 90))
    d.profile.path(d.high, extra)
    extra.text("third", at=(0, -10))


def bond(d):
    extra = d.molecule.atom("S", at=(50, 21))
    d.molecule.bond(d.oxygen, extra, order=2)


FIRST: dict[str, Callable] = {
    "outer-turn": lambda d: d.outer.rotate(53, origin=(116, 18)),
    "outer-scale": lambda d: d.outer.scale(1.4, origin=(80, 9)),
    "inner-scale": lambda d: d.inner.scale(1.3),
    "nested": nested,
    "sizes": resize,
    "baseline": lambda d: d.title.translate(18, 15),
    "molecule": lambda d: (d.molecule.rotate(50), d.molecule.scale(2)),
    "profile": lambda d: (d.profile.rotate(22), d.profile.scale(1.4)),
    "level": lambda d: (d.low.rotate(15), setattr(d.low, "width", 50), d.low.scale(1.2)),
    "frame": lambda d: (d.frame.rotate(30), d.frame.scale(1.5)),
    "equilibrium": adjust_equilibrium,
    "colors": customize,
}

NEXT: dict[str, Callable] = {
    "sizes": resize,
    "atom": lambda d: d.carbon.translate(5, -11),
    "equilibrium": adjust_equilibrium,
    "nested": nested,
    "add": lambda d: (d.inner.arrow((15, 15), (20, 30)), d.inner.translate(10, -10)),
}

ACTIONS: dict[str, Callable] = {
    **FIRST,
    **NEXT,
    "outer-shift": lambda d: d.outer.translate(12, -7),
    "title": lambda d: (
        d.title.rotate(30),
        d.title.scale(1.3),
        d.title.translate(-2, 15),
        d.inner.translate(10, 20),
    ),
    "plain": lambda d: (setattr(d.title, "value", "Hello"), setattr(d.title, "size", 16)),
    "formula": lambda d: d.title.set_text("ΔG", sub("sol"), sup("‡")),
    "arrow-shift": lambda d: d.arrow.translate(20, 15),
    "arrow-span": lambda d: setattr(d.arrow, "end", (70, 40)),
    "arrow-turn": lambda d: (d.arrow.rotate(30), d.arrow.scale(1.6)),
    "arrow-bend": lambda d: setattr(d.arrow, "sweep", 40),
    "arc-shift": lambda d: d.arc.translate(20, 15),
    "arc-end": lambda d: setattr(d.arc, "end", (85, 150)),
    "arc-turn": lambda d: d.arc.rotate(50),
    "arc-angle": lambda d: setattr(d.arc, "sweep", 60),
    "line": lambda d: (setattr(d.line, "end", (45, 55)), d.line.translate(30, 30)),
    "corners": lambda d: (
        setattr(d.frame, "size", (90, 40)),
        setattr(d.frame, "dashed", True),
        setattr(d.frame, "radius", 12),
    ),
    "frame-position": lambda d: d.frame.translate(-14, 23),
    "divider": lambda d: (setattr(d.divider, "end", (205, 102)), d.divider.scale(1.5)),
    "equilibrium-shift": lambda d: d.equilibrium.translate(20, 30),
    "equilibrium-label": lambda d: d.equilibrium.label("hi", side="above", gap=6),
    "profile-shift": lambda d: d.profile.translate(20, 30),
    "level-shift": lambda d: d.low.translate(-10, 7),
    "more-levels": grow,
    "more-labels": lambda d: d.low.text("more", at=(0, 15)),
    "bond": bond,
    "oxygen": lambda d: d.oxygen.translate(-8, 28),
    "element": lambda d: setattr(d.oxygen, "symbol", "N"),
    "implicit": lambda d: setattr(d.carbon, "symbol", "F"),
}


@pytest.mark.parametrize("action", ACTIONS)
def test_single_edit_is_identical_in_both_sessions(action):
    canvas = Canvas(unit="pt")
    scene = Diagram.draw(canvas)
    previous = canvas.layout()
    old = previous.to_svg()
    loaded, other = scene.reopen(canvas)
    for target in (scene, other):
        ACTIONS[action](target)
    assert canvas.to_cdxml() == loaded.to_cdxml()
    assert canvas.to_svg() == loaded.to_svg()
    assert canvas.to_svg() == CDXMLDocument.from_string(canvas.to_cdxml()).to_svg(
        frame="page", padding=0, strict=True
    )
    assert previous.to_svg() == old
    assert not loaded.to_document().validate().errors


@pytest.mark.parametrize("first", FIRST)
@pytest.mark.parametrize("second", NEXT)
def test_second_edit_uses_the_same_local_axes_and_controls(first, second):
    canvas = Canvas(unit="pt")
    scene = Diagram.draw(canvas)
    FIRST[first](scene)
    loaded, other = scene.reopen(canvas)
    for target in (scene, other):
        NEXT[second](target)
    assert canvas.to_svg() == loaded.to_svg()
    a = etree.fromstring(canvas.to_cdxml().encode())
    b = etree.fromstring(loaded.to_cdxml().encode())
    for original, reopened in zip(a.iter(), b.iter(), strict=True):
        assert (original.tag, original.text, original.tail) == (
            reopened.tag,
            reopened.text,
            reopened.tail,
        )
        assert set(original.attrib) == set(reopened.attrib)
        for name, value in original.attrib.items():
            expected = reopened.get(name)
            if name in {
                "BoundingBox",
                "Center3D",
                "Head3D",
                "Tail3D",
                "MajorAxisEnd3D",
                "MinorAxisEnd3D",
                "p",
            }:
                assert list(map(float, value.split())) == pytest.approx(
                    list(map(float, expected.split())), abs=1e-7, rel=0
                )
            else:
                assert value == expected


@pytest.mark.parametrize("prefix", ["empty", "first", "touching", "shared", "cycle"])
@pytest.mark.parametrize("through", ["text", "typed"])
def test_profile_keeps_its_default_width_and_authored_route_boundaries(prefix, through):
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=250, height=150)
    graph = page.energy_profile(width=30, at=(15, 9))
    graph.scale(1.15)
    if prefix != "empty":
        a = graph.level(at=(32, 65), width=45)
        b = graph.level(at=(121, 12))
        c = graph.level(at=(185, 80))
        if prefix != "first":
            graph.path(a, b)
            graph.path(b, c)
        if prefix == "shared":
            graph.path(a, b, c)
        if prefix == "cycle":
            graph.path(c, a, b)
    canvas.layout()
    if through == "text":
        branch = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    else:
        branch = Canvas.from_document(canvas.to_document(), unit="pt")
    (other,) = branch.find(EnergyProfile)

    def paths(book, profile):
        return [tuple(book.object_id(level) for level in route.levels) for route in profile.paths]

    assert other.position == pytest.approx(graph.position)
    assert paths(canvas, graph) == paths(branch, other)
    for item in (graph, other):
        new = item.level(at=(130, 120))
        assert new.width == pytest.approx(30)
        if len(item.levels) > 1:
            item.path(item.levels[0], new)
    assert canvas.to_svg() == branch.to_svg()
    reloaded = Canvas.from_string(branch.to_cdxml())
    assert paths(reloaded, reloaded.find(EnergyProfile)[0]) == paths(canvas, graph)


@pytest.mark.parametrize("target", ["group", "molecule", "atom", "inner", "child"])
@pytest.mark.parametrize("operation", ["translate", "rotate", "scale"])
@pytest.mark.parametrize("reopen", [False, True])
def test_condensed_graph_keeps_its_own_coordinates(target, operation, reopen):
    canvas = Canvas(unit="pt")
    group = canvas.add_page(width=350, height=250).group(at=(60, 20))
    molecule = group.molecule(at=(50, 20))
    inner = molecule.condensed("Et", at=(15, 10))
    atom = molecule.atoms[0]
    child = inner.atom("C", at=(3, 0))
    inner.bond(child, inner.atom("C", at=(21, 0)))
    components = dict(group=group, molecule=molecule, atom=atom, inner=inner, child=child)
    before = canvas.to_document()
    child_id = canvas.object_id(child)
    if reopen:
        clone = Canvas.from_document(before, unit="pt")
        components = {k: clone.get(canvas.object_id(item)) for k, item in components.items()}
        canvas = clone
    item = components[target]
    if operation == "rotate":
        item.rotate(45, origin=(2, 2))
    elif operation == "scale":
        item.scale(1.5, origin=(2, 2))
    else:
        item.translate(10, 5)
    after = canvas.to_document()
    if target in {"group", "molecule", "atom"}:
        assert before.get(child_id).position == after.get(child_id).position
    restored = Canvas.from_document(after, unit="pt")
    for name, component in components.items():
        other = restored.get(canvas.object_id(component))
        assert other.position == pytest.approx(component.position, abs=1e-7), name
        assert other.page_position == pytest.approx(component.page_position, abs=1e-7), name
    assert restored.to_svg() == canvas.to_svg()
