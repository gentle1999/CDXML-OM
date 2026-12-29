"""Resolve explicit and generated labels, line origins, crop and bond contact geometry."""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import sqrt

from cdxml_om._generated.enums import (
    Justification,
    LabelJustification,
    NodeType,
)
from cdxml_om._generated.models import Group, Node, ObjectTag, Page, PlasmidMap, PlasmidMarker, Text
from cdxml_om.core.elements import HYDROGEN_ISOTOPES, SYMBOLS, element_symbol
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.markers import Hint, Role
from cdxml_om.geometry.primitives import Vec, rotated, shifted, union
from cdxml_om.geometry.text.styles import arial_advance

from ..coordinates.bindings import LABEL_SIZE
from ..style import DrawingStyle
from ..visibility import residue_block
from .ink import LabelInk, capital, rotated_ink, saved_ink
from .metrics import TextLayout, TextLine, anchor_fraction, layout_lines, stack_pitch
from .runs import Span, charge_text, hydrogen_parts, lines, right_aligned_group
from .styles import ElementLabel, first, inherited_face, right_aligned


@dataclass(frozen=True, slots=True)
class Placement:
    rows: tuple[TextLine, ...]
    frame: BoundingBox
    ink: LabelInk
    draft_ink: BoundingBox | None = None
    rotation: tuple[Vec, float] | None = None
    saved_width: float | None = None
    calibrate: bool = False
    anchored_to: Node | None = None
    track_center: Vec | None = None


def _right_aligned_formula(atom: list[Span], suffix: list[Span]) -> list[Span]:
    """Move a raised charge to the outer edge, preserving any H subscript."""
    start = len(suffix)
    while start and suffix[start - 1].shift < 0:
        start -= 1
    return suffix[start:] + suffix[:start] + atom


def _formula_right(node: Node | ElementLabel, default: bool) -> bool:
    """A node can force a direction even when its saved text has an older alignment."""
    if isinstance(node, Node) and node.label_display in (
        LabelJustification.LEFT,
        LabelJustification.RIGHT,
    ):
        return node.label_display == LabelJustification.RIGHT
    return default


def _horizontal_formula(
    center: Vec,
    parts: tuple[list[Span], list[Span]],
    *,
    right: bool,
) -> Placement:
    """Anchor an unboxed formula by the element, regardless of any isotope prefix."""
    atom, hydrogens = parts
    row = _right_aligned_formula(atom, hydrogens) if right else atom + hydrogens
    mass = atom[0] if len(atom) > 1 and atom[0].face & 64 else None
    contact = atom[-1] if right else atom[1] if mass else atom[0]
    letter = contact.text[-1 if right else 0]
    size = contact.em
    half = arial_advance(letter, contact.em) / 2
    offset = arial_advance(mass.text, mass.em, bold=bool(mass.face & 1)) if mass else 0.0
    origin = center + Vec(half if right else -half - offset, size * 0.39)
    line = TextLine(origin, Justification.RIGHT if right else Justification.LEFT, row)
    width = sum(arial_advance(s.text, s.em, bold=bool(s.face & 1)) for s in row)
    left = origin.x - width if right else origin.x
    # The native crop includes the full advances and the lowered count.
    top = center.y - size * (0.46 if contact.text == "O" else 0.444)
    if mass or any(span.shift < 0 for span in hydrogens):
        top = min(top, line.ink.top - 0.16 * size)
    # Round glyphs such as O or a subscript 3 overshoot the baseline.
    bottom = origin.y + max(
        s.shift + (s.em * 0.01 if any(c in "COGS035689" for c in s.text) else 0) for s in row
    )
    frame = BoundingBox(left, top, left + width, bottom)
    # Only the adjacent glyph trims the bond, even on a vertical stroke.
    start, end = (0.05, 0.045) if letter == "O" else (0.08, 0.085)
    ink = BoundingBox(
        center.x - half + size * start,
        center.y - size * 0.327,
        center.x + half - size * end,
        center.y + size * 0.398,
    )
    return Placement((line,), frame, LabelInk(ink))


