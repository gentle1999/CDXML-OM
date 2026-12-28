"""Rich captions and molecular labels share the existing OM text measurements."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from math import isclose

from cdxml_om._generated.creation import TextValues
from cdxml_om._generated.enums import Justification, LabelJustification
from cdxml_om._generated.models import Font, Node, Text, TextRun
from cdxml_om.geometry.coordinates import STORED
from cdxml_om.geometry.coordinates.bindings import BOX, POSITION, RUN_SIZE, rotation_input
from cdxml_om.geometry.effects import Effect
from cdxml_om.geometry.operations.context import FollowerTarget
from cdxml_om.geometry.style import scaled_length
from cdxml_om.geometry.text.metrics import box_baseline_offset, measure_frame
from cdxml_om.geometry.text.styles import alignment_of, arial_advance, styles
from cdxml_om.geometry.text.styles import first as first_value

from ..changes import Control
from ..coordinates import Point, Space, Unit
from ..drawing import Level, Surface
from ..drawing import Text as Caption
from ..structure import Atom, Condensed, symbol_spans
from ..style import (
    AUTO_MARGINS,
    Align,
    FontFace,
    Lettering,
    Script,
    Span,
    TextStyle,
    rgb,
    styled_spans,
)
from . import bounds, frames, lettering, runs
from .context import Delta, MemberContainer, Projection, points, pt
from .dependencies import FONT_LOOKUP, MARKERS, Dependencies, Relation, ports
from .inputs import CAPTION_METRICS, LABEL_METRICS, RUN_FACE, RUN_SIZES
from .program import distribute
from .protocol import Motion, define, derive, on, reads
from .readers import optional
from .roles import Hint, Role, linked, magnification

_ALIGN = {
    Align.LEFT: Justification.LEFT,
    Align.CENTER: Justification.CENTER,
    Align.RIGHT: Justification.RIGHT,
}


def _font_size(cm: float, zoom: float) -> float:
    """Use the native text scaling precision, preserving positive sub-point sizes."""
    return scaled_length(Unit.CM.convert(cm, Unit.PT), zoom)


def caption(
    ctx: Projection,
    parent: MemberContainer,
    style: Lettering,
    point: Point | None,
    *,
    z: int,
    zoom: float = 1,
    angle: float = 0,
    box_placement: bool = False,
) -> Text:
    fields = TextValues(
        position=point,
        rotation_angle=rotation_input(angle),
        color=ctx.color(style.color),
        z=z,
    )
    fields.update(lettering.caption_fields(style, ctx.doc.root.caption_line_height))
    text = parent.texts.create(**fields)
    runs.create(ctx, text, style, _font_size(style.size_cm, zoom), formula=False)
    # A stack assigns the final position and frame together. Do not publish
    # a provisional origin or measure an unplaced caption twice.
    if (
        point is not None
        and (
            box := lettering.frame(text, style.paragraph, baseline=point if box_placement else None)
        )
        is not None
    ):
        text.bounding_box = box
        if box_placement:
            text.position = None
    return text


def label_anchor(
    symbol: str,
    align: Align,
    spans: tuple[Span, ...],
    point: Point,
    size: float,
    *,
    vertical: bool = False,
) -> Point:
    x, y = point
    offset = 0.39
    if align is Align.RIGHT:
        x += arial_advance(symbol[-1], size) / 2
    elif align is Align.LEFT:
        if spans[0].script is Script.SUPER and len(spans) > 1:
            prefix = arial_advance(spans[0].text, size * 0.75)
            # An upright terminal bond points to the leading superscript.
            # A horizontal one attaches to the first full-height letter.
            if vertical:
                x -= prefix / 2
                offset = 0.3935
            else:
                x -= prefix + arial_advance(spans[1].text[0], size) / 2
        else:
            x -= arial_advance(symbol[0], size) / 2
    return points(x), points(y + offset * size)


def label_placement(
    ctx: Projection, atom: Atom, spans: tuple[Span, ...], *, vertical: bool = False
) -> tuple[Point, float]:
    """Resolve fresh and retained glyphs against the current upright local axes."""
    point = ctx.point(atom, atom.world.origin)
    zoom = ctx.zoom(atom)
    label = atom.label_geometry
    size = (
        _font_size(label.sizes_cm[0], zoom)
        if label
        else scaled_length(atom.units.stylesheet.label_size, zoom)
    )
    if label is not None and label.offset_cm is not None:
        dx, dy = label.offset_cm
        return (point[0] + pt(dx * zoom), point[1] + pt(dy * zoom)), size
    return label_anchor(atom.symbol, atom.align, spans, point, size, vertical=vertical), size


def atom_label(ctx: Projection, node: Node, atom: Atom, *, vertical: bool = False) -> None:
    """Position the attachment glyph on the atom, keeping chemistry labels upright."""
    ctx.require_inputs(LABEL_METRICS | ports(Node.color))
    spans = atom.spans if isinstance(atom, Condensed) else symbol_spans(atom.symbol)
    align = atom.align
    origin, size = label_placement(ctx, atom, spans, vertical=vertical)
    alignment = _ALIGN[align]
    text = node.texts.create(
        position=origin,
        justification=alignment,
        label_justification=LabelJustification(alignment.value),
        label_alignment=LabelJustification(alignment.value),
        # Preserve an inherited node colour. Baking the document's current
        # default into a glyph would turn it into a permanent span override.
        color=node.color,
    )
    sheet = atom.units.stylesheet
    face = sheet.label_face or 0
    style = Lettering(
        styled_spans(spans, sheet.label_font, face),
        atom.color,
        align,
        Unit.PT.convert(size, Unit.CM),
        bool(face & FontFace.BOLD),
        bool(face & FontFace.ITALIC),
    )
    runs.create(ctx, text, style, size, formula=not isinstance(atom, Condensed))
    # The frame moves with its atom. Rounding its absolute edges here would
    # leave the final placement dependent on the preview history.
    if (bounds := measure_frame(text)) is not None:
        text.bounding_box = bounds
    if atom.label_offset is not None:
        ctx.relations.mark(text, Role.MANUAL_LABEL)


def _uses_box(item: Caption) -> bool:
    return lettering.alignment_input(item.lettering, item.box_placement)[0] is None


def _frame(item: Caption, ctx: Projection, delta: Delta) -> FollowerTarget | None:
    return bounds.anchored(ctx.native(item, Text), item.lettering.paragraph.margins)


def _baseline(item: Caption, ctx: Projection, delta: Delta) -> TextValues:
    position = ctx.point(item, item.world.origin)
    if not delta.placement and delta.carried:
        if _uses_box(item):
            text = ctx.native(item, Text)
            box = lettering.frame(text, item.lettering.paragraph, baseline=position)
            return TextValues(bounding_box=box)
        return TextValues()
    target = TextValues(position=position)
    if (
        not delta.initial
        and not delta.positioned
        and Control.SIZE not in delta.change
        and Control.CONTENT not in delta.change
        and (not delta.carried or not delta.angle and delta.scale == 1)
    ):
        text = ctx.native(item, Text)
        if box := lettering.frame(text, item.lettering.paragraph, at=position):
            target["bounding_box"] = box
    return target


def text_item(item: Caption, ctx: Projection, parent: MemberContainer) -> None:
    text = caption(
        ctx,
        parent,
        item.lettering,
        ctx.point(item, item.world.origin),
        z=ctx.z(item.layer),
        zoom=ctx.zoom(item),
        angle=ctx.angle(item),
        box_placement=_uses_box(item),
    )
    ctx.bind(item, text)
    if isinstance(item.parent, Level):
        node = ctx.read_rail(item.parent).middle
        ctx.relations.attach_level(text, node)


def alignment(text: Text) -> Align:
    owner = text.parent
    effective = alignment_of(text, owner if isinstance(owner, Node) else None)
    return next((k for k, v in _ALIGN.items() if v == effective), Align.LEFT)


def read_spans(text: Text, ctx: Projection) -> tuple[Span, ...]:
    """A molecular caption has no independent whole-label italic control."""
    spans, _, _ = lettering.restore(text, runs.read(text, ctx), rgb(ctx.ink(text)), caption=False)
    return spans


def read_caption(
    text: Text, ctx: Projection, parent: Space, *, bind: bool = True
) -> Caption | None:
    """Keep original runs in the OM. Logical runs describe the editable typography."""
    if point := text.position:
        origin, align = (point.x, point.y), alignment(text)
    elif box := text.bounding_box:
        # The first drawn line may follow blank lines. Recover the paragraph
        # baseline before applying the line offsets, including on subsequent edits.
        delta = box_baseline_offset(styles(text, None))
        origin, align = (box.left + delta.x, box.top + delta.y), Align.LEFT
    else:
        return None
    index = first_value(text.color, text.caption_color, ctx.doc.root.caption_color)
    ink = ctx.palette(index) if index is not None else rgb(ctx.ink(text))
    parts = runs.read(text, ctx)
    if not parts:
        return None
    rows = lettering.visible(text)
    inherited = text.caption_size or ctx.doc.root.caption_size or 10
    size = rows[0].size or inherited
    if any((row.size or inherited) <= 0 for row in rows):
        return None
    parts = tuple(
        replace(span, size_ratio=(row.size or inherited) / size)
        if (row.size or inherited) != size
        else span
        for span, row in zip(parts, rows, strict=True)
    )
    parts, bold, italic = lettering.restore(text, parts, ink, caption=True)
    zoom = magnification(text)
    style = Lettering(
        parts,
        ink,
        align,
        Unit.PT.convert(size, Unit.CM) / (ctx.zoom(parent) * zoom),
        bold,
        italic,
        lettering.paragraph(text),
    )
    item = Caption(
        parent,
        ctx.local(parent, origin),
        style,
        layer=ctx.caption_order.get(text),
        box_placement=point is None,
    )
    item.rotate(STORED.rotation(text) - ctx.angle(parent))
    item.scale(zoom)
    if bind:
        ctx.bind(item, text)
    return item


def attach(ctx: Projection, target: Surface, text: Text) -> bool:
    """An annotation must refer to the actual center on this drawing surface."""
    owner = linked(text, Hint.LEVEL)
    level = ctx.logical.get(owner) if owner is not None else None
    if isinstance(level, Level) and ctx.objects[level] is owner and level.profile.parent is target:
        if caption := optional(lambda: read_caption(text, ctx, level)):
            level.add(caption)
            return True
    return False


def update_attachment(item: Caption, ctx: Projection, delta: Delta) -> None:
    text = ctx.native(item, Text)
    if Control.ATTACH in delta.change:
        assert isinstance(item.parent, Level)
        center = ctx.read_rail(item.parent).middle
        ctx.relations.attach_level(text, center)


def update_baseline(item: Caption, ctx: Projection, delta: Delta) -> None:
    """Keep the recovered baseline fixed when typography changes a box-only caption."""
    previous = delta.change.before.get(Control.CONTENT)
    if isinstance(previous, TextStyle) and lettering.alignment_input(previous, True)[0] is None:
        text = ctx.native(item, Text)
        text.position = ctx.point(item, item.world.origin)


def scaled_runs(text: Text, style: Lettering, zoom: float) -> Iterator[tuple[TextRun, float]]:
    """Use the same physical run sizes for a caption or an attached label."""
    groups = lettering.partition(lettering.visible(text), style.spans)
    base = _font_size(style.size_cm, zoom)
    for span, group in zip(style.spans, groups, strict=True):
        size = runs.run_size(base, span.size_ratio)
        for run in group:
            yield run, size


def sizes(item: Caption, ctx: Projection, delta: Delta) -> tuple[tuple[TextRun, float], ...]:
    style = item.lettering
    if Control.SIZE not in delta.change:
        previous = delta.change.before[Control.CONTENT]
        assert isinstance(previous, TextStyle)
        # Reconsider inherited runs even when they all have the base size.
        if previous.paragraph.caption_size_cm == style.paragraph.caption_size_cm and not any(
            s.size_ratio != 1 for s in (*previous.spans, *style.spans)
        ):
            return ()
    ctx.require_inputs(RUN_SIZES)
    text = ctx.native(item, Text)
    default = text.caption_size or ctx.doc.root.caption_size or 10
    result: list[tuple[TextRun, float]] = []
    targets: Iterator[tuple[TextRun, float]]
    if delta.followed:
        # The old characters are still visible while the private replacement
        # is compiled. A retained run maps one-to-one to its new span.
        base = _font_size(style.size_cm, ctx.zoom(item))
        targets = (
            (run, runs.run_size(base, span.size_ratio))
            for run, span in zip(lettering.visible(text), style.spans, strict=True)
        )
    else:
        targets = scaled_runs(text, style, ctx.zoom(item))
    for run, size in targets:
        if (
            delta.scale != 1
            or (Control.SIZE in delta.change and run.size is None)
            or not isclose(run.size or default, size, abs_tol=1e-10, rel_tol=1e-13)
        ):
            result.append((run, size))
    return tuple(result)


def follow_lettering(item: Caption, ctx: Projection, delta: Delta) -> FollowerTarget | None:
    """Retained runs can share the baseline's candidate and its enclosing frames."""
    previous = delta.change.before[Control.CONTENT]
    assert isinstance(previous, TextStyle)
    style = item.lettering
    if (
        item.box_placement
        or (item in ctx.relative_only and delta.angle)
        or Control.ATTACH in delta.change
        or style.align != previous.align
        or style.paragraph != previous.paragraph
        or style.color != previous.color
    ):
        return None
    return runs.retained(ctx, ctx.native(item, Text), previous.at(style.size_cm), style)


