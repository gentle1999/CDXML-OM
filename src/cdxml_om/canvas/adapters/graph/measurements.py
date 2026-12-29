"""Measure uncommitted components with the same type metrics and tracks as the drawing."""

from __future__ import annotations

from dataclasses import replace
from math import inf

from cdxml_om._generated.enums import Justification, LabelJustification, NodeType
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.structure.network import double_side, track_gap
from cdxml_om.geometry.style import fixed_bond_spacing
from cdxml_om.geometry.text.metrics import measure_rows, stack_starts
from cdxml_om.geometry.text.metrics import text_advance as text_advance
from cdxml_om.geometry.text.placement import formula_label
from cdxml_om.geometry.text.runs import Span
from cdxml_om.geometry.text.styles import ElementLabel, right_aligned

from ...chemistry import AtomText, LabelSource
from ...coordinates import Transform, Unit
from ...structure import Atom, Bond, Molecule


def _other(atom: Atom, bond: Bond) -> Atom:
    return bond.end if bond.start is atom else bond.start


def _labeled(atom: Atom, degree: int) -> bool:
    spec = atom.spec
    if spec and spec.letters:
        return any(label.visible is not False and label.glyphs for label in spec.letters)
    if atom.symbol != "C" or not degree or (spec and (spec.charge or spec.isotope or spec.radical)):
        return True
    if spec:
        override = spec.show_terminal if degree == 1 else spec.show_non_terminal
        if override is not None:
            return override
    sheet = atom.units.stylesheet
    return bool(
        sheet.show_terminal_carbon_labels if degree == 1 else sheet.show_non_terminal_carbon_labels
    )


def _terminal(atom: Atom, bond: Bond, pose: Transform) -> tuple[Vec, Vec]:
    """Midline and normal half-width of a terminal stroke at the atom."""
    center = Vec(*pose.apply(atom.local.origin))
    neighbor = _other(atom, bond)
    join = Vec(*pose.apply(neighbor.local.origin))
    axis = center - join
    width = (bond.pen.line_cm or atom.units.stroke_cm) * pose.zoom
    if not axis.length:
        return center, Vec(width / 2, width / 2)
    normal = axis.unit().right()
    if bond.order != 2:
        return center, normal * (width / 2)
    spec = bond.spec
    sheet = atom.units.stylesheet
    percent = spec.spacing if spec else None
    fixed = fixed_bond_spacing(spec.spacing_cm, percent) if spec else None
    if fixed is None and percent is None:
        if sheet.bond_spacing_abs:
            fixed = Unit.PT.convert(sheet.bond_spacing_abs, Unit.CM)
        percent = sheet.bond_spacing
    gap = track_gap(axis.length, width, fixed * pose.zoom if fixed else None, percent)
    arms = atom.molecule.incident(neighbor)
    branches: list[Vec] = []
    if len(arms) in (2, 3) and not (_labeled(atom, 1) and _labeled(neighbor, len(arms))):
        for other in arms:
            if other is not bond:
                other_end = _other(neighbor, other)
                branches.append(Vec(*pose.apply(other_end.local.origin)) - join)
    side = double_side(axis, branches, spec.side if spec else None)
    if spec and spec.side is not None and ((bond.start is atom) != spec.reversed):
        side = -side
    # Crossed double bonds exchange the two tracks but retain their midline.
    center += normal * (side * gap / 2)
    return center, normal * ((width + gap) / 2)