def _matches(box: BoundingBox, origin: Vec, anchor: Justification, ink: BoundingBox) -> bool:
    """A saved text box may predate changes to the baseline, size or string."""
    width = box.right - box.left
    estimated = ink.right - ink.left
    x = box.left + anchor_fraction(anchor) * width
    return (
        abs(origin.x - x) <= 0.05
        # A baseline on the edge can differ by arithmetic noise after a turn.
        and box.top - 1e-8 <= origin.y <= box.bottom + 1e-8
        and 0.5 * estimated <= width <= 2 * estimated
    )


def _frame(ink: BoundingBox, size: float) -> BoundingBox:
    # Ink used to trim bonds covers capital letters. Allow for accents and
    # descenders in the viewport, including when the label has no saved box.
    return BoundingBox(ink.left, ink.top - size * 0.16, ink.right, ink.bottom + size * 0.25)


def _single_element(node: Node | ElementLabel, row: list[Span]) -> bool:
    """A single capital element symbol can be placed from the atom alone."""
    return (
        node.node_type == NodeType.ELEMENT
        and 0 < node.element < len(SYMBOLS)
        and len(row) == 1
        and len(row[0].text) == 1
        and row[0].text == element_symbol(node.element, node.isotope)
        and not row[0].shift
    )


def _element_label(position: Vec, span: Span) -> Placement:
    """Use the atom center for an unboxed symbol, even if the draft has a text origin."""
    size = span.em
    origin = position + Vec(0, size * 0.39)
    line = TextLine(origin, Justification.CENTER, [span])
    ink = line.ink
    if span.font == "Arial" and not span.face:
        metrics = capital(span.text, position, size)
        if metrics is not None:
            return Placement((line,), *metrics)
    return Placement((line,), _frame(ink, size), LabelInk.estimate(ink, upright_b=span.text == "B"))


def _ion_parts(node: Node | ElementLabel, row: list[Span]) -> tuple[Span, list[Span]] | None:
    """Match the atom's actual charge, keeping styled digits and sign together."""
    if (
        node.node_type != NodeType.ELEMENT
        or not 0 < node.element < len(SYMBOLS)
        or not node.charge
        or not row
    ):
        return None
    name = element_symbol(node.element, node.isotope)
    if len(row) == 1 and row[0].text.startswith(name):
        symbol = replace(row[0], text=name)
        charge = [replace(row[0], text=row[0].text[len(name) :])]
    else:
        symbol, *charge = row
    suffix = "".join(s.text for s in charge).replace("−", "-")
    if (
        symbol.text != name
        or symbol.shift
        or suffix != charge_text(node.charge)
        or any(span.shift > 0 for span in charge)
    ):
        return None
    return symbol, charge


def _ion_label(
    node: Node | ElementLabel,
    center: Vec,
    neighbor: Vec,
    row: list[Span],
    *,
    generated: bool = False,
) -> Placement | None:
    """Keep the charge outside the bond and center the adjacent glyph on the atom."""
    parts = _ion_parts(node, row)
    if parts is None:
        return None
    symbol, charge = parts
    if generated and charge[-1].text == "−":
        charge[-1] = replace(charge[-1], text="-")
    elif (
        not generated
        and isinstance(node, Node)
        and len(node.texts[0].runs) == 1
        and node.texts[0].runs[0].face is None
    ):
        # A saved run without a face is literal, even under a chemical LabelFace.
        charge = [replace(span, face=symbol.face) for span in charge]
    right = right_aligned(neighbor.x - center.x)
    size = symbol.em
    half = arial_advance(symbol.text[-1 if right else 0], size) / 2
    spans = [*charge, symbol] if right else [symbol, *charge]
    x = center.x + (half if right else -half)
    y = center.y + size * 0.39
    line = TextLine(Vec(x, y), Justification.RIGHT if right else Justification.LEFT, spans)
    if abs(node.charge) > 1:
        # The digit raises the top of the label above a single sign. Include
        # its full ascent when measuring both the frame and side bearings.
        return Placement((line,), _frame(line.ink, size), LabelInk.estimate(line.ink))
    advance = sum(arial_advance(s.text, s.em) for s in spans)
    left = x - advance if right else x
    sign = charge[-1]
    top = center.y - (0.555 if sign.shift and sign.text == "+" else 0.462) * size
    frame = BoundingBox(left, top, left + advance, center.y + 0.4 * size)
    # The charge affects the crop, but a vertical bond meets the neighboring
    # letter. Its cap height and side bearings determine the contact point.
    ink = BoundingBox(
        left + size * 0.055,
        center.y - size * 0.327,
        frame.right - size * 0.046,
        center.y + size * 0.395,
    )
    return Placement((line,), frame, LabelInk(ink), calibrate=bool(sign.shift))


