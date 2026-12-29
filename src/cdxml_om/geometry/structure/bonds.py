"""Visible tracks, outlines and decorations after label and crossing exclusions."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from itertools import pairwise

from cdxml_om._generated.enums import BondDisplay as Display
from cdxml_om._generated.enums import BondOrder, Connectivity
from cdxml_om._generated.models import Bond, ChemicalProperty, Node
from cdxml_om.core.geometry import BoundingBox

from ..graphics.heads import Head, dative_span
from ..paths import Path
from ..primitives import Vec, bounds, expand, union
from ..style import DrawingStyle
from ..text.ink import LabelInk
from ..visibility import bond_display, hidden_terminus
from .crossings import Crossing
from .joins import bold_outline, centered_extension, outer_corner, overlap, wedge_outline
from .network import Edge, Network
from .network import tracks as parallel_tracks
from .strokes import HASHED, Adjustment, Contact, Highlight, Outline, Part, Pen, Stroke

_JOINED = (*HASHED, Display.BOLD, Display.SOLID)


@dataclass(frozen=True, slots=True)
class BondGeometry:
    pen: Pen
    strokes: tuple[Stroke | Outline, ...]
    frame: BoundingBox
    draft_ink: BoundingBox | None
    highlight: Highlight | None = None

    def parts(self, adjust: Adjustment | None = None) -> Iterator[Part]:
        for stroke in self.strokes:
            if isinstance(stroke, Outline):
                yield stroke
            else:
                yield from stroke.parts(self.pen, adjust)

    @property
    def ink(self) -> BoundingBox | None:
        """Extent at contact planes, excluding raster padding and seam overdraw."""
        parts = tuple(self.parts())
        if not parts:
            return None
        box = union(bounds(part.points) if isinstance(part, Head) else part.ink for part in parts)
        return union((box, self.highlight.frame)) if self.highlight else box


def _offsets(style: DrawingStyle, graph: Network, edge: Edge) -> Iterator[tuple[float, Display]]:
    bond = edge.bond
    order = edge.stroke_order
    if order in (BondOrder.DOUBLE, BondOrder.AROMATIC, BondOrder.TRIPLE):
        yield from parallel_tracks(graph, edge)
    elif edge.single_track and bond.display2 == Display.DOTTED_HYDROGEN:
        # ChemDraw saves hydrogen bonds as a single Dash with this Display2.
        yield 0.0, Display.DOTTED_HYDROGEN
    else:
        query = order == (BondOrder.SINGLE | BondOrder.DOUBLE) and any(
            tag.visible and tag.name == "query" and tag.texts for tag in bond.object_tags
        )
        if not edge.single_track and order != BondOrder.DATIVE and not query:
            style.issue(bond, f"approximated bond order {order!s} by a single stroke")
        yield 0.0, bond_display(bond)


def _track_ends(
    style: DrawingStyle,
    graph: Network,
    edge: Edge,
    pen: Pen,
    margin: float,
    display: Display | None,
    shift: Vec,
    end_shift: Vec,
    *,
    inset: bool,
) -> tuple[Contact, Contact]:
    """Place the two faces independently. A crossed pair has no shared join."""

    def endpoint(node: Node, point: Vec, delta: Vec) -> Contact:
        along = edge.direction(node)
        offset = 0.0
        if delta.length:
            if inset:
                offset = graph.inset(node, along, delta.unit(), delta.length)
            elif display is not None and edge.stroke_order == BondOrder.DOUBLE:
                offset = -centered_extension(graph, node, along, delta)
        minimum, gap = offset, margin
        joined = False
        width = pen.width
        if label := graph.labels.get(node):
            # The center line sets one common contact plane for parallel tracks.
            gap = node.margin_width if node.margin_width is not None else margin
            # A lone atom uses the regular contact strip. On a multi-letter
            # label the broad flank can also meet the neighboring glyph.
            broad = (
                node is edge.end and display in (Display.WEDGE_BEGIN, Display.WEDGED_HASH_BEGIN)
            ) or (node is edge.begin and display in (Display.WEDGE_END, Display.WEDGED_HASH_END))
            if broad and label.glyphs and sum(len(s.text) for s in label.glyphs.spans) > 1:
                width = 1.5 * pen.bold
                if not label.contours:
                    label = replace(label, contours=label.glyphs.profiles())
            offset = max(offset, label.distance(point, along, gap, width))
        elif (
            not delta.length
            and display in _JOINED
            and len(graph.incident[node]) > 1
            and not (node is edge.end and edge.bond.order == BondOrder.DATIVE)
        ):
            joined = display not in HASHED
            if joined:
                minimum = -pen.width / 2
            # Leave one pitch before the first hash at a junction.
            offset = (
                pen.spacing if display in HASHED else -overlap(style, graph, node, edge, pen.width)
            )
        return Contact(point, along, delta, offset, minimum, label, gap, joined, width)

    return endpoint(edge.begin, edge.a, shift), endpoint(edge.end, edge.b, end_shift)


def _exposed_length(start: Contact, end: Contact) -> float:
    """Length between the two contact planes, excluding overdraw at a join."""
    length = (end.origin - start.origin).dot(start.along)
    return length - max(0.0, start.offset) - max(0.0, end.offset)


def _preferred_span(pen: Pen, display: Display, order: BondOrder, multiple: bool) -> float:
    """Leave room for two hashes, a visible tip, or distinct parallel strokes."""
    if display in HASHED:
        return pen.spacing + pen.width
    if order == BondOrder.DATIVE:
        return dative_span(pen.width)
    return 2 * pen.width if multiple else pen.width / 2


def _fit_short_bond(
    edge: Edge,
    pen: Pen,
    margin: float,
    start: Contact,
    end: Contact,
    *,
    minimum: float,
    hashed: bool,
) -> tuple[Contact, Contact] | None:
    """Relax inherited label whitespace while keeping the attachment glyphs clear.

    On a short bond the default gap may consume an otherwise drawable stroke.
    Retain track offsets, explicit node margins and the join geometry. For
    hashes a full pitch at the junction is whitespace too. Leave room for
    two bars where possible, keeping the tip clear of the adjacent strokes.
    """

    def fit(contact: Contact, node: Node, gap: float) -> Contact:
        if contact.label is None:
            if hashed and contact.offset == pen.spacing:
                return replace(contact, offset=min(pen.spacing, pen.width / 2 + gap))
            return contact
        if node.margin_width is not None:
            return contact
        distance = contact.label.distance(contact.origin, contact.along, gap, contact.width)
        return replace(contact, offset=max(contact.minimum, distance), gap=gap)

    def at(gap: float) -> tuple[Contact, Contact]:
        return fit(start, edge.begin, gap), fit(end, edge.end, gap)

    if start.label and end.label:
        # A saved isotope prefix can leave less than one pen width between
        # adjacent labels. Use the same contacts as the unboxed formulas.
        if start.label.attachment and edge.begin.margin_width is None:
            start = replace(start, label=LabelInk(start.label.attachment))
        if end.label.attachment and edge.end.margin_width is None:
            end = replace(end, label=LabelInk(end.label.attachment))
    first, last = at(0)
    available = _exposed_length(first, last)
    if available <= 0:
        return None
    if available <= minimum:
        return first, last
    lo, hi = 0.0, margin
    for _ in range(16):
        gap = (lo + hi) / 2
        a, b = at(gap)
        if _exposed_length(a, b) >= minimum:
            lo, first, last = gap, a, b
        else:
            hi = gap
    return first, last


_Foreground = Callable[[Bond], BondGeometry | None]


def _covers(
    style: DrawingStyle, graph: Network, edge: Edge, margin: float, foreground: _Foreground
) -> Iterator[Crossing]:
    """Reserve each higher-Z stroke, including the thin track of a bold double bond."""
    for other in graph.foreground(edge):
        bond = other.bond
        if hidden_terminus(other.begin) or hidden_terminus(other.end):
            continue
        if other.crossed:
            # The endpoints exchange tracks after trimming at labels and
            # joins. Use the actual diagonals already solved for this sheet.
            if geometry := foreground(bond):
                for stroke in geometry.strokes:
                    if isinstance(stroke, Stroke):
                        yield Crossing(
                            stroke.start.point, stroke.end.point, geometry.pen.width, margin
                        )
            continue
        # A cross-link or cyclic return may run around an entire peptide.
        # Clear the actual segments, never an imaginary chord through it.
        if route := _sequence_route(style, graph, other, Pen.of(bond, style)):
            for stroke in route.strokes:
                if isinstance(stroke, Outline):
                    for path in stroke.paths:
                        for a, b in pairwise(path.vertices()):
                            if a != b:
                                yield Crossing(a, b, stroke.width, margin)
            continue
        normal = other.vector.unit().right()
        tracks = tuple(
            parallel_tracks(graph, other)
            if other.stroke_order in (BondOrder.DOUBLE, BondOrder.AROMATIC, BondOrder.TRIPLE)
            else ((0.0, bond_display(bond)),)
        )
        # A mixed double bond clears the same distance beyond both outer
        # tracks. The track separation already includes half the pen difference.
        plain = bond.line_width or style.line_width
        bold = bond.bold_width or style.bold_width
        widths = [bold if display == Display.BOLD else plain for _, display in tracks]
        if len(tracks) == 2:
            widths = [sum(widths) / 2] * 2
        for (distance, _), width in zip(tracks, widths, strict=True):
            shift = normal * distance
            yield Crossing(other.a + shift, other.b + shift, width, margin)


def _residue_edge(
    style: DrawingStyle, graph: Network, node: Node, direction: int, contact: float
) -> float | None:
    """Find the outward edge of the expanded residue at one sequence end."""
    for ref in node.document.references_to(node):
        group = ref.source
        if (
            not isinstance(group, ChemicalProperty)
            or group.name != "Residue"
            or not group.chemical_property_is_active
            or group.chemical_property_display_id is None
        ):
            continue
        extent = direction * contact
        for member in group.basis_objects:
            if isinstance(member, Node) and member in graph.points:
                extent = max(extent, direction * graph.points[member].x)
            elif isinstance(member, Bond) and member in graph.edges:
                arm = graph.edges[member]
                reach = abs(arm.vector.unit().y) * Pen.of(member, style).width / 2
                extent = max(extent, direction * arm.a.x + reach, direction * arm.b.x + reach)
        return direction * extent
    return None


def _cyclic(
    style: DrawingStyle, graph: Network, edge: Edge, pen: Pen, margin: float
) -> BondGeometry | None:
    """Close a laid-out sequence below the chain, but keep short ring edges direct."""
    pitch = style.root.bond_length or 14.4
    if (
        edge.bond.order != BondOrder.SINGLE
        or bond_display(edge.bond) != Display.SOLID
        or abs(edge.vector.x) <= max(1.5 * pitch, abs(edge.vector.y))
    ):
        return None
    a, b, first, last = edge.a, edge.b, edge.begin, edge.end
    if a.x > b.x:
        a, b, first, last = b, a, last, first
    # The lower rail clears the entire chain. Each turn clears just its
    # terminal residue, which can include a distant branch in BasisObjects.
    bottom = bounds((a, b, *graph.closure_points(edge))).bottom

    def terminal(point: Vec, node: Node, direction: int) -> tuple[Vec, float, float]:
        gap = margin if node.margin_width is None else node.margin_width
        label = graph.labels.get(node)
        ink = label.distance(point, Vec(direction, 0), gap, pen.width) if label else gap
        tip = Vec(point.x + direction * ink, point.y)
        contact = tip.x - direction * gap
        outer = _residue_edge(style, graph, node, direction, contact)
        if outer is None:
            outer = tip.x if label else point.x
        return tip, outer + direction * pitch, label.box.bottom + gap if label else point.y

    a, left, first_bottom = terminal(a, first, -1)
    b, right, last_bottom = terminal(b, last, 1)
    bottom = max(bottom, first_bottom, last_bottom) + pitch / 4
    path = Path(a, (Vec(left, a.y), Vec(left, bottom), Vec(right, bottom), Vec(right, b.y), b))
    route = Outline((path,), pen.width)
    return BondGeometry(pen, (route,), route.ink, route.ink)


def _bridge(
    style: DrawingStyle, graph: Network, edge: Edge, pen: Pen, margin: float
) -> BondGeometry | None:
    """Route a sequence cross-link outside the residue labels."""
    if edge.bond.order != BondOrder.SINGLE or bond_display(edge.bond) != Display.SOLID:
        return None
    start, end = graph.labels.get(edge.begin), graph.labels.get(edge.end)
    if start is None or end is None:
        return None
    a, b = edge.a, edge.b
    first, last = start.box, end.box
    if a.y > b.y:
        a, b, first, last = b, a, last, first
    if last.top - first.bottom > 2 * margin + pen.width:
        # Two different rows. Meet in the open strip between their labels.
        y1, y2 = first.bottom + margin, last.top - margin
        turn = (y1 + y2) / 2
    else:
        # ChemDraw adds the label clearance to the bridge height when
        # opening a sequence. The saved fragment box excludes that margin.
        reach = edge.bond.hash_spacing or (style.root.bond_length or 14.4) / 2
        y1, y2 = first.top - margin, last.top - margin
        turn = min(a.y - reach - margin, y1 - pen.width, y2 - pen.width)
    path = Path(Vec(a.x, y1), (Vec(a.x, turn), Vec(b.x, turn), Vec(b.x, y2)))
    route = Outline((path,), pen.width)
    return BondGeometry(pen, (route,), route.ink, route.ink)


def _staggered(
    style: DrawingStyle, graph: Network, edge: Edge, pen: Pen, margin: float
) -> BondGeometry | None:
    """A wrapped sequence uses one real bond with a return path between the lines."""
    if (
        edge.bond.order != BondOrder.SINGLE
        or bond_display(edge.bond) != Display.SOLID
        or abs(edge.vector.y) <= pen.width
    ):
        return None
    start, end = edge.begin, edge.end
    a, b = edge.a, edge.b
    if a.y > b.y:
        start, end, a, b = end, start, b, a
    upper, lower = graph.labels.get(start), graph.labels.get(end)
    if upper is None or lower is None:
        return None
    pitch = graph.residue_pitch(edge, style.root.bond_length or 14.4)
    # A tilted neighbor or a short diagonal still takes the normal direct
    # path. A return can also run to the right or end in the same column.
    if b.y - a.y <= pitch / 2 or edge.vector.dot(edge.vector) <= 2 * pitch**2:
        return None
    right = upper.box.right + (start.margin_width if start.margin_width is not None else margin)
    left = lower.box.left - (end.margin_width if end.margin_width is not None else margin)
    reach = 0.3 * pitch
    middle = (a.y + b.y) / 2
    points = (
        Vec(right, a.y),
        Vec(right + reach, a.y),
        Vec(right + reach, middle),
        Vec(left - reach, middle),
        Vec(left - reach, b.y),
        Vec(left, b.y),
    )
    route = Outline((Path(points[0], points[1:]),), pen.width)
    return BondGeometry(pen, (route,), route.ink, route.ink)


def _sequence_route(
    style: DrawingStyle, graph: Network, edge: Edge, pen: Pen
) -> BondGeometry | None:
    bond = edge.bond
    margin = bond.margin_width if bond.margin_width is not None else style.margin
    if bond.connectivity == Connectivity.STAGGERED:
        return _staggered(style, graph, edge, pen, margin)
    if bond.connectivity == Connectivity.BRIDGED:
        return _bridge(style, graph, edge, pen, margin)
    if bond.connectivity == Connectivity.CYCLIC:
        return _cyclic(style, graph, edge, pen, margin)
    return None


def bond_geometry(
    style: DrawingStyle, graph: Network, edge: Edge, foreground: _Foreground
) -> BondGeometry | None:
    bond = edge.bond
    if hidden_terminus(edge.begin) or hidden_terminus(edge.end):
        return None
    pen = Pen.of(bond, style)
    margin = bond.margin_width if bond.margin_width is not None else style.margin
    if route := _sequence_route(style, graph, edge, pen):
        return route
    strokes: list[Stroke | Outline] = []
    axis = edge.direction(edge.begin)
    offsets = tuple(_offsets(style, graph, edge))
    covers = tuple(_covers(style, graph, edge, margin, foreground))
    crossed = edge.crossed
    points: list[Vec] = []
    corners: list[tuple[Vec, ...]] = []
    for i, (distance, display) in enumerate(offsets):
        shift = axis.right() * distance
        end_shift = axis.right() * offsets[1 - i][0] if crossed else shift
        if crossed:
            display = Display.SOLID
        start, end = _track_ends(
            style,
            graph,
            edge,
            pen,
            margin,
            None if crossed else display,
            shift,
            end_shift,
            inset=len(offsets) == 2 and offsets[0][0] == 0,
        )
        if (start.label or end.label) and (
            display in (Display.SOLID, Display.DASH) or display in HASHED
        ):
            minimum = _preferred_span(pen, display, edge.stroke_order, len(offsets) > 1)
            exposed = _exposed_length(start, end)
            # Reserve a legible segment between adjacent isotope labels and
            # enough length for a second bar on a hashed bond.
            isotopic = bool(
                start.label and end.label and (start.label.attachment or end.label.attachment)
            )
            if isotopic:
                minimum = max(minimum, 2 * pen.width)
            blocked = exposed <= 0 or ((isotopic or display in HASHED) and exposed < minimum)
            if blocked and margin > 0 and bond.margin_width is None:
                fitted = _fit_short_bond(
                    edge, pen, margin, start, end, minimum=minimum, hashed=display in HASHED
                )
                if fitted is not None:
                    start, end = fitted
                    exposed = _exposed_length(start, end)
            if exposed <= 0 and display not in HASHED:
                continue
        a, b = start.point, end.point
        if (b - a).dot(axis) <= 0:
            if display in HASHED and len(offsets) == 1:
                style.issue(bond, "no space for hashes between the bond ends")
                return None
            continue
        points.extend((a, b))
        if not distance and not crossed and not covers:
            polygon: tuple[Vec, ...] = ()
            if display == Display.BOLD and edge.stroke_order in (
                BondOrder.SINGLE,
                BondOrder.DOUBLE,
            ):
                polygon = bold_outline(style, graph, edge, a, b, pen.bold)
            elif display in (Display.WEDGE_BEGIN, Display.WEDGE_END):
                polygon = wedge_outline(style, graph, edge, a, b, pen.width, pen.bold)
            elif display in (Display.SOLID, Display.DASH):
                for node in (edge.begin, edge.end):
                    if face := outer_corner(style, graph, edge, node, pen.width):
                        corners.append(face)
            if polygon:
                strokes.append(Outline.polygon(polygon))
                points.extend(polygon)
                continue
        stroke = Stroke(
            start,
            end,
            display,
            covers,
            edge.single_track,
            bond.order == BondOrder.DATIVE,
        )
        strokes.append(stroke)
        if stroke.dative:
            for part in stroke.parts(pen):
                if isinstance(part, Head):
                    points.extend(part.points)
    strokes.extend(Outline.polygon(corner) for corner in corners)
    if points:
        box = bounds(points)
        # A single butt-capped stroke may set the draft's width or height
        # between small labels. The unused bold pen must not enlarge that crop.
        ink = None
        if (
            style.draft
            and len(points) == 2
            and offsets[0][1] in (Display.SOLID, Display.DASH)
            and edge.stroke_order != BondOrder.DATIVE
        ):
            normal = axis.right() * (pen.width / 2)
            ink = bounds(
                (points[0] - normal, points[0] + normal, points[1] - normal, points[1] + normal)
            )
        frame = expand(box, max(pen.bold, pen.width))
        highlight = None
        if bond.highlight_color is not None:
            # Follow the same contact planes as the foreground stroke.
            a = (
                edge.a + axis * ((points[0] - edge.a).dot(axis))
                if edge.begin in graph.labels
                else edge.a
            )
            b = (
                edge.b + axis * ((points[1] - edge.b).dot(axis))
                if edge.end in graph.labels
                else edge.b
            )
            highlight = Highlight(a, b, Highlight.pen(style, pen.width, pen.bold))
            frame = union((frame, highlight.frame))
        return BondGeometry(pen, tuple(strokes), frame, ink, highlight)
    style.issue(bond, "end labels leave no space for the bond")
    return None