def update_lettering(item: Caption, ctx: Projection, delta: Delta) -> None:
    text = ctx.native(item, Text)
    previous = delta.change.before[Control.CONTENT]
    assert isinstance(previous, TextStyle)
    style = item.lettering
    size = _font_size(style.size_cm, ctx.zoom(item))
    if style.align != previous.align or style.paragraph != previous.paragraph:
        lettering.update_caption(ctx, text, previous, style, box=item.box_placement)
    if style.color != previous.color:
        text.color = ctx.color(style.color)
    runs.update(ctx, text, previous.at(style.size_cm), style, size)


def update_frame(item: Caption, ctx: Projection, delta: Delta) -> None:
    if delta.followed:
        return
    paragraph = item.lettering.paragraph
    placement = _uses_box(item)
    if not placement:
        previous = delta.change.before.get(Control.CONTENT)
        if previous is None:
            return
        assert isinstance(previous, TextStyle)
        if paragraph.margins == previous.paragraph.margins == AUTO_MARGINS:
            return
    ctx.require_inputs(CAPTION_METRICS)
    text = ctx.native(item, Text)
    baseline = ctx.point(item, item.world.origin) if placement else None
    target = lettering.frame(text, paragraph, baseline=baseline)
    if text.bounding_box != target:
        text.bounding_box = target
    # Do not remove the only placement input until its replacement exists.
    if placement and target is not None and text.position is not None:
        text.position = None