def _junction(atom: Atom, edges: tuple[Bond, ...], glyph: Span, *, check: bool) -> AtomText | None:
    """Use the same upright H placement as an implicit drawing of this junction."""
    spec = atom.spec
    if not spec or not spec.hydrogens:
        return None
    caption = spec.letters[0]
    assert caption.offset_cm is not None and caption.frame_cm is not None
    origin = Vec(*atom.world.origin)
    arms = [Vec(*_other(atom, edge).world.origin) - origin for edge in edges]
    if any(not arm.length for arm in arms):
        return None
    label = ElementLabel(spec.element or 6, None, spec.hydrogens, spec.charge or 0)
    plan = formula_label(
        label,
        glyph,
        Vec(0, 0),
        len(arms),
        charge=label.charge,
        doublet=False,
        hide_hydrogens=False,
        acceptor=False,
        neighbor=None,
        flanks=tuple(arm.unit() for arm in arms),
    )
    baseline = min(plan.rows, key=lambda row: row.origin.y)
    right = baseline.anchor is Justification.RIGHT
    side = LabelJustification.RIGHT if right else LabelJustification.LEFT
    align = side
    starts = None
    if len(plan.rows) == 2:
        symbol, suffix = plan.rows
        above = baseline is suffix
        align = LabelJustification.ABOVE if above else LabelJustification.BELOW
        starts = stack_starts(symbol.spans, suffix.spans, above=above)
    box = measure_rows(plan.rows, label=True)
    x, y = baseline.origin.x, baseline.origin.y
    scale = Unit.PT.centimetres
    if check:
        if caption.alignment is not align or caption.line_starts != starts:
            return None
        # Match the native automatic baseline and contacting edge. A manual
        # displacement must survive the next structural edit.
        dx, dy = caption.offset_cm
        edge_x = caption.frame_cm[int(right)][0]
        if max(abs(x * scale - dx), abs(y * scale - dy), abs(edge_x)) > 0.13 * scale:
            return None
        return caption
    if caption.alignment is align:
        return caption
    return replace(
        caption,
        offset_cm=(x * scale, y * scale),
        frame_cm=(
            ((box.left - x) * scale, (box.top - y) * scale),
            ((box.right - x) * scale, (box.bottom - y) * scale),
        ),
        alignment=align,
        line_starts=starts,
        label_justification=side,
        justification=Justification.RIGHT if right else None,
    )


def attached_formula(atom: Atom, /, *, check: bool = True) -> AtomText | None:
    """Recognize a native formula at its contact, then orient it after re-depiction."""
    spec = atom.spec
    if (
        not spec
        or spec.label_source not in (LabelSource.EXPLICIT, LabelSource.POSITIONED)
        or not spec.needs_clean
        or spec.kind not in (None, NodeType.ELEMENT)
        or spec.isotope
        or spec.radical
        or atom.substituted
        or len(spec.letters) != 1
    ):
        return None
    caption = spec.letters[0]
    if (
        caption.manual
        or caption.rotation
        or caption.wrap_cm
        or caption.interpret_chemically is False
        or caption.visible is False
        or caption.offset_cm is None
        or caption.frame_cm is None
        or len(caption.glyphs) != 1
    ):
        return None
    glyph = caption.glyphs[0]
    size = glyph.style.size_cm
    face = glyph.style.face or 0
    if not size or face & 96 != 96 or abs(spec.charge or 0) > 1:
        return None
    symbol = spec.symbol
    count = spec.hydrogens or 0
    suffix = "H" + (str(count) if count > 1 else "") if count else ""
    charge = {1: "+", -1: "-"}.get(spec.charge or 0, "")
    if glyph.text != symbol + suffix + charge:
        return None
    font = glyph.style.font or atom.units.stylesheet.label_font
    edges = atom.molecule.visible_incident(atom)
    if not edges:
        return None
    if len(edges) != 1:
        span = Span(symbol, font, Unit.CM.convert(size, Unit.PT), face & ~96, "#000000")
        return _junction(atom, edges, span, check=check)
    if caption.line_starts or caption.alignment not in (
        None,
        LabelJustification.LEFT,
        LabelJustification.RIGHT,
    ):
        return None
    (edge,) = edges
    other = _other(atom, edge)
    if other.molecule is not atom.molecule:
        return None
    origin = Vec(*atom.world.origin)
    mid, _ = _terminal(atom, edge, atom.molecule.world)
    shift = (mid - origin) * (1 / atom.world.zoom)

    def offset(right: bool) -> tuple[float, float]:
        letter = symbol[-1] if right else symbol[0]
        advance = text_advance(letter, size, font, face) / 2
        return shift.x + (advance if right else -advance), shift.y + 0.39 * size

    was_right = caption.alignment is LabelJustification.RIGHT
    if check:
        # Save As rounds each coordinate independently to .01 pt.
        tolerance = Unit.PT.convert(0.03, Unit.CM) / atom.world.zoom
        x, y = offset(was_right)
        dx, dy = caption.offset_cm
        (left, _), (right, _) = caption.frame_cm
        if max(abs(x - dx), abs(y - dy), abs(right if was_right else left)) > tolerance:
            return None
        return caption
    dx_pt = Unit.CM.convert(other.world.origin[0] - origin.x, Unit.PT)
    face_right = len(glyph.text) > 1 and right_aligned(dx_pt)
    label = replace(caption, offset_cm=offset(face_right))
    if face_right == was_right:
        return label
    (x0, y0), (x1, y1) = caption.frame_cm
    align = LabelJustification.RIGHT if face_right else LabelJustification.LEFT
    return replace(
        label,
        frame_cm=((-x1, y0), (-x0, y1)),
        alignment=align,
        label_justification=align,
        justification=Justification.RIGHT if face_right else None,
    )