def _saved_isotope(
    center: Vec,
    parts: tuple[list[Span], list[Span]],
    alignment: LabelJustification | None,
    line: TextLine,
    box: BoundingBox,
) -> Placement | None:
    """Recognize a native isotope label still attached to its atom.

    ChemDraw saves even a stacked H as one string and reports the baseline
    of the first row. A manual displacement invalidates the automatic anchor.
    """
    atom, suffix = parts
    if len(atom) < 2 or not atom[0].face & 64:
        return None
    if alignment not in (
        LabelJustification.LEFT,
        LabelJustification.RIGHT,
        LabelJustification.ABOVE,
        LabelJustification.BELOW,
    ):
        return None
    plan = _horizontal_formula(center, parts, right=alignment is LabelJustification.RIGHT)
    template = plan.rows[0]
    if line.anchor != template.anchor or not _matches(box, line.origin, line.anchor, line.ink):
        return None
    above = alignment is LabelJustification.ABOVE
    if suffix and above:
        # The upper H has a lowered count in CH₂ and a higher baseline.
        delta = line.origin - center
        size = atom[-1].em
        if not (-0.75 * size < delta.y < -0.4 * size and abs(delta.x) < 0.3 * size):
            return None
    elif (line.origin - template.origin).length > 0.05:
        return None
    if suffix and alignment in (LabelJustification.ABOVE, LabelJustification.BELOW):
        vertical = _vertical_formula(center, atom, suffix, above=above)
        return replace(vertical, frame=union((box, vertical.frame)))
    return plan


def _junction_ion(node: Node | ElementLabel, center: Vec, row: list[Span]) -> Placement | None:
    """A coordinated ion anchors its first letter, with space below the charge."""
    parts = _ion_parts(node, row)
    if not parts:
        return None
    symbol, suffix = parts
    if len(symbol.text) != 2 or any(s.shift >= 0 for s in suffix):
        return None
    size = symbol.em
    origin = center + Vec(-arial_advance(symbol.text[0], size) / 2, size * 0.39)
    line = TextLine(origin, Justification.LEFT, row)
    split = origin + Vec(arial_advance(symbol.text, size), 0)
    boxes = [
        LabelInk.estimate(TextLine(origin, Justification.LEFT, [symbol]).ink).box,
        LabelInk.estimate(TextLine(split, Justification.LEFT, suffix).ink).box,
    ]
    return Placement((line,), _frame(line.ink, size), _regions(boxes))


