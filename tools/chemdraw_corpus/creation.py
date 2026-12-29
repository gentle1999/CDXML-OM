"""Express the sample's typed values as constructor arguments for an empty Canvas."""

from __future__ import annotations

from typing import cast

from cdxml_om import (
    BoundingBox,
    BuiltinColor,
    CDXMLDocument,
    CDXMLElement,
    Color,
    Font,
    Point2D,
    Point3D,
)
from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.canvas import Canvas, Part, PartKey

from .records import CorpusError

_KINDS = {model: kind for kind, model in OBJECT_BY_SPEC_ID.items()}


def create_canvas(document: CDXMLDocument) -> Canvas:
    """Use only public Canvas constructors, independent of the Canvas import adapters.

    Predeclare keys so that even a reaction preceding its participants can
    reference them. No source XML, IDs, resource indices or OM wrappers survive.
    """
    board = Canvas.from_template(document, unit="pt")
    keys = {element: PartKey() for element in document.find(CDXMLElement)}

    def argument(value: object) -> object:
        if isinstance(value, BuiltinColor):
            return value.name.lower()
        if isinstance(value, Color):
            return "#" + "".join(f"{round(v * 255):02x}" for v in (value.r, value.g, value.b))
        if isinstance(value, Font):
            return value.name
        if isinstance(value, CDXMLElement):
            return keys[value]
        if isinstance(value, Point3D):
            return value.x, value.y, value.z
        if isinstance(value, Point2D):
            return value.x, value.y
        if isinstance(value, BoundingBox):
            return value.left, value.top, value.right, value.bottom
        if isinstance(value, tuple):
            return tuple(argument(v) for v in cast(tuple[object, ...], value))
        return value

    def fields(item: CDXMLElement) -> dict[str, object]:
        values: dict[str, object] = {}
        for prop in OBJECT_METADATA[_KINDS[type(item)]].properties.values():
            if prop.name == "id" or not item.is_explicit(getattr(type(item), prop.name)):
                continue
            resource = prop.resource_reference
            values[prop.name] = argument(
                getattr(item, resource.field_name if resource else prop.name)
            )
        return values

    def part(item: CDXMLElement) -> Part:
        children = (part(child) for child in item.iter_children())
        return board.part(_KINDS[type(item)], *children, key=keys[item], **fields(item))

    for page in document.pages:
        box = page.bounding_box
        if box is None or box.left != 0 or box.top != 0:
            raise CorpusError("expected sample sheet at the drawing origin")
        settings = fields(page)
        for name in ("bounding_box", "width", "height"):
            settings.pop(name, None)
        board.add_page(
            width=box.right,
            height=box.bottom,
            settings=settings,
            parts=[part(item) for item in page.iter_children()],
        )
    return board
