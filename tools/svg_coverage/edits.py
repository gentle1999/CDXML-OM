"""Check that each controlled B → C change reaches the intended visible mark."""

from __future__ import annotations

from math import isclose

from lxml import etree

from .drawings import Drawing

_RECOLORED = {"B12": "14633", "B29": "14637", "B35": "14629", "B36": "14629"}


def _mark(drawing: Drawing, identifier: str) -> etree.Element:
    (mark,) = drawing.svg.findall(f".//*[@data-cdxml-id='{identifier}']")
    return mark


def _node_shift(before: Drawing, after: Drawing) -> bool:
    node = next(before.source.iter("n"))
    moved = next(after.source.iter("n"))
    key = node.attrib["id"]
    x, y = map(float, node.attrib["p"].split())
    u, v = map(float, moved.attrib["p"].split())
    # The application rounds coordinates to hundredths of a point on save.
    if moved.attrib["id"] != key or not isclose(u - x, 1, abs_tol=0.011) or v != y:
        return False
    affected = {key}
    for bond in before.source.iter("b"):
        if key in (bond.get("B"), bond.get("E")):
            affected.add(bond.attrib["id"])

    def marks(drawing: Drawing) -> list[bytes]:
        return [etree.tostring(g) for g in drawing.svg if g.get("data-cdxml-id") in affected]

    first, second = marks(before), marks(after)
    return bool(first and second and first != second)


def _changed(before: Drawing, after: Drawing) -> bool:
    code = before.sample.name
    if code in _RECOLORED:
        old, new = (_mark(d, _RECOLORED[code])[0] for d in (before, after))
        start = "#0000ff" if code == "B12" else "#000000"
        return old.get("stroke") == start and new.get("stroke") == "#ff0000"
    if code in {"B10", "B41"}:
        a, b = (_mark(d, "14629") for d in (before, after))
        return "".join(b.itertext()) == "".join(a.itertext()) + "!" and [
            dict(t.attrib) for t in a.iter()
        ] == [dict(t.attrib) for t in b.iter()]
    if code == "B11":
        families = [_mark(d, "14629")[0][0].attrib["font-family"] for d in (before, after)]
        return families[0].startswith("Arial,") and families[1].startswith("Times New Roman,")
    if code == "B40":
        left, right = (_mark(d, "2")[0] for d in (before, after))
        return (
            float(right.attrib["x"]) - float(left.attrib["x"]) == 1
            and left.attrib["href"] == right.attrib["href"]
        )
    return _node_shift(before, after)


def check_edit(before: Drawing, after: Drawing) -> None:
    if not _changed(before, after):
        raise ValueError(f"{after.sample.name}: missing or unexpected SVG edit")