def _stereo_shift(
    style: DrawingStyle, tag: ObjectTag, line: TextLine, box: BoundingBox
) -> Vec | None:
    """Translate an old automatic R/S anchor from the advance box to the ink box."""
    if (
        not isinstance(tag.parent, Node)
        or not tag.is_explicit(ObjectTag.name)
        or tag.name != "stereo"
        or len(line.spans) != 1
        or line.anchor != Justification.LEFT
        or style.coords.offset(tag)
    ):
        return None
    span = line.spans[0]
    if span.text not in ("(R)", "(S)") or (span.font, span.face) != ("Arial", 2):
        return None
    point = style.coords.anchor(tag.parent)
    em = span.em
    width = box.right - box.left
    # Older files store the full Arial advance and ascent. Modern files
    # already give the tighter ink extent, starting inside the left bearing.
    if (
        not point
        or em <= 0
        or max(
            abs(box.left - line.origin.x),
            abs(width - arial_advance(span.text, em)),
            abs(line.origin.y - box.top - 0.848 * em),
            abs(box.bottom - line.origin.y - 0.207 * em),
        )
        > 0.025
    ):
        return None
    # The original center lies on an ellipse about the atom. Recover its
    # direction only for points on that ellipse, preserving manual moves.
    dx = ((box.left + box.right) / 2 - point.x + em / 300) / ((width + em) / 2)
    dy = (line.origin.y - point.y - 0.355 * em) / (0.993 * em)
    if abs(Vec(dx, dy).length - 1) > 0.01:
        return None
    # Relative change of bearing, baseline and clearance measured along
    # the two axes for the native italic tag.
    return Vec(0.18 * dx - 1 / 75, 0.168 * dy - 0.125) * em


def _attached_shift(
    style: DrawingStyle,
    text: Text,
    block: TextLayout,
    box: BoundingBox | None,
    track_center: Vec | None,
) -> Vec | None:
    """Recover automatic anchors without disturbing a manually positioned caption."""
    if block.angle or len(block.rows) != 1:
        return None
    if any(a.keyword == Hint.ROLE and a.content == Role.MANUAL_LABEL for a in text.annotations):
        return None
    line = block.rows[0]
    owner = text.parent
    if isinstance(owner, Node) and track_center is not None:
        # The stored baseline may predate the second rail. Only move a
        # single capital whose frame and baseline still match the atom.
        point = style.coords.anchor(owner)
        if (
            point is not None
            and box is not None
            and _single_element(owner, line.spans)
            and abs((box.left + box.right) / 2 - point.x) < 0.03
            and abs(line.origin.y - point.y - block.size * 0.39) < 0.03
            and _matches(box, line.origin, line.anchor, line.ink)
        ):
            return track_center - Vec.of(point)
    elif isinstance(owner, ObjectTag) and (host := residue_block(text)):
        # The legacy upward offset is three quarters of the 1.25 em gap
        # used on export. Keep a different offset or a moved label as is.
        gap = block.size * 1.25
        offset = style.coords.offset(owner)
        center = style.coords.anchor(host)
        if (
            offset
            and center
            and not offset.x
            and abs(offset.y + gap * 0.75) < 0.01
            and (line.origin - Vec.of(center) - Vec.of(offset)).length < 0.02
        ):
            return Vec(0, -gap - offset.y)
    elif isinstance(owner, ObjectTag) and box is not None:
        return _stereo_shift(style, owner, line, box)
    return None