_RUNS = ports(
    Relation.LABELS,
    TextRun.content,
    TextRun.face,
    TextRun.color,
    TextRun.alpha,
    TextRun.font_id,
)
_PARAGRAPH = ports(
    Text.label_size,
    Text.caption_size,
    Text.justification,
    Text.alpha,
    Text.line_starts,
    Text.line_height,
    Text.caption_line_height,
    Text.caption_justification,
    Text.interpret_chemically,
    Text.word_wrap_width,
)
_ATTACHMENT = Dependencies(
    MARKERS | ports(Relation.RAILS, Relation.PARENT, Node.id),
    MARKERS | ports(Relation.ATTACHMENT),
    Effect.FRAME | Effect.ATTACHMENT,
    prior=MARKERS,
)
_BASELINE = Dependencies(
    ports(),
    ports(POSITION),
    Effect.FRAME | Effect.METRICS,
)
_LETTERING = Dependencies(
    _RUNS
    | _PARAGRAPH
    | MARKERS
    | FONT_LOOKUP
    | RUN_FACE
    | ports(Relation.STRUCTURE, RUN_SIZE, Text.caption_font, Font.name, members=(TextRun,)),
    _RUNS | _PARAGRAPH | MARKERS | ports(Relation.RESOURCES, members=(TextRun,)),
    Effect.FRAME | Effect.CAPTIONS | Effect.METRICS,
    prior=MARKERS | ports(RUN_SIZE),
)
_FIT = Dependencies(
    CAPTION_METRICS | _PARAGRAPH | ports(BOX),
    ports(BOX, POSITION),
    Effect.FRAME | Effect.METRICS,
)