def molecule_bounds(molecule: Molecule, pose: Transform) -> tuple[float, float, float, float]:
    """Return left, top, right and bottom in the reaction's drawing plane, in cm."""
    sheet = molecule.units.stylesheet
    font = Unit.PT.convert(sheet.label_size, Unit.CM)
    left = top = inf
    right = bottom = -inf
    for atom in molecule.atoms:
        x, y = pose.apply(atom.local.origin)
        size = max(atom.label_sizes, default=atom.units.read_length(font))
        size = atom.units.length(size) * pose.zoom * atom.local.zoom
        incident = molecule.incident(atom)
        degree = len(incident)
        spec = atom.spec
        symbol = atom.symbol
        # A saved label frame is relative to its baseline. It captures offsets,
        # subscripts, super- and isotopic prefixes and left-facing hydrogens.
        if (
            spec
            and spec.letters
            and not atom.substituted
            and all(label.frame_cm is not None for label in spec.letters)
        ):
            for label in spec.letters:
                assert label.frame_cm is not None
                dx, dy = label.offset_cm or (0.0, 0.0)
                (x0, y0), (x1, y1) = label.frame_cm
                scale = pose.zoom * atom.local.zoom
                left = min(left, x + scale * (dx + x0))
                right = max(right, x + scale * (dx + x1))
                top = min(top, y + scale * (dy + y0))
                bottom = max(bottom, y + scale * (dy + y1))
            continue
        before = after = ascent = descent = 0.5 * molecule.units.stroke_cm * pose.zoom
        if degree == 1:
            mid, normal = _terminal(atom, incident[0], pose)
            x, y = mid.x, mid.y
            before = after = abs(normal.x)
            ascent = descent = abs(normal.y)
        if _labeled(atom, degree):
            before = after = text_advance(symbol, size, sheet.label_font, sheet.label_face or 0) / 2
            # Round capitals extend beyond the flat cap line.
            rounded = symbol.startswith(("C", "O", "G", "S"))
            ascent = (0.46 if rounded else 0.444) * size
            descent = (0.40 if rounded else 0.39) * size
            if spec and spec.hydrogens and not sheet.hide_implicit_hydrogens:
                h = text_advance("H", size, sheet.label_font, sheet.label_face or 0)
                if spec.hydrogens > 1:
                    h += text_advance(
                        str(spec.hydrogens), 0.75 * size, sheet.label_font, sheet.label_face or 0
                    )
                    descent = (0.62 if str(spec.hydrogens)[-1] in "035689" else 0.61) * size
                leading = not degree and symbol in ("O", "S", "F", "Cl", "Br", "I")
                if degree == 1:
                    other = _other(atom, incident[0])
                    leading = right_aligned(
                        Unit.CM.convert(pose.apply(other.local.origin)[0] - x, Unit.PT)
                    )
                if leading:
                    before += h
                else:
                    after += h
            if spec and (spec.charge or spec.radical):
                after += 0.44 * size
                ascent += 0.10 * size
            if atom.isotope:
                before += 0.42 * size * len(str(atom.isotope))
        left, right = min(left, x - before), max(right, x + after)
        top, bottom = min(top, y - ascent), max(bottom, y + descent)
    return left, top, right, bottom