def place_text(
    style: DrawingStyle,
    text: Text,
    node: Node | None = None,
    *,
    neighbor: Vec | None = None,
    flanks: tuple[Vec, ...] = (),
    track_center: Vec | None = None,
) -> Placement | None:
    content = lines(style, text, node)
    if not any(content):
        return None
    parts = None
    if node is not None:
        if len(content) == 1:
            parts = hydrogen_parts(node, content[0])
        elif (
            len(content) == 2
            and node.isotope
            and text.label_alignment in (LabelJustification.ABOVE, LabelJustification.BELOW)
        ):
            # Native LineStarts on a stacked label can split the prefix
            # from the element. Match the formula before placing either row.
            parts = hydrogen_parts(node, content[0] + content[1])
    box = style.coords.box(text)
    point = style.coords.anchor(node) if node else None
    if (
        node is not None
        and point is not None
        and box is None
        and not style.coords.rotation(text)
        and len(node.texts) == len(content) == 1
    ):
        center = Vec.of(point)
        if _single_element(node, content[0]):
            return replace(
                _element_label(track_center or center, content[0][0]),
                anchored_to=node,
                track_center=track_center,
            )
        if parts is not None:
            if neighbor is not None:
                plan = _horizontal_formula(
                    center, parts, right=_formula_right(node, right_aligned(neighbor.x - center.x))
                )
                return replace(plan, anchored_to=node)
            if (
                flanks
                and style.coords.anchor(text) is None
                and not text.is_explicit(Text.label_alignment)
            ):
                return replace(_junction_label(center, parts, flanks), anchored_to=node)
        if neighbor is not None:
            ion = _ion_label(node, center, neighbor, content[0])
            if ion is not None:
                return replace(ion, anchored_to=node)
    # Only horizontal LabelAlignment marks a saved formula as attachment-first.
    # Older labels with just LabelDisplay store their display order verbatim.
    if (
        node is not None
        and len(content) == 1
        and text.label_alignment in (LabelJustification.LEFT, LabelJustification.RIGHT)
        and _formula_right(node, text.label_alignment == LabelJustification.RIGHT)
    ):
        if parts is not None:
            content[0] = _right_aligned_formula(*parts)
        elif node.node_type in (NodeType.FRAGMENT, NodeType.FORMULA):
            content[0] = right_aligned_group(content[0])
        elif ion_parts := _ion_parts(node, content[0]):
            symbol, charge = ion_parts
            content[0] = [*charge, symbol]
    block = layout_lines(style, text, node, content, saved_pitch=True)
    if block is None:
        style.issue(text, "text has no position or bounds")
        return None
    origin, anchor, rows = block.origin, block.anchor, block.rows
    size, angle = block.size, block.angle
    shift = _attached_shift(style, text, block, box, track_center)
    if shift is not None:
        origin += shift
        rows = (replace(rows[0], origin=origin),)
        if box is not None:
            box = shifted(box, shift)
    else:
        track_center = None
    if (
        node is not None
        and node.charge
        and point is not None
        and neighbor is None
        and not angle
        and anchor is Justification.LEFT
        and len(content) == len(node.texts) == 1
        and (ion := _junction_ion(node, Vec.of(point), content[0]))
        and (ion.rows[0].origin - origin).length < 0.02
    ):
        # Use the contact regions only while the saved label is still attached.
        return Placement(rows, box or ion.frame, ion.ink)
    attachment = None
    if (
        node is not None
        and parts is not None
        and node.isotope
        and node.needs_clean
        and point is not None
        and box is not None
        and block.explicit
        and not angle
        and len(node.texts) == 1
    ):
        saved = _saved_isotope(Vec.of(point), parts, text.label_alignment, rows[0], box)
        if saved is not None:
            if len(saved.rows) == 2:
                return saved
            attachment = saved.ink.box
    ink = union(row.ink for row in rows)
    width: float | None = None
    calibrate = False
    frame = _frame(ink, size)
    if angle:
        ink = rotated(ink, origin, angle)
        frame = rotated(frame, origin, angle)
    elif box is not None and _matches(box, origin, anchor, ink):
        frame = union((frame, box))
        ink = BoundingBox(box.left, ink.top, box.right, ink.bottom)
        if node is None:
            width = box.right - box.left
        if (
            not style.draft
            and block.explicit
            and isinstance(text.parent, (Page, Group, Node, PlasmidMap, PlasmidMarker))
        ):
            calibrate = True
        if node and len(rows) == 2 and all(row.stacked for row in rows):
            # Stacking the H changes the height, not the side bearings.
            # Keep both contact rectangles as for a newly laid out formula.
            return Placement(
                rows,
                frame,
                _regions([LabelInk.estimate(line.ink).box for line in rows]),
                calibrate=calibrate,
                anchored_to=node if not block.explicit else None,
            )
        if node and len(content) == len(rows) == 1:
            contact = saved_ink(
                ink, rows[0], Vec.of(point) if point else None, elemental=parts is not None
            )
            if contact is not None:
                return Placement(
                    rows,
                    frame,
                    replace(contact, attachment=attachment) if attachment else contact,
                    calibrate=calibrate,
                    anchored_to=node if not block.explicit else None,
                    track_center=track_center,
                )
    draft = None
    if (
        style.draft
        and node is None
        and box is None
        and not angle
        and len(content) == len(content[0]) == 1
    ):
        span = content[0][0]
        if span.font == "Arial" and span.face == 1:
            # Unboxed bold captions reserve the font ascent above the baseline.
            advance = (
                arial_advance(span.text, size, bold=True) if span.text.isascii() else span.width
            )
            left = origin.x - anchor_fraction(anchor) * advance
            draft = BoundingBox(left, origin.y - size * 0.8496, left + advance, frame.bottom)
            frame = union((frame, draft))
    upright_b = node is not None and not angle and len(node.texts) == 1 and text.plain_text == "B"
    return Placement(
        rows,
        frame,
        rotated_ink(rows[0], origin, angle, ink)
        if node and angle and len(rows) == 1
        else LabelInk.estimate(ink, upright_b=upright_b),
        draft,
        (origin, angle) if angle else None,
        width,
        calibrate,
        node if not block.explicit else None,
        track_center,
    )


