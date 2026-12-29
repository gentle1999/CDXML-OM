"""Minimal valid examples for every owner of a geometric input or setting."""

from __future__ import annotations

from collections import deque
from enum import Enum
from gc import get_referents
from types import FunctionType, ModuleType
from xml.etree import ElementTree

from cdxml_om import BoundingBox, CDXMLDocument, CDXMLElement, Point2D, Point3D
from cdxml_om._generated._metadata import OBJECT_METADATA, PROPERTY_METADATA
from cdxml_om.canvas import Canvas
from cdxml_om.geometry.coordinates.bindings import COORDINATES, DIMENSIONS, MODES


def assert_logical_pages(canvas: Canvas) -> None:
    """Walk stored values, including slots and cycles, without evaluating any properties."""
    # The canvas owns a projection. Its pages must also work in a fresh session.
    stack: list[object] = list(canvas.pages)
    seen: set[int] = set()
    while stack:
        value = stack.pop()
        if id(value) in seen:
            continue
        seen.add(id(value))
        if isinstance(
            value, (int, float, str, bytes, type(None), Enum, type, FunctionType, ModuleType)
        ):
            continue
        assert not isinstance(value, (CDXMLDocument, CDXMLElement, Point2D, Point3D, BoundingBox))
        assert not type(value).__module__.startswith(
            ("lxml.", "cdxml_om.layout.", "cdxml_om.geometry.", "cdxml_om.canvas.adapters.")
        ), type(value)
        stack.extend(get_referents(value))


_VALUES = {
    "point_2d": "14 13",
    "point_3d": "14 13 11",
    "curve_points2d": "4 7 6 9 8 13 9 15 11 18 13 16",
    "curve_points3d": "4 7 1 6 9 2 8 13 3 9 15 4 11 18 5 13 16 6",
    "bounding_box": "6 7 78 79",
    "float": "13.25",
    "bool": "no",
}
_EXAMPLES = {
    "Side": "top",
    "PositioningType": "offset",
    "RotationAngle": "1310720",
    "TopLeft": "11 8",
    "TopRight": "29 8",
    "BottomLeft": "11 22",
    "BottomRight": "29 22",
    "MajorAxisEnd3D": "80 30 3",
    "MinorAxisEnd3D": "40 11 4",
    "Center3D": "40 30 2",
    "Head3D": "66 21 9",
    "Tail3D": "10 18 10",
}


def _routes():
    """Shortest allowed path for each component, including nested drawing planes."""
    routes = {"cdxml_root": ()}
    pending = deque(routes)
    while pending:
        kind = pending.popleft()
        for child in OBJECT_METADATA[kind].children:
            if child.object_type not in routes:
                routes[child.object_type] = (*routes[kind], child.object_type)
                pending.append(child.object_type)
    return routes


def _document(route, field, *, placed):
    root = current = ElementTree.Element("CDXML")
    owner = route[-1] if route else "cdxml_root"
    if owner in ("cdxml_root", "template_grid"):
        ElementTree.SubElement(root, "page", id="1", BoundingBox="0 0 200 130")
    for kind in route:
        current = ElementTree.SubElement(current, OBJECT_METADATA[kind].xml_tag)
        if kind == "page":
            current.set("id", "1")
            if owner != kind:
                current.set("BoundingBox", "0 0 200 150")
        elif kind in ("node", "text"):
            if kind == "node":
                current.set("id", "8")
            elif owner == kind:
                ElementTree.SubElement(current, "s").text = "Text"
            if placed:
                current.set("p", "12 9")
        elif kind == "text_run":
            current.text = "Text"
        elif kind == "fragment" and owner == "bond":
            ElementTree.SubElement(current, "n", id="10", p="12 9")
            ElementTree.SubElement(current, "n", id="11", p="52 9")
        elif kind == "bond":
            current.attrib.update(B="10", E="11", id="12")
        elif kind in ("plasmid_marker", "object_tag"):
            current.set("Name", "Tag")
        elif kind == "alt_group":
            label = ElementTree.SubElement(current, "t", p="12 70")
            ElementTree.SubElement(label, "s").text = "X"
        elif placed and kind in ("graphic", "arrow"):
            if kind == "graphic":
                current.set("GraphicType", "Line")
            current.attrib.update(Head3D="66 21 9", Tail3D="10 18 10")
    name = field.xml_name
    value = _EXAMPLES[name] if name in _EXAMPLES else _VALUES[field.codec]
    current.set(name, value)
    return ElementTree.tostring(root, encoding="unicode")


def binding_cases():
    routes = _routes()
    for slot in (*COORDINATES, *DIMENSIONS, *MODES):
        field = PROPERTY_METADATA[slot.property_id]
        for owner in slot.owners:
            route = routes[owner.__spec_id__]
            seen = set()
            for placed in (False, True):
                source = _document(route, field, placed=placed)
                if source not in seen:
                    seen.add(source)
                    flavor = "placed" if placed else "minimal"
                    yield f"{owner.__name__}-{slot.name}-{flavor}", owner, slot.name, source
