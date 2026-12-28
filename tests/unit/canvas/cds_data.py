"""Small synthetic CDX records. No files or settings from a ChemDraw installation."""

from struct import pack


def prop(tag: int, data: bytes, *, extended: bool = False) -> bytes:
    if extended:
        return pack("<HHI", tag, 0xFFFF, len(data)) + data
    return pack("<HH", tag, len(data)) + data


def fixed(tag: int, value: float) -> bytes:
    return prop(tag, pack("<i", int(value * 65536)))


def obj(tag: int, *records: bytes) -> bytes:
    return pack("<HI", tag, 0) + b"".join(records) + bytes(2)


def cds(*records: bytes, reserved: int = 10) -> bytes:
    return b"VjCD0100\x04\x03\x02\x01" + bytes(reserved) + obj(0x8000, *records) + bytes(2)


def font(index: int, name: bytes, charset: int = 1252) -> bytes:
    return pack("<HHH", index, charset, len(name)) + name


def stationery() -> bytes:
    """Separate font and colour references, fractional units and nested overrides."""
    fonts = pack("<HH", 1, 3) + font(17, b"Georgia") + font(53, b"Arial") + font(81, b"Unused")
    palette = bytes.fromhex("ffefce 223344 446688 994422")
    colors = pack("<H", 4) + b"".join(bytes([channel, channel]) for channel in palette)
    return cds(
        prop(0x080A, pack("<HHHH", 53, 97, 195, 4)),
        prop(0x080B, pack("<HHHH", 17, 2, 246, 5)),
        prop(0x0301, pack("<H", 3)),
        prop(0x0302, pack("<H", 2)),
        prop(0x0442, b"\x01"),
        prop(0x0443, b"\x00"),
        prop(0x0444, b"\x01"),
        fixed(0x0803, 119.6),
        prop(0x0804, pack("<h", 157)),
        fixed(0x0805, 16.8),
        fixed(0x0806, 2.65),
        fixed(0x0807, 0.8),
        fixed(0x0808, 1.55),
        fixed(0x0809, 2.1),
        obj(0x8001, fixed(0x0807, 9), obj(0x8003, fixed(0x0805, 20))),
        prop(0x0100, fonts),
        prop(0x0300, colors),
    )