def implicit_name(
    node: Node, degree: int, charge: int, doublet: bool, *, style: DrawingStyle | None = None
) -> str:
    """The symbol that will occupy a vertex, also needed before placing double bonds."""
    if node.generic_nickname:
        return node.generic_nickname
    if node.element_list:
        query = node.element_list
        names = (SYMBOLS[i] if i < len(SYMBOLS) else "?" for i in query.elements)
        return ("NOT " if query.negated else "") + "[" + ",".join(names) + "]"
    if node.node_type in (
        NodeType.EXTERNAL_CONNECTION_POINT,
        NodeType.MULTI_ATTACHMENT,
        NodeType.VARIABLE_ATTACHMENT,
    ):
        return ""
    if node.element == 6 and not (node.isotope or charge or doublet):
        root = style.root if style else node.document.root
        if degree == 1:
            source = node if node.is_explicit(Node.show_terminal_carbon_labels) else root
            show = source.show_terminal_carbon_labels
        else:
            source = node if node.is_explicit(Node.show_non_terminal_carbon_labels) else root
            show = source.show_non_terminal_carbon_labels
        # A saved no-label setting also hides an unqualified, isolated
        # carbon. Keep a draft C or an explicit NumHydrogens="0" visible.
        # Its fragment bounds are derived from this label, never an input.
        if not show and (
            degree
            or (
                node.num_hydrogens is None
                and source.is_explicit(Node.show_non_terminal_carbon_labels)
            )
        ):
            return ""
    if 0 <= node.element < len(SYMBOLS):
        return element_symbol(node.element, node.isotope)
    if style:
        style.issue(node, "unknown atomic number")
    return "?"


def _bisector(flanks: tuple[Vec, ...]) -> Vec:
    direction = flanks[0] + flanks[1]
    if direction.length > 1e-7:
        return direction
    # A nearly straight pair has two equivalent normal directions. Choose
    # the upper free side independently of edge order and coordinate noise.
    edge = max(flanks, key=lambda v: v.x)
    return Vec(-edge.y if abs(edge.x) > 1e-7 else -1.0, edge.x)


def _stack_hydrogens(flanks: tuple[Vec, ...]) -> bool:
    """Use the 45° sector about the vertical bisector, independent of bond length."""
    if len(flanks) != 2:
        return False
    direction = _bisector(flanks)
    threshold = (sqrt(2) - 1) * abs(direction.y)  # tan(22.5°)
    if abs(abs(direction.x) - threshold) < 1e-10:
        return direction.x > 0
    return abs(direction.x) < threshold


