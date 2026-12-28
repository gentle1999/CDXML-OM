"""Bidirectional representation of explicit chemistry captions and their styled runs."""

from __future__ import annotations

from math import isclose

from cdxml_om._generated.creation import TextRunValues, TextValues
from cdxml_om._generated.enums import NodeType
from cdxml_om._generated.models import Node, Text, TextRun
from cdxml_om.core.elements import HYDROGEN_ISOTOPES
from cdxml_om.geometry.coordinates import STORED
from cdxml_om.geometry.coordinates.bindings import ROTATION_UNITS_PER_DEGREE
from cdxml_om.geometry.style import scaled_length
from cdxml_om.geometry.text.metrics import measure_frame
from cdxml_om.geometry.text.styles import styles

from ...chemistry import AtomSpec, AtomText, DefinitionSource, Glyph, LabelSource, TypeStyle
from ...coordinates import Point, Unit
from ...parts import Angle
from ...structure import Atom, Molecule, symbol_spans
from ...style import Align, Lettering, rgb
from .. import runs
from ..context import Projection
from ..readers import optional
from ..roles import Hint, Role, hint
from .values import Scale, explicit, name


def extended(text: Text) -> bool:
    return text.has_extra_data(
        Text.id.property_id,
        Text.color.property_id,
        Text.position.property_id,
        Text.bounding_box.property_id,
        Text.justification.property_id,
        Text.label_alignment.property_id,
        Text.label_justification.property_id,
    )


def label_source(
    ctx: Projection,
    node: Node,
    symbol: str,
    authored: Align | None,
    zoom: float,
    definition: DefinitionSource | None,
) -> LabelSource:
    """An authorship marker survives external edits. Only regenerate matching labels."""
    if authored is None:
        return LabelSource.EXPLICIT
    if definition in (DefinitionSource.CUSTOM, DefinitionSource.REFERENCED):
        return LabelSource.OVERRIDE
    if node.charge or node.num_hydrogens or (node.isotope and symbol not in HYDROGEN_ISOTOPES):
        return LabelSource.OVERRIDE
    if not node.texts:
        # The optional scaled size of an implicit carbon is generated.
        # A different element or explicit node-level size belongs to the source.
        if (
            symbol != "C"
            or node.is_explicit(Node.element)
            or (
                node.label_size is not None
                and (
                    zoom == 1
                    or not isclose(
                        node.label_size, scaled_length(ctx.doc.root.label_size or 10, zoom)
                    )
                )
            )
        ):
            return LabelSource.OVERRIDE
        return LabelSource.AUTOMATIC
    if len(node.texts) != 1:
        return LabelSource.OVERRIDE
    text = node.texts[0]
    if (
        text.position is None
        or text.color != node.color
        or text.document.references_to(text)
        or extended(text)
        or any(
            value.value.lower() != authored.value
            for value in (text.justification, text.label_alignment, text.label_justification)
        )
        or not text.runs
        or not (size := text.runs[0].size)
    ):
        return LabelSource.OVERRIDE
    # Condensed labels carry their own explicitly decoded spans. A simple
    # element or generated abbreviation must also match its expected runs.
    if node.node_type is not NodeType.FRAGMENT:
        style = Lettering(
            symbol_spans(symbol),
            rgb(ctx.atom_ink(node)),
            authored,
            Unit.PT.convert(size, Unit.CM),
            False,
            False,
        )
        if not runs.matches_formula(text, style, size):
            return LabelSource.OVERRIDE
    saved, measured = text.bounding_box, measure_frame(text)
    if saved != measured and (
        saved is None
        or measured is None
        or not all(
            isclose(left, right, rel_tol=0, abs_tol=1e-8)
            for left, right in (
                (saved.left, measured.left),
                (saved.top, measured.top),
                (saved.right, measured.right),
                (saved.bottom, measured.bottom),
            )
        )
    ):
        return LabelSource.OVERRIDE
    return LabelSource.AUTOMATIC


