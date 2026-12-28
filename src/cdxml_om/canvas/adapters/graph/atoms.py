"""Resolve authored atom values and apply only the difference to an existing node."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from math import isclose

from cdxml_om._generated.creation import NodeValues
from cdxml_om._generated.enums import NodeType
from cdxml_om._generated.models import Annotation, Node, Text, TextRun
from cdxml_om.core.elements import HYDROGEN_ISOTOPES, SYMBOLS, element_symbol
from cdxml_om.core.errors import MutationError
from cdxml_om.core.geometry import Point2D
from cdxml_om.geometry.operations.context import FollowerTarget, Relabel
from cdxml_om.geometry.operations.controls import TextControls
from cdxml_om.geometry.style import scaled_length
from cdxml_om.geometry.text.styles import styles
from cdxml_om.geometry.visibility import visible

from ...chemistry import DefinitionSource, LabelSource
from ...coordinates import Unit
from ...structure import ABBREVIATIONS, PREFIXED, Atom, AtomLabel, Condensed
from ...style import Lettering, Script, Span
from .. import lettering, runs
from ..context import Projection
from ..inputs import ABBREVIATION
from ..roles import Hint, Role, has_hint, hint, label_alignment
from ..text import atom_label, label_anchor, label_placement, read_spans
from .abbreviations import expand, matches_definition
from .labels import extended, write_labels
from .specifications import atom_values, scalable_carbon

_ELEMENTS = {symbol: number for number, symbol in enumerate(SYMBOLS) if number}


def two_glyph_element(symbol: str) -> bool:
    return len(symbol) == 2 and symbol in _ELEMENTS


def _atom_color(ctx: Projection, atom: Atom) -> int | None:
    if atom.spec and atom.color == atom.spec.inherited_color:
        return None
    return ctx.color(atom.color)


def recolor(ctx: Projection, node: Node, atom: Atom) -> None:
    """Preserve explicit span overrides, even when they equal a base colour."""
    index = _atom_color(ctx, atom)
    previous = node.color
    node.color = index
    for i, text in enumerate(node.texts):
        if text.color == previous:
            text.color = index
        if not isinstance(atom, Condensed) or i or not text.runs:
            for run in text.runs:
                if run.color == previous:
                    run.color = index
            continue
        groups = lettering.partition(lettering.visible(text), atom.spans)
        for span, group in zip(atom.spans, groups, strict=True):
            if span.color is None:
                for part in group:
                    if part.color == previous:
                        part.color = index
        if text.color == index and any(s.color == atom.color for s in atom.spans):
            size = Unit.PT.convert(text.runs[0].size or atom.units.stylesheet.label_size, Unit.CM)
            style = Lettering(atom.spans, atom.color, atom.align, size, False, False)
            lettering.remember(ctx, text, style)


def _can_retire(text: Text) -> bool:
    """An external editor may have extended an originally automatic label."""
    if text.document.references_to(text) or extended(text):
        return False
    for part in text.iter_children():
        if isinstance(part, TextRun) and runs.managed(part):
            continue
        # We recreate our own offset marker with the replacement label.
        # Foreign annotations, markup and external references must survive.
        if (
            not isinstance(part, Annotation)
            or part.keyword != Hint.ROLE
            or hint(text, Hint.ROLE) != Role.MANUAL_LABEL
            or text.document.references_to(part)
            or part.__cdxml_has_children__()
            or part.has_extra_data(
                Annotation.id.property_id,
                Annotation.keyword.property_id,
                Annotation.content.property_id,
            )
        ):
            return False
    return True


class Approach(Enum):
    """The four cases distinguished by terminal label and glyph selection."""

    LEFT = auto()
    RIGHT = auto()
    VERTICAL = auto()
    DIAGONAL = auto()


def approach(ctx: Projection, atom: Atom, other: Atom) -> Approach:
    x, y = ctx.point(atom, atom.world.origin)
    nx, ny = ctx.point(other, other.world.origin)
    dx, dy = nx - x, ny - y
    # A diagonal must remain a tie after encoding both endpoints and
    # composing another local turn.
    if isclose(abs(dx), abs(dy), rel_tol=1e-12, abs_tol=1e-8):
        return Approach.DIAGONAL
    if abs(dy) > abs(dx):
        return Approach.VERTICAL
    return Approach.RIGHT if dx > 0 else Approach.LEFT


def _vertical(ctx: Projection, atom: Atom) -> bool:
    edges = ctx.contacts(atom)
    if len(edges) != 1:
        return False
    edge = edges[0]
    other = edge.start if edge.end is atom else edge.end
    return approach(ctx, atom, other) is Approach.VERTICAL


def read_label(ctx: Projection, atom: Atom) -> AtomLabel | None:
    """Classify an authored baseline after all visible contacts have been bound."""
    node = ctx.native(atom, Node)
    if len(node.texts) != 1:
        return None
    text = node.texts[0]
    if not visible(text):
        return None
    sizes = tuple(style.size for row, style in styles(text, node) if row.content)
    if not sizes or min(sizes) <= 0:
        return None
    offset = None
    zoom = ctx.zoom(atom)
    if point := text.position:
        origin = ctx.point(atom, atom.world.origin)
        x, y = point.x - origin[0], point.y - origin[1]
        offset = Unit.PT.convert(x, Unit.CM) / zoom, Unit.PT.convert(y, Unit.CM) / zoom
        if label_alignment(node) is not None and hint(text, Hint.ROLE) != Role.MANUAL_LABEL:
            spans = read_spans(text, ctx)
            a, b = label_anchor(
                atom.symbol, atom.align, spans, origin, sizes[0], vertical=_vertical(ctx, atom)
            )
            if abs(a - point.x) <= 1e-7 and abs(b - point.y) <= 1e-7:
                offset = None
    if offset is None and all(
        isclose(size, atom.units.stylesheet.label_size * zoom, abs_tol=1e-8) for size in sizes
    ):
        return None
    local = tuple(Unit.PT.convert(size, Unit.CM) / zoom for size in sizes)
    return AtomLabel(offset, local)


def refresh_prefix(ctx: Projection, node: Node) -> None:
    """Re-evaluate the attachment glyph if a terminal bond was added or turned."""
    atom = ctx.logical.get(node)
    if not isinstance(atom, Atom) or atom.label_offset is not None:
        return
    if isinstance(atom, Condensed):
        if atom.spans[0].script is not Script.SUPER:
            return
    elif atom.symbol not in PREFIXED:
        return
    if label_alignment(node) is None or len(node.texts) != 1:
        return
    text = node.texts[0]
    spans = read_spans(text, ctx)
    if len(spans) < 2 or spans[0].script is not Script.SUPER:
        return
    anchor = label_anchor(
        atom.symbol,
        atom.align,
        spans,
        ctx.point(atom, atom.world.origin),
        text.runs[0].size or atom.units.stylesheet.label_size * ctx.zoom(atom),
        vertical=_vertical(ctx, atom),
    )
    p = text.position
    if p is None or (p.x, p.y) != anchor:
        text.position = anchor


@dataclass(frozen=True, slots=True)
class AtomTarget:
    """The desired native specification, independent of any previous preview."""

    atom: Atom
    kind: NodeType = NodeType.ELEMENT
    element: int | None = None
    hydrogens: int | None = None
    isotope: int | None = None

    @staticmethod
    def read_symbol(node: Node) -> str:
        """Recover the editable atom, independent of any visible hydrogen suffix."""
        if node.node_type is NodeType.ELEMENT and 0 < node.element < len(SYMBOLS):
            return element_symbol(node.element, node.isotope)
        names = (text.plain_text for text in node.texts if text.plain_text)
        return next(names, node.generic_nickname or "*")

    @classmethod
    def of(cls, atom: Atom) -> AtomTarget:
        spec = atom.spec
        if spec is not None and not atom.substituted:
            return cls(
                atom,
                spec.kind or NodeType.ELEMENT,
                spec.element,
                spec.hydrogens,
                spec.isotope,
            )
        if isinstance(atom, Condensed):
            return cls(atom, NodeType.FRAGMENT)
        symbol = atom.symbol
        if symbol in ABBREVIATIONS:
            return cls(atom, NodeType.NICKNAME)
        if symbol in HYDROGEN_ISOTOPES:
            return cls(atom, element=1, hydrogens=0, isotope=HYDROGEN_ISOTOPES[symbol])
        if symbol == "C" and atom.label_geometry is None:
            return cls(atom)
        if symbol not in _ELEMENTS:
            raise ValueError(f"unrecognized element or abbreviation {symbol!r}")
        return cls(atom, element=_ELEMENTS[symbol], hydrogens=0)

    @property
    def implicit(self) -> bool:
        if self.kind is not NodeType.ELEMENT or self.element is not None:
            return False
        # A hand-drawn cumulene needs the same central C as an imported
        # molecular drawing. Keep authored labels under their own control.
        return not self.cumulene

    @property
    def cumulene(self) -> bool:
        atom = self.atom
        if atom.symbol != "C" or (atom.spec is not None and not atom.spec.automatic):
            return False
        bonds = atom.molecule.incident(atom)
        return len(bonds) == 2 and all(b.order == 2 for b in bonds)

    def fields(self) -> NodeValues:
        """Omitted inputs on creation become explicit removals during substitution."""
        return NodeValues(
            node_type=None if self.kind is NodeType.ELEMENT else self.kind,
            element=self.element,
            isotope=self.isotope,
            num_hydrogens=self.hydrogens,
        )

    def _scaled_size(self, ctx: Projection) -> float:
        return scaled_length(ctx.doc.root.label_size or 10.0, ctx.zoom(self.atom))

    def implicit_size(self, ctx: Projection) -> float | None:
        """Only a rendered, magnified carbon needs to override the document size."""
        if not self.implicit or ctx.zoom(self.atom) == 1:
            return None
        if not scalable_carbon(ctx, self.atom):
            return None
        return self._scaled_size(ctx)

    def sync_size(self, ctx: Projection, node: Node) -> None:
        """A new neighbour or an explicit label can retire a generated size.

        A retained override belongs to the source unless both the managed
        label and its effective size agree with the former implicit carbon.
        """
        previous = node.label_size
        if previous is not None and (
            label_alignment(node) is None
            or not isclose(previous, self._scaled_size(ctx), rel_tol=1e-12, abs_tol=1e-12)
        ):
            return
        target = self.implicit_size(ctx)
        if previous != target:
            node.label_size = target

    def values(self, ctx: Projection) -> NodeValues:
        atom = self.atom
        spec = atom.spec
        row = NodeValues(
            position=ctx.point(atom, atom.world.origin),
            color=_atom_color(ctx, atom),
            z=ctx.z(atom.layer),
        )
        if spec is not None:
            row.update(atom_values(ctx, atom, spec))
            if not spec.automatic:
                return row
        if spec is None or atom.substituted:
            row.update(self.fields())
        if self.implicit:
            row["label_size"] = self.implicit_size(ctx)
        return row

    def complete(self, ctx: Projection, node: Node) -> None:
        """Only annotations we author give permission to retire an automatic label."""
        atom = self.atom
        if atom.atom_map is not None and not has_hint(node, Hint.ATOM_MAP):
            ctx.relations.remember(node, Hint.ATOM_MAP, str(atom.atom_map))
        if (spec := atom.spec) is not None and not spec.automatic:
            write_labels(ctx, atom, node, spec)
            if spec.label_source is LabelSource.OVERRIDE:
                if not has_hint(node, Hint.ATOM_LABEL):
                    ctx.relations.remember(node, Hint.ATOM_LABEL, atom.align)
                if (
                    spec.kind is NodeType.NICKNAME
                    and not spec.explicit_definition
                    and not isinstance(atom, Condensed)
                    and node.texts
                    and (name := node.texts[0].plain_text) in ABBREVIATIONS
                ):
                    expand(node, name)
            return
        self._author(ctx, node)

    def _author(self, ctx: Projection, node: Node) -> None:
        atom = self.atom
        if not has_hint(node, Hint.ATOM_LABEL):
            ctx.relations.remember(node, Hint.ATOM_LABEL, atom.align)
        if self.kind is NodeType.NICKNAME and not isinstance(atom, Condensed):
            expand(node, atom.symbol)
        if not self.implicit:
            atom_label(ctx, node, atom, vertical=_vertical(ctx, atom))
            ctx.alias(atom, node.texts[-1])

    @staticmethod
    def _simple(node: Node, text: Text | None, previous: str) -> bool:
        return (
            node.node_type is NodeType.ELEMENT
            and not node.charge
            and not node.generic_nickname
            and not node.element_list
            and (not node.isotope or previous in HYDROGEN_ISOTOPES)
            and (
                text is None
                or (
                    len(node.texts) == 1
                    and len(text.runs) == 1
                    and text.runs[0].content == previous
                )
            )
        )

    def _changes(self, node: Node) -> NodeValues:
        fields = self.fields()
        # Preserve explicit native defaults on unrelated properties.
        if node.node_type is self.kind:
            del fields["node_type"]
        if node.isotope == (self.isotope or 0):
            del fields["isotope"]
        return fields

    def carried_label(self, ctx: Projection, node: Node, previous: str) -> FollowerTarget | None:
        """A retained automatic label needs no membership or reference changes."""
        if (
            self.implicit
            or self.kind is not NodeType.ELEMENT
            or (self.atom.spec is not None and not self.atom.spec.automatic)
            or len(node.texts) != 1
            or label_alignment(node) is None
        ):
            return None
        text = node.texts[0]
        if not self._simple(node, text, previous) or not _can_retire(text):
            return None
        point, _ = label_placement(ctx, self.atom, (Span(self.atom.symbol),))
        return FollowerTarget(
            TextControls(text).relabel(Point2D(*point)),
            (text,),
            Relabel(node, self._changes(node), text, self.atom.symbol),
        )

    def revise(self, ctx: Projection, node: Node, previous: str) -> None:
        spec = self.atom.spec
        original = spec if spec and not spec.automatic and not self.atom.substituted else None
        # First construction queues the marker until publication. A later
        # substitution can also have introduced a managed label on a plain atom.
        managed = label_alignment(node) is not None or bool(
            spec is not None and spec.label_source is LabelSource.OVERRIDE
        )
        prior_nickname = node.node_type is NodeType.NICKNAME
        nickname = self.kind is NodeType.NICKNAME
        text = node.texts[0] if node.texts else None
        if prior_nickname:
            ctx.require_inputs(ABBREVIATION)
            if (
                not managed
                or (spec is not None and spec.definition is DefinitionSource.CUSTOM)
                or previous not in ABBREVIATIONS
                or len(node.fragments) != 1
                or not matches_definition(node.fragments[0], previous)
                or len(node.texts) != 1
                or text is None
                or text.plain_text != previous
            ):
                raise MutationError("cannot replace a custom abbreviation automatically")
        elif original and text is None and not original.letters:
            # Reverting a preview of a generated isotope or an implicit label
            # restores the complete typed pair, including an omitted hydrogen count.
            ctx.doc.__cdxml_apply_atom__(node, self.fields())
            return
        elif (
            text is None
            and spec is not None
            and spec.isotope
            and node.node_type is self.kind is NodeType.ELEMENT
            and not node.generic_nickname
            and not node.element_list
        ):
            # A mass identifies a nucleus. Replacing 13C with F must not
            # silently request 13F, even after intermediate previews.
            ctx.doc.__cdxml_apply_atom__(node, self._changes(node))
            return
        elif not self._simple(node, text, previous):
            # Let the OM keep charged labels and refuse unrecognized custom formulae.
            if nickname or self.isotope:
                raise MutationError("cannot synchronize this atom label automatically")
            ctx.doc.update_atom(node, element=self.element or 6, num_hydrogens=self.hydrogens)
            return

        retiring = (
            prior_nickname or nickname or self.implicit or bool(original and not original.letters)
        )
        automatic = managed and (text is None or not retiring or _can_retire(text))
        if (nickname or prior_nickname) and text is not None and not automatic:
            raise MutationError("cannot replace an imported label with an abbreviation")
        if prior_nickname:
            # An atom map, a caption or any other indexed reference can target
            # a member of the private definition, including one of its bonds.
            ctx.doc.delete(node.fragments[0])
        retire = text if retiring and automatic else None
        if retire is not None:
            ctx.retire_alias(retire)
            text = None

        fields = self._changes(node)
        if self.implicit and text is not None and not original:
            fields["element"] = 6
            fields["num_hydrogens"] = 0
        if text is None:
            ctx.doc.__cdxml_apply_atom__(node, fields, retire=retire)
            # A previous explicit atom had no automatic node-level override,
            # even when its custom size equals the effective document default.
            if (self.implicit and node.label_size is None) or (managed and previous == "C"):
                self.sync_size(ctx, node)
            if not original:
                self._author(ctx, node)
            elif original.label_source is LabelSource.OVERRIDE:
                self.complete(ctx, node)
        else:
            position = None
            label = self.atom.label_geometry
            if (label is not None and label.offset_cm is not None) or (
                managed and _can_retire(text)
            ):
                point, _ = label_placement(ctx, self.atom, (Span(self.atom.symbol),))
                position = Point2D(*point)
            # Restoring a symbol after a preview also restores its hydrogen
            # suffix and lettering. The chemical symbol alone is not the caption.
            content = self.atom.symbol
            if original and len(original.letters) == 1:
                glyphs = original.letters[0].glyphs
                if len(glyphs) == 1:
                    content = glyphs[0].text
            ctx.doc.__cdxml_apply_atom__(node, fields, label=(text, content, position))