def _junction_label(
    center: Vec, parts: tuple[list[Span], list[Span]], flanks: tuple[Vec, ...]
) -> Placement:
    """Place H opposite the incident bond directions."""
    if not parts[1]:
        # Keep the mass above and to the left of the element. Centering both
        # together moves the symbol away from the vertex at a carbonyl carbon.
        return _horizontal_formula(center, parts, right=False)
    if len(flanks) >= 3:
        # A branched center can have a zero bisector. Use the largest clear
        # direction between adjacent bonds, preferring horizontal text on ties.
        def crowding(axis: Vec) -> float:
            return round(max(v.dot(axis) for v in flanks), 10)

        axis = min((Vec(1, 0), Vec(-1, 0), Vec(0, -1), Vec(0, 1)), key=crowding)
        if axis.y:
            return _vertical_formula(center, *parts, above=axis.y < 0)
        return _horizontal_formula(center, parts, right=axis.x < 0)
    direction = _bisector(flanks)
    if _stack_hydrogens(flanks):
        return _vertical_formula(center, *parts, above=direction.y > 1e-10)
    return _horizontal_formula(center, parts, right=direction.x > 1e-10)


def _vertical_formula(
    position: Vec, atom: list[Span], suffix: list[Span], *, above: bool
) -> Placement:
    """Keep the attachment glyph between the bonds and place H on the free side."""
    size = atom[-1].em
    origin = position + Vec(0, size * 0.39)
    mass = atom[0] if len(atom) > 1 and atom[0].face & 64 else None
    # The isotope is a raised prefix, not the point at which the bonds meet.
    if mass:
        base = origin - Vec(mass.width / 2, 0)
        shift = Vec(0, size * (-1 if above else 1))
        anchor = Justification.CENTER
    else:
        # The element and H share a left edge even when a lowered count
        # makes the second row wider. Keep the element over the vertex.
        below = stack_pitch(atom, suffix)
        # The charge of an upper row also shifts the element up by its
        # extra ascent. Measure this before positioning either baseline.
        lift = max(0.0, below - stack_pitch(atom, atom)) if above else 0.0
        base = origin = position + Vec(
            -arial_advance(atom[0].text[0], size) / 2, size * 0.392 - lift
        )
        shift = Vec(0, -stack_pitch(suffix, atom) if above else below)
        anchor = Justification.LEFT
    rows = (
        TextLine(base, anchor, atom, stacked=True),
        TextLine(origin + shift, anchor, suffix, stacked=True),
    )
    boxes = [LabelInk.estimate(line.ink).box for line in rows]
    if mass:
        boxes[0] = LabelInk.estimate(TextLine(origin, Justification.CENTER, atom[1:]).ink).box
    # Reserve each row individually. The empty corner beside the symbol
    # belongs to an oblique bond, even when the suffix has a superscript.
    return Placement(rows, _frame(union(row.ink for row in rows), size), _regions(boxes))


def _regions(boxes: list[BoundingBox]) -> LabelInk:
    contours = tuple(
        (
            Vec(box.left, box.top),
            Vec(box.right, box.top),
            Vec(box.right, box.bottom),
            Vec(box.left, box.bottom),
        )
        for box in boxes
    )
    return LabelInk(union(boxes), contours=contours)