def read_text(scale: Scale, node: Node, text: Text, origin: Point) -> AtomText:
    point = text.position
    baseline = (point.x, point.y) if point else origin
    frame = None
    if (box := text.bounding_box) is not None:
        frame = (
            scale.offset((box.left, box.top), baseline),
            scale.offset((box.right, box.bottom), baseline),
        )
    glyphs: list[Glyph] = []
    for run, style in styles(text, node):
        glyphs.append(
            Glyph(
                run.content,
                TypeStyle(
                    font=name(explicit(run, TextRun.font_resource)),
                    size_cm=scale.length(style.size),
                    face=run.face,
                    color=scale.color(run.color) if run.color != node.color else None,
                ),
                run.alpha,
                inherited_size=run.size is None,
                atom_color=run.color == node.color and run.is_explicit(TextRun.color),
            )
        )
    return AtomText(
        glyphs=tuple(glyphs),
        manual=hint(text, Hint.ROLE) == Role.MANUAL_LABEL,
        layer=explicit(text, Text.z),
        atom_color=text.color == node.color and text.is_explicit(Text.color),
        offset_cm=scale.offset(baseline, origin) if point else None,
        frame_cm=frame,
        color=scale.color(text.color) if text.color != node.color else None,
        alpha=text.alpha,
        visible=explicit(text, Text.visible),
        rotation=Angle(STORED.rotation(text)) if text.is_explicit(Text.rotation_angle) else None,
        line_height=text.line_height,
        line_starts=text.line_starts,
        wrap_cm=scale.length(text.word_wrap_width),
        alignment=explicit(text, Text.label_alignment),
        justification=explicit(text, Text.justification),
        label=scale.label(text),
        label_justification=explicit(text, Text.label_justification),
        label_line_height=text.label_line_height,
        caption=TypeStyle(
            font=optional(lambda: name(text.caption_font_resource)),
            size_cm=scale.length(text.caption_size),
            face=text.caption_face,
            color=scale.color(text.caption_color),
        ),
        caption_justification=explicit(text, Text.caption_justification),
        caption_line_height=text.caption_line_height,
        interpret_chemically=explicit(text, Text.interpret_chemically),
        ignore_warnings=explicit(text, Text.ignore_warnings),
        warning=text.warning,
    )


def text_values(scale: Scale, text: AtomText, origin: Point, color: int | None) -> TextValues:
    point = scale.point(text.offset_cm, origin) if text.offset_cm is not None else None
    frame = None
    if text.frame_cm is not None:
        start, end = text.frame_cm
        frame = (*scale.point(start, point or origin), *scale.point(end, point or origin))
    wrap = scale.points(text.wrap_cm)
    return TextValues(
        position=point,
        bounding_box=frame,
        color=color if text.atom_color else scale.index(text.color),
        z=text.layer,
        alpha=text.alpha,
        visible=text.visible,
        rotation_angle=text.rotation.degrees * ROTATION_UNITS_PER_DEGREE if text.rotation else None,
        line_height=text.line_height,
        line_starts=text.line_starts,
        word_wrap_width=round(wrap) if wrap is not None else None,
        label_alignment=text.alignment,
        justification=text.justification,
        label_font=scale.font(text.label),
        label_size=scale.points(text.label.size_cm),
        label_face=text.label.face,
        label_color=scale.index(text.label.color),
        label_justification=text.label_justification,
        label_line_height=text.label_line_height,
        caption_font=scale.font(text.caption),
        caption_size=scale.points(text.caption.size_cm),
        caption_face=text.caption.face,
        caption_color=scale.index(text.caption.color),
        caption_justification=text.caption_justification,
        caption_line_height=text.caption_line_height,
        interpret_chemically=text.interpret_chemically,
        ignore_warnings=text.ignore_warnings,
        warning=text.warning,
    )


def write_labels(ctx: Projection, atom: Atom | Molecule, node: Node, spec: AtomSpec) -> None:
    scale = Scale(ctx, ctx.zoom(atom))
    origin = ctx.point(atom, atom.world.origin)
    for caption in spec.letters:
        text = node.texts.create(**text_values(scale, caption, origin, node.color))
        rows = [
            TextRunValues(
                content=glyph.text,
                font_id=scale.font(glyph.style),
                face=glyph.style.face,
                color=node.color if glyph.atom_color else scale.index(glyph.style.color),
                size=(
                    None
                    if glyph.inherited_size and scale.zoom == spec.inherited_zoom
                    else scale.points(glyph.style.size_cm)
                ),
                alpha=glyph.alpha,
            )
            for glyph in caption.glyphs
        ]
        text.runs.create_many(rows)
        if caption.manual:
            ctx.relations.mark(text, Role.MANUAL_LABEL)
        ctx.alias(atom, text)
