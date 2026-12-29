"""Native inputs shared by the geometry helpers and the actions calling them."""

from cdxml_om._generated.models import Bond, CDXMLRoot, Color, Font, Fragment, Node, Text, TextRun
from cdxml_om.geometry.coordinates.bindings import ANGLE, POSITION, RUN_SIZE

from .dependencies import FONT_LOOKUP, Relation, ports

PEN_DEFAULTS = ports(
    CDXMLRoot.line_width, CDXMLRoot.bold_width, CDXMLRoot.margin_width, CDXMLRoot.hash_spacing
)
VISIBLE_LINKS = ports(Relation.LINKS, Relation.REPLACEMENTS, Bond.visible, Bond.superseded_by)
CARBON_DISPLAY = ports(
    CDXMLRoot.show_terminal_carbon_labels, CDXMLRoot.show_non_terminal_carbon_labels
)
ABBREVIATION = ports(
    POSITION, Node.node_type, Bond.begin, Bond.end, Bond.order, members=(Fragment, Node, Bond)
)
RUN_SIZES = ports(Relation.LABELS, TextRun.content, RUN_SIZE, Text.caption_size, members=(TextRun,))
RUN_FACE = ports(TextRun.face, TextRun.font_id, Text.caption_face)

# Instantiating the native drawing style resolves fonts, colours and stroke
# defaults. The glyph defaults are selected independently for captions and atoms.
_METRICS = (
    FONT_LOOKUP
    | PEN_DEFAULTS
    | ports(
        Relation.LABELS,
        Font.name,
        Color.r,
        Color.g,
        Color.b,
        POSITION,
        ANGLE,
        Text.justification,
        Text.line_starts,
        Text.line_height,
        TextRun.content,
        TextRun.face,
        TextRun.font_id,
        TextRun.color,
        TextRun.alpha,
        RUN_SIZE,
        members=(TextRun,),
    )
)
CAPTION_METRICS = _METRICS | ports(
    Text.word_wrap_width,
    Text.caption_font,
    Text.caption_size,
    Text.caption_color,
    Text.caption_face,
    Text.caption_line_height,
    Text.caption_justification,
)
LABEL_METRICS = _METRICS | ports(
    Node.needs_clean,
    Node.node_type,
    Node.element,
    Node.isotope,
    Node.num_hydrogens,
    Node.charge,
    Text.label_font,
    Text.label_size,
    Text.label_color,
    Text.label_face,
    Text.label_line_height,
    Text.label_alignment,
    Text.label_justification,
)