def atom_label(
    style: DrawingStyle,
    node: Node,
    position: Vec,
    degree: int,
    *,
    charge: int,
    doublet: bool,
    neighbor: Vec | None,
    flanks: tuple[Vec, ...] = (),
    acceptor: bool = False,
) -> Placement | None:
    """Use explicit atomic data when no pre-positioned label was saved."""
    symbol = implicit_name(node, degree, charge, doublet, style=style)
    if not symbol:
        return None
    root = style.root
    size = style.coords.get(node, LABEL_SIZE) or style.coords.get(root, LABEL_SIZE) or 10.0
    face = (inherited_face(node.label_face, root.label_face) or 0) & ~96
    color = style.color(node, first(node.color, root.label_color))
    font = style.font(node, first(node.label_font, root.label_font))
    hydrogen_style = node if node.is_explicit(Node.hide_implicit_hydrogens) else root
    return formula_label(
        node,
        Span(symbol, font, size, face, color),
        position,
        degree,
        charge=charge,
        doublet=doublet,
        hide_hydrogens=bool(hydrogen_style.hide_implicit_hydrogens),
        acceptor=acceptor,
        neighbor=neighbor,
        flanks=flanks,
    )


def formula_label(
    node: Node | ElementLabel,
    glyph: Span,
    position: Vec,
    degree: int,
    *,
    charge: int,
    doublet: bool,
    hide_hydrogens: bool,
    acceptor: bool,
    neighbor: Vec | None,
    flanks: tuple[Vec, ...],
) -> Placement:
    """Measure an automatic formula and its bond contacts in page points."""
    symbol, font, size, face, color = glyph.text, glyph.font, glyph.size, glyph.face, glyph.color
    spans = [glyph]
    if node.isotope and symbol not in HYDROGEN_ISOTOPES:
        spans.insert(0, Span(str(node.isotope), font, size, face | 64, color))
    if node.num_hydrogens and not hide_hydrogens:
        hydrogens = [Span("H", font, size, face, color)]
        if node.num_hydrogens > 1:
            hydrogens.append(Span(str(node.num_hydrogens), font, size, face | 32, color))
        # Standalone water, hydrogen chalcogenides and hydrogen halides use
        # H-first formulas. Bonded labels still follow their attachment rules.
        if (
            degree == 0
            and not charge
            and not doublet
            and (
                (node.element in (8, 16, 34, 52) and node.num_hydrogens == 2)
                or (node.element in (9, 17, 35, 53) and node.num_hydrogens == 1)
            )
        ):
            spans = hydrogens + spans
        else:
            spans.extend(hydrogens)
    if doublet:
        spans.append(Span("•", font, size, face | 65, color))
    if charge:
        count = str(abs(charge)) if abs(charge) > 1 else ""
        spans.append(Span(count + ("+" if charge > 0 else "−"), font, size, face | 64, color))
    if _single_element(node, spans):
        return _element_label(position, spans[0])
    if neighbor is not None and charge:
        ion = _ion_label(node, position, neighbor, spans, generated=True)
        if ion is not None:
            return ion
    elif acceptor and degree >= 2 and charge:
        if ion := _junction_ion(node, position, spans):
            return ion
    if parts := hydrogen_parts(node, spans):
        if neighbor is not None:
            return _horizontal_formula(
                position, parts, right=_formula_right(node, right_aligned(neighbor.x - position.x))
            )
        if flanks:
            return _junction_label(position, parts, flanks)
    elif len(spans) > 1 and spans[1].text == "H" and _stack_hydrogens(flanks):
        return _junction_label(position, (spans[:1], spans[1:]), flanks)
    origin = position + Vec(0, size * 0.39)
    anchor = Justification.CENTER
    if neighbor is not None and (len(spans) > 1 or len(symbol) == 2):
        # A centred isotope or charged hydrogen suffix can consume the entire
        # terminal bond after rotation. Reserve a half glyph near the atom
        # position and put the rest of the formula on the unbonded side.
        right = right_aligned(neighbor.x - position.x)
        contact = spans[-1 if right else 0]
        half = arial_advance(contact.text[-1 if right else 0], contact.em) / 2
        origin += Vec(half if right else -half, 0)
        anchor = Justification.RIGHT if right else Justification.LEFT
    line = TextLine(origin, anchor, spans)
    ink = line.ink
    return Placement((line,), _frame(ink, size), LabelInk.estimate(ink))
