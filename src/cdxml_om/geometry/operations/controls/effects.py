"""A component declares which non-spatial fields affect its geometry.

Spatial controls are already typed bindings. Style, content and reference
edits need an additional declaration to identify the affected measurements.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Protocol

from cdxml_om._generated.models import Arrow, Bond, Node, Text

from ...effects import Effect as Effect


class _Property(Protocol):
    property_id: str


def affects(effect: Effect, *fields: _Property) -> Mapping[str, Effect]:
    return MappingProxyType({field.property_id: effect for field in fields})


def combine(*groups: Mapping[str, Effect]) -> Mapping[str, Effect]:
    """A document default can affect several independent component families."""
    result: dict[str, Effect] = {}
    for fields in groups:
        for key, effect in fields.items():
            result[key] = result.get(key, Effect.NONE) | effect
    return MappingProxyType(result)


PAINT = affects(Effect.PAINT, Bond.color, Bond.bgcolor)
GLYPH_COLOR = affects(Effect.GLYPH_COLOR, Text.color, Text.label_color, Text.caption_color)
VISIBILITY = affects(Effect.VISIBILITY, Text.visible, Text.superseded_by)
LABELS = affects(
    Effect.LABELS,
    Text.label_size,
    Text.label_font,
    Text.label_face,
    Text.label_justification,
    Text.label_line_height,
)
CAPTIONS = affects(
    Effect.CAPTIONS,
    Text.caption_size,
    Text.caption_font,
    Text.caption_face,
    Text.caption_justification,
    Text.caption_line_height,
)
STROKES = affects(Effect.DRAWING, Arrow.line_width, Arrow.bold_width, Arrow.hash_spacing)
ATOMS = affects(
    Effect.MOLECULE,
    Node.hide_implicit_hydrogens,
    Node.show_sequence_termini,
    Node.show_terminal_carbon_labels,
    Node.show_non_terminal_carbon_labels,
)
BONDS = affects(
    Effect.MOLECULE,
    Bond.bond_spacing,
    Bond.bond_spacing_abs,
    Bond.line_width,
    Bond.bold_width,
    Bond.margin_width,
    Bond.hash_spacing,
)
