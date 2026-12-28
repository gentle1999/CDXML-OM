"""Equivalent native and logical editors for transaction boundary checks."""

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas, Text

SOURCE = (
    '<CDXML><page id="7" BoundingBox="0 0 150 120">'
    '<t id="1" p="12 30"><s>first</s></t><t id="2" p="52 26"><s>second</s></t>'
    "</page></CDXML>"
)


def scene(kind):
    if kind == "native":
        owner = CDXMLDocument.from_string(SOURCE)
        return owner, owner.get(1).geometry
    if kind == "imported":
        owner = Canvas.from_string(SOURCE, unit="pt")
    else:
        owner = Canvas(unit="pt")
        page = owner.add_page(width=150, height=120)
        page.text("first", at=(12, 30))
        page.text("second", at=(52, 26))
        owner.layout()
    return owner, owner.find(Text)[0]


def xml(owner):
    if isinstance(owner, CDXMLDocument):
        return owner.to_string()
    return owner.to_cdxml()


def x(moving):
    if isinstance(moving, Text):
        return moving.position[0]
    return moving.position.x
