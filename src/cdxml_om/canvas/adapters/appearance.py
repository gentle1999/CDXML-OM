"""Read and project explicit visual defaults with physical lengths in centimetres."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import fields
from enum import Enum
from typing import TYPE_CHECKING

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated.models import Arrow, Graphic, Group, Page, Text
from cdxml_om.core.errors import CodecError, ReferenceResolutionError, ResourceResolutionError
from cdxml_om.core.geometry import BoundingBox, Point2D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.resources import BuiltinColor

from ..appearance import Frame, Ink, Length, Offset, Setting, Typeface, Value
from ..coordinates import Unit, Units
from ..style import RGB
from ..stylesheet import StyleSettings
from .dependencies import COMPONENT_IDS
from .readers import optional

if TYPE_CHECKING:
    from cdxml_om.core.document import CDXMLDocument

    from .context import Projection


_PORTABLE = frozenset(f.name for f in fields(StyleSettings)) | {"color", "bgcolor"}
_BACKGROUND = frozenset(("alpha", "bgalpha", "color", "bgcolor"))
PAPER_FIELDS = _BACKGROUND | {
    "bounds_in_parent",
    "drawing_space",
    "page_definition",
    "header",
    "footer",
    "header_position",
    "footer_position",
    "height_pages",
    "width_pages",
    "print_trim_marks",
    "page_overlap",
}
_DEFAULTS = _BACKGROUND | {
    "show_residue_id",
    "residue_zig_zag",
    "number_residue_blocks",
    "show_prime_labels",
    "show_sequence_unlinked_branches",
    "show_sequence_termini",
    "show_sequence_bonds",
    "amino_acid_termini",
    "residue_wrap_count",
    "residue_block_count",
    "interpret_chemically",
    "chain_angle",
    "fix_in_place_gap",
    "fix_in_place_extent",
    "window_is_zoomed",
    "window_size",
    "window_position",
    "magnification",
    "print_margins",
    # On reopen the Mac application wraps captions to the printable area,
    # even when the CDXML page already declares its width and height.
    "mac_print_info",
    "win_print_info",
    "label_font",
    "label_color",
    "label_face",
    "label_size",
    "label_line_height",
    "label_justification",
    "caption_font",
    "caption_color",
    "caption_face",
    "caption_size",
    "caption_line_height",
    "caption_justification",
    "show_terminal_carbon_labels",
    "show_non_terminal_carbon_labels",
    "hide_implicit_hydrogens",
    "show_atom_stereo",
    "show_atom_number",
    "show_atom_enhanced_stereo",
    "show_atom_query",
    "show_bond_stereo",
    "show_bond_query",
    "show_bond_rxn",
    "fractional_widths",
    "bond_spacing",
    "bold_width",
    "hash_spacing",
    "margin_width",
    "bond_length",
    "bond_spacing_abs",
}
_LENGTHS = frozenset(
    (
        "label_size",
        "caption_size",
        "bold_width",
        "hash_spacing",
        "margin_width",
        "bond_length",
        "bond_spacing_abs",
        "header_position",
        "footer_position",
        "page_overlap",
    )
)


def cm(value: float) -> float:
    return Unit.PT.convert(value, Unit.CM)


def palette(doc: CDXMLDocument, index: int, *, strict: bool = False) -> RGB:
    """Read a color without opening a writable canvas projection."""
    try:
        row = doc.__cdxml_resource__("color", index)
    except ResourceResolutionError as error:
        if strict or error.reason == "ambiguous":
            raise
        return RGB(0, 0, 0)
    if isinstance(row, BuiltinColor):
        return RGB(255, 255, 255) if row is BuiltinColor.WHITE else RGB(0, 0, 0)
    return RGB(*(min(255, max(0, round((v or 0) * 255))) for v in (row.r, row.g, row.b)))


def resource(
    doc: CDXMLDocument, kind: str, index: int, *, strict: bool = False
) -> Ink | Typeface | None:
    if kind == "color":
        return Ink(palette(doc, index, strict=strict))
    if kind == "font":
        row = doc.__cdxml_resource__("font", index)
        if row.name:
            return Typeface(row.name)
    return None


def parameter(ctx: Projection, value: Value) -> float | int | str | Enum:
    if isinstance(value, Typeface):
        return ctx.font(value.family)
    if isinstance(value, Ink):
        return ctx.color(value.color)
    if isinstance(value, Length):
        return round(Unit.CM.convert(value.cm, Unit.PT), 12)
    return value


# Options with no independent placement or editing control. Read only
# declared fields, resolving colours and typefaces before leaving the source.
_PEN = frozenset({"ignore_warnings", "fade_percent"})
_OPTIONS: dict[type[CDXMLElement], frozenset[str]] = {
    Group: frozenset({"integral"}),
    Graphic: _PEN,
    Arrow: _PEN,
    Text: frozenset(
        {
            "warning",
            "ignore_warnings",
            "chem_prop_name",
            "caption_font",
            "caption_face",
            "label_face",
            "label_alignment",
            "label_justification",
            "label_line_height",
        }
    ),
}


def component_settings(native: CDXMLElement) -> tuple[Setting, ...]:
    names = _OPTIONS.get(type(native))
    return tuple(_read(native, names)) if names else ()


def _read(
    native: CDXMLElement, names: frozenset[str], *, strict: bool = False
) -> Iterable[Setting]:
    for key, prop in OBJECT_METADATA[COMPONENT_IDS[type(native)]].properties.items():
        if strict and prop.name not in _PORTABLE:
            continue
        if prop.name not in names or not native.is_explicit(getattr(type(native), prop.name)):
            continue
        try:
            value = native.document.__cdxml_field__(native, key)
            if prop.resource_reference and isinstance(value, int):
                value = resource(
                    native.document, prop.resource_reference.target, value, strict=strict
                )
                if strict and (
                    value is None or isinstance(value, Typeface) and not value.family.strip()
                ):
                    raise ValueError(f"invalid resource for {prop.name}")
            elif prop.name in _LENGTHS and isinstance(value, (int, float)):
                value = Length(cm(value))
            if isinstance(value, Point2D):
                yield Setting(prop.name, Offset(cm(value.x), cm(value.y)))
            elif isinstance(value, BoundingBox):
                yield Setting(
                    prop.name,
                    Frame(cm(value.left), cm(value.top), cm(value.right), cm(value.bottom)),
                )
            elif isinstance(value, (Length, Ink, Typeface, Enum, str, bytes, int, float)):
                yield Setting(prop.name, value)
        except (CodecError, ReferenceResolutionError):
            if strict:
                raise
            # Unreadable declarations remain available to validation on the source.
            continue


def page_settings(page: Page) -> tuple[Setting, ...]:
    return tuple(_read(page, PAPER_FIELDS))


def read_defaults(
    doc: CDXMLDocument, *, strict: bool = False
) -> tuple[float | None, tuple[Setting, ...]]:
    root = doc.root
    line = root.line_width if strict else optional(lambda: root.line_width)
    width = cm(line) if line is not None and (strict or line > 0) else None
    return width, tuple(_read(root, _DEFAULTS, strict=strict))


def configure(ctx: Projection, native: CDXMLElement, settings: Iterable[Setting]) -> None:
    for setting in settings:
        value = setting.value
        if isinstance(value, (Offset, Frame)):
            lengths = (round(Unit.CM.convert(v, Unit.PT), 12) for v in value)
            setattr(
                native,
                setting.name,
                Point2D(*lengths) if isinstance(value, Offset) else BoundingBox(*lengths),
            )
        elif isinstance(value, bytes):
            setattr(native, setting.name, value)
        else:
            setattr(native, setting.name, parameter(ctx, value))


def apply_defaults(ctx: Projection, units: Units) -> None:
    root = ctx.doc.root
    width = round(Unit.CM.convert(units.stroke_cm, Unit.PT), 12)
    if style := units.presentation:
        root.line_width = width
        configure(ctx, root, style.defaults)
        return
    sheet = units.stylesheet
    root.label_font = ctx.font(sheet.label_font)
    root.caption_font = ctx.font(sheet.caption_font)
    root.label_size, root.caption_size = sheet.label_size, sheet.caption_size
    root.line_width, root.bold_width = sheet.line_width, sheet.bold_width
    root.hash_spacing, root.margin_width = sheet.hash_spacing, sheet.margin_width
    root.bond_length = sheet.bond_length
    if sheet.bond_spacing_abs is None:
        root.bond_spacing = sheet.bond_spacing
    else:
        # ChemDraw activates fixed spacing only for a signed negative distance.
        root.bond_spacing_abs = -sheet.bond_spacing_abs
    for name in (
        "chain_angle",
        "residue_wrap_count",
        "residue_block_count",
        "label_face",
        "caption_face",
        "show_terminal_carbon_labels",
        "show_non_terminal_carbon_labels",
        "hide_implicit_hydrogens",
    ):
        if (value := getattr(sheet, name)) is not None:
            setattr(root, name, value)
    for key, attr in (
        ("color", "foreground"),
        ("bgcolor", "background"),
        ("label_color", "label_color"),
        ("caption_color", "caption_color"),
    ):
        if isinstance(ink := getattr(sheet, attr), RGB):
            setattr(root, key, ctx.color(ink))
