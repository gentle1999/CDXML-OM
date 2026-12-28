"""Read reusable drawing standards independently of object and resource identities."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TypeVar

from cdxml_om.core.document import CDXMLDocument
from cdxml_om.geometry.style import fixed_bond_spacing

from ..appearance import Ink, Length, Setting, Typeface
from ..coordinates import Unit
from ..style import RGB
from ..stylesheet import StyleSettings
from .appearance import read_defaults

S = TypeVar("S", bound=StyleSettings)


def extract_style(sheet: type[S], document: CDXMLDocument) -> S:
    with document.__cdxml_operation__():
        width, defaults = read_defaults(document, strict=True)
        return read_style(sheet, width, defaults, strict=True)


def read_style(
    sheet: type[S], width: float | None, defaults: Iterable[Setting], *, strict: bool = False
) -> S:
    """Extract portable settings only. Leave malformed values on the source drawing."""
    values = {row.name: row.value for row in defaults}
    base = sheet()

    def points(value: float) -> float:
        physical = Unit.CM.convert(value, Unit.PT)
        return round(physical, 12) or physical

    def length(key: str, fallback: float) -> float:
        value = values.get(key)
        if isinstance(value, Length) and (
            strict or value.cm > 0 or (value.cm == 0 and key == "margin_width")
        ):
            return points(value.cm)
        return fallback

    def measurement(key: str, upper: float) -> float | None:
        value = values.get(key)
        if isinstance(value, float) and (strict or 0 < value <= upper):
            return value
        return None

    def face(key: str) -> int | None:
        value = values.get(key)
        if type(value) is int and (strict or 0 <= value <= 65535):
            return value
        return None

    def count(key: str) -> int | None:
        value = values.get(key)
        return value if type(value) is int and (strict or value > 0) else None

    def flag(key: str) -> bool | None:
        value = values.get(key)
        return value if isinstance(value, bool) else None

    def ink(key: str) -> RGB | None:
        value = values.get(key)
        return value.color if isinstance(value, Ink) else None

    def font(key: str, fallback: str) -> str:
        value = values.get(key)
        return value.family if isinstance(value, Typeface) and value.family.strip() else fallback

    spacing = measurement("bond_spacing", 65535)
    absolute = values.get("bond_spacing_abs")
    fixed = fixed_bond_spacing(
        points(absolute.cm) if isinstance(absolute, Length) else None, spacing
    )
    return sheet(
        line_width=points(width)
        if width is not None and (strict or width > 0)
        else base.line_width,
        bold_width=length("bold_width", base.bold_width),
        hash_spacing=length("hash_spacing", base.hash_spacing),
        margin_width=length("margin_width", base.margin_width),
        bond_length=length("bond_length", base.bond_length),
        bond_spacing=spacing if fixed is None else None,
        bond_spacing_abs=fixed if strict or fixed else None,
        chain_angle=measurement("chain_angle", 180),
        residue_wrap_count=count("residue_wrap_count"),
        residue_block_count=count("residue_block_count"),
        label_font=font("label_font", base.label_font),
        caption_font=font("caption_font", base.caption_font),
        label_size=length("label_size", base.label_size),
        caption_size=length("caption_size", base.caption_size),
        label_face=face("label_face"),
        caption_face=face("caption_face"),
        foreground=ink("color"),
        background=ink("bgcolor"),
        label_color=ink("label_color"),
        caption_color=ink("caption_color"),
        show_terminal_carbon_labels=flag("show_terminal_carbon_labels"),
        show_non_terminal_carbon_labels=flag("show_non_terminal_carbon_labels"),
        hide_implicit_hydrogens=flag("hide_implicit_hydrogens"),
    )
