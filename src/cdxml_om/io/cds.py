"""Read ChemDraw binary stationery into the document's existing style vocabulary.

Only document properties are portable. Page and object records are traversed
for framing, never imported as artwork. Numeric conversions below are confined
to the CDX wire format. CDXML already stores points, degrees and percentages.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from lxml import etree

from cdxml_om.core.errors import ParseError

from .cdxml import parse_cdxml_file, parse_cdxml_string

_SIGNATURE = b"VjCD0100\x04\x03\x02\x01"
_DOCUMENT = 0x8000
_FONT_TABLE = 0x0100
_COLOR_TABLE = 0x0300
_COLORS = {0x0301: "color", 0x0302: "bgcolor"}
_FLAGS = {
    0x0442: "ShowTerminalCarbonLabels",
    0x0443: "ShowNonTerminalCarbonLabels",
    0x0444: "HideImplicitHydrogens",
}
_ANGLE = 0x0803
_SPACING = 0x0804
_LENGTHS = {
    0x0805: "BondLength",
    0x0806: "BoldWidth",
    0x0807: "LineWidth",
    0x0808: "MarginWidth",
    0x0809: "HashSpacing",
    0x0822: "BondSpacingAbs",
}
_STYLES = {0x080A: "Label", 0x080B: "Caption"}


class _Reader:
    """A bounded cursor over the input or one length-delimited property."""

    def __init__(self, data: memoryview) -> None:
        self.data = data
        self.offset = 0

    def take(self, size: int) -> memoryview:
        start = self.offset
        if start + size > len(self.data):
            raise ParseError(f"truncated CDS record at byte {start}, expected {size} bytes")
        self.offset += size
        return self.data[start : self.offset]

    def integer(self, size: int = 2, *, signed: bool = False) -> int:
        return int.from_bytes(self.take(size), "little", signed=signed)

    def finish(self) -> None:
        if self.offset != len(self.data):
            raise ParseError(f"unexpected CDS data at byte {self.offset}")


def _records(data: bytes | bytearray) -> Iterator[tuple[int, _Reader]]:
    """Visit the root only, checking all object boundaries without recursion."""
    if not data.startswith(_SIGNATURE):
        raise ParseError("invalid ChemDraw CDS signature or byte order")
    # ChemDraw 25 starts the document at byte 22. The SDK also describes
    # a header with 16 reserved zero bytes, placing the object at byte 28.
    stream = _Reader(memoryview(data))
    stream.take(28 if data[22:28] == bytes(6) else 22)
    if stream.integer() != _DOCUMENT:
        raise ParseError("expected a ChemDraw CDS document object")
    stream.take(4)  # object ID
    depth = 1
    while depth:
        tag = stream.integer()
        if tag == 0:
            depth -= 1
        elif tag & 0x8000:
            stream.take(4)
            depth += 1
        else:
            size = stream.integer()
            if size == 0xFFFF:
                size = stream.integer(4)
            payload = stream.take(size)
            if depth == 1:
                yield tag, _Reader(payload)
    if stream.integer() != 0:
        raise ParseError("expected the CDS end marker")
    stream.finish()


def _font_name(raw: bytes, charset: int, platform: int) -> str:
    # Modern writers may use UTF-8 even for a legacy font character set.
    try:
        name = raw.decode("utf-8")
    except UnicodeDecodeError:
        if charset in (0, 1):
            encoding = "mac_roman" if platform == 0 else "cp1252"
        elif charset == 10000:
            encoding = "mac_roman"
        else:
            encoding = f"cp{charset}"
        try:
            name = raw.decode(encoding)
        except (LookupError, UnicodeDecodeError) as exc:
            raise ParseError(f"invalid CDS font name for character set {charset}") from exc
    if not name.strip() or not all(c.isprintable() for c in name):
        raise ParseError("invalid CDS font family name")
    return name


def _fonts(root: etree.Element, record: _Reader) -> None:
    table = etree.SubElement(root, "fonttable")
    platform = record.integer()
    seen: set[int] = set()
    for _ in range(record.integer()):
        index = record.integer()
        if index in seen:
            raise ParseError(f"duplicate CDS font ID {index}")
        seen.add(index)
        charset = record.integer()
        name = _font_name(bytes(record.take(record.integer())), charset, platform)
        etree.SubElement(table, "font", id=str(index), name=name)


def _colors(root: etree.Element, record: _Reader) -> None:
    table = etree.SubElement(root, "colortable")
    for _ in range(record.integer()):
        color = etree.SubElement(table, "color")
        for channel in "rgb":
            color.set(channel, str(record.integer() / 65535))


def _text_style(root: etree.Element, prefix: str, record: _Reader) -> None:
    font, face, size, color = (record.integer() for _ in range(4))
    root.set(prefix + "Font", str(font))
    root.set(prefix + "Size", str(size / 20))
    if face:
        root.set(prefix + "Face", str(face))
    # In a ChemDraw style run slot 3 denotes the document foreground.
    if color != 3:
        root.set(prefix + "Color", str(color))


def parse_cds(data: bytes | bytearray) -> etree.ElementTree:
    """Build a private defaults-only tree for the normal typed resource resolver."""
    root = etree.Element("CDXML")
    seen: set[int] = set()
    for tag, record in _records(data):
        if tag in seen:
            raise ParseError(f"duplicate CDS document property 0x{tag:04x}")
        if tag == _FONT_TABLE:
            _fonts(root, record)
        elif tag == _COLOR_TABLE:
            _colors(root, record)
        elif tag in _COLORS:
            root.set(_COLORS[tag], str(record.integer()))
        elif tag in _FLAGS:
            flag = record.integer(1)
            if flag not in (0, 1):
                raise ParseError(f"invalid CDS flag 0x{tag:04x}")
            root.set(_FLAGS[tag], "yes" if flag else "no")
        elif tag in _STYLES:
            _text_style(root, _STYLES[tag], record)
        elif tag == _SPACING:
            root.set("BondSpacing", str(record.integer(signed=True) / 10))
        elif tag == _ANGLE or tag in _LENGTHS:
            # ChemDraw exports angles with six significant figures and lengths
            # to hundredths of a point (14.4 pt is stored as 14.399993896484375).
            number = record.integer(4, signed=True) / 65536
            if tag == _ANGLE:
                root.set("ChainAngle", format(number, ".6g"))
            else:
                root.set(_LENGTHS[tag], str(round(number, 2)))
        else:
            continue
        record.finish()
        seen.add(tag)
    return etree.ElementTree(root)


def parse_style_source(source: Path | str | bytes | bytearray) -> etree.ElementTree:
    """A Path names a file. Strings contain XML. Binary input carries its own signature."""
    if isinstance(source, Path):
        if source.suffix.lower() != ".cds":
            return parse_cdxml_file(source)
        try:
            return parse_cds(source.read_bytes())
        except (OSError, ParseError) as exc:
            raise ParseError(f"could not parse CDS file {source}: {exc}") from exc
    if not isinstance(source, str) and source.startswith(b"VjCD"):
        return parse_cds(source)
    return parse_cdxml_string(source)
