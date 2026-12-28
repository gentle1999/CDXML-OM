"""Immutable drawing defaults. Style lengths use points, independent of canvas units."""

from __future__ import annotations

from dataclasses import dataclass

from .coordinates import Unit, number, positive
from .style import RGB, FontFace, rgb


def validate_residue_count(value: int | None) -> None:
    if value is not None and (type(value) is not int or value <= 0):
        raise ValueError("residues per line and per block must be positive integers")


@dataclass(frozen=True, slots=True, kw_only=True)
class StyleSettings:
    """A physical drawing standard, independent of a document's resource indices.

    All lengths and font sizes are in points. Bond spacing is a percentage of
    each actual bond unless an absolute spacing in points is supplied.
    """

    bond_length: float = 14.4
    bond_spacing: float | None = 18
    bond_spacing_abs: float | None = None
    chain_angle: float | None = None
    residue_wrap_count: int | None = None
    residue_block_count: int | None = None
    line_width: float = 0.6
    bold_width: float = 2.01
    hash_spacing: float = 2.49
    margin_width: float = 1.59
    label_font: str = "Arial"
    label_size: float = 10
    label_face: int | None = None
    caption_font: str = "Arial"
    caption_size: float = 10
    caption_face: int | None = None
    foreground: str | RGB | None = None
    background: str | RGB | None = None
    label_color: str | RGB | None = None
    caption_color: str | RGB | None = None
    show_terminal_carbon_labels: bool | None = None
    show_non_terminal_carbon_labels: bool | None = None
    hide_implicit_hydrogens: bool | None = None

    def __post_init__(self) -> None:
        validate_residue_count(self.residue_wrap_count)
        validate_residue_count(self.residue_block_count)
        for length in (
            self.bond_length,
            self.line_width,
            self.bold_width,
            self.hash_spacing,
            self.label_size,
            self.caption_size,
        ):
            positive(length)
        if number(self.margin_width) < 0:
            raise ValueError("margin width cannot be negative")
        if self.bond_spacing is not None and not 0 < number(self.bond_spacing) <= 65535:
            raise ValueError("bond spacing must be a positive percentage up to 65535")
        if self.bond_spacing_abs is not None:
            positive(self.bond_spacing_abs)
            object.__setattr__(self, "bond_spacing", None)
        elif self.bond_spacing is None:
            object.__setattr__(self, "bond_spacing", 18)
        if self.chain_angle is not None and not 0 < number(self.chain_angle) <= 180:
            raise ValueError("chain angle must be positive and at most 180 degrees")
        for name in (self.caption_font, self.label_font):
            if type(name) is not str or not name.strip() or "\x00" in name:
                raise ValueError("a font needs a family name")
        for attribute in ("caption_face", "label_face"):
            mask = getattr(self, attribute)
            if mask is not None:
                if type(mask) not in (int, FontFace) or not 0 <= mask <= 65535:
                    raise ValueError("font face must be an unsigned 16-bit mask")
                object.__setattr__(self, attribute, FontFace(mask))
        for flag in (
            self.show_terminal_carbon_labels,
            self.show_non_terminal_carbon_labels,
            self.hide_implicit_hydrogens,
        ):
            if flag is not None and type(flag) is not bool:
                raise TypeError("a label visibility flag must be a boolean")
        for key in ("foreground", "background", "label_color", "caption_color"):
            color = getattr(self, key)
            if color is not None:
                if not isinstance(color, (str, RGB)):
                    raise TypeError("a style colour must be a named colour, RGB or #rrggbb")
                object.__setattr__(self, key, rgb(color))

    @property
    def ink(self) -> RGB:
        return rgb(self.foreground or "black")

    @property
    def atom_ink(self) -> RGB:
        return rgb(self.label_color) if self.label_color is not None else self.ink

    @property
    def caption_ink(self) -> RGB:
        return rgb(self.caption_color) if self.caption_color is not None else self.ink

    def bond_length_in(self, unit: Unit | str) -> float:
        """Return the construction length in the specified input unit."""
        return Unit.PT.convert(self.bond_length, unit)