define(
    Caption,
    derive(
        _baseline,
        writes=(POSITION, BOX),
        reads=_FIT.reads,
        refit=(Control.SIZE, Control.CONTENT),
        turn_frame=frames.TurnFrame((POSITION,), ports(POSITION), _frame),
        placement=lambda item: isinstance(item.parent, Surface) and not _uses_box(item),
    ),
    on(update_attachment, Control.ATTACH, depends=_ATTACHMENT),
    on(
        update_baseline,
        Control.CONTENT,
        depends=_BASELINE,
        when=lambda item, delta: item.box_placement and not delta.placement and not _uses_box(item),
    ),
    on(update_lettering, Control.CONTENT, depends=_LETTERING, follow=follow_lettering),
    distribute(
        sizes,
        Control.SIZE,
        Control.CONTENT,
        writes=RUN_SIZE,
        reads=RUN_SIZES,
        effects=Effect.FRAME | Effect.RUN_SIZE,
        # Replacing the text can change the partition of the native runs.
        in_motion=lambda item, delta: delta.followed or Control.CONTENT not in delta.change,
        when=lambda item, delta: not delta.followed,
    ),
    # A box-only caption keeps fixed physical margins around its glyphs.
    # Refit that frame after inherited turns and scales as well as run edits.
    on(
        update_frame,
        Control.CONTENT,
        Control.SIZE,
        depends=_FIT,
        motion=Motion.BOTH,
        when=lambda item, delta: (
            not delta.followed and (_uses_box(item) or Control.CONTENT in delta.change)
        ),
    ),
    frame=frames.scale,
    create=text_item,
    create_reads=_FIT.reads | ports(Relation.RAILS, Relation.PARENT, Node.id),
    sources=(reads(Text, read_caption),),
)
