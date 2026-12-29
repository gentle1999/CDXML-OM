"""Choose a single visible representation for both layout and drawing."""

from __future__ import annotations

from collections.abc import Iterator
from typing import TypeAlias, TypeGuard

from cdxml_om._generated.enums import (
    BondDisplay,
    BondOrder,
    ExternalConnectionType,
    PositioningType,
    Radical,
    SequenceType,
)
from cdxml_om._generated.models import (
    Arrow,
    BioShape,
    Bond,
    Curve,
    EmbeddedObject,
    Fragment,
    GEPPlate,
    Graphic,
    Group,
    Node,
    ObjectTag,
    Page,
    PlasmidMap,
    Represent,
    Spectrum,
    Table,
    Text,
    TLCPlate,
)
from cdxml_om.core.errors import CodecError, ReferenceResolutionError
from cdxml_om.core.models import CDXMLElement

from .style import DrawingStyle

Drawable = (
    Arrow
    | BioShape
    | Bond
    | Curve
    | Graphic
    | GEPPlate
    | Node
    | PlasmidMap
    | Spectrum
    | Table
    | Text
    | TLCPlate
)


Representable = Drawable | EmbeddedObject


Scope: TypeAlias = Page | Group | Fragment


def hidden_terminus(node: Node) -> bool:
    """Saved terminal atoms and their bonds can be suppressed independently of residues."""
    if node.external_connection_type != ExternalConnectionType.TERMINUS:
        return False
    source = node if node.is_explicit(Node.show_sequence_termini) else node.document.root
    return not source.show_sequence_termini


def residue_block(text: Text) -> Node | None:
    """Identify a generated block number, leaving ordinary residue captions alone."""
    tag = text.parent
    if (
        not isinstance(tag, ObjectTag)
        or not tag.is_explicit(ObjectTag.name)
        or tag.name != "residueID"
        or tag.positioning_type != PositioningType.OFFSET
        or not tag.tracking
    ):
        return None
    node = tag.parent
    if not isinstance(node, Node) or not node.show_residue_id or node.residue_id is None:
        return None
    fragment = node.parent
    if (
        isinstance(fragment, Fragment)
        and fragment.sequence_type == SequenceType.BIOPOLYMER
        and fragment.number_residue_blocks
        and text.plain_text == str(node.residue_id)
    ):
        return node
    return None


def bond_stroke_order(bond: Bond) -> BondOrder:
    """Resolve painted multiplicity without changing the document's chemical order."""
    order = bond.order
    # ChemDraw can store fractional orders on ordinary strokes, stereo
    # wedges and rings with a separate circle. A half step does not draw
    # a dash by itself. An aromatic pair is identified by its second pen.
    if order == BondOrder.AROMATIC and bond.display2 == BondDisplay.SOLID:
        return BondOrder.SINGLE
    if order == BondOrder.TWO_AND_HALF:
        return BondOrder.DOUBLE
    if order == BondOrder.HALF:
        return BondOrder.SINGLE
    return order


def bond_display(bond: Bond) -> BondDisplay:
    """ChemDraw draws the directed arrow in preference to a competing wedge."""
    display = bond.display
    if bond.order == BondOrder.DATIVE and display in (
        BondDisplay.WEDGE_BEGIN,
        BondDisplay.WEDGE_END,
        BondDisplay.WEDGED_HASH_BEGIN,
        BondDisplay.WEDGED_HASH_END,
        BondDisplay.HOLLOW_WEDGE_BEGIN,
        BondDisplay.HOLLOW_WEDGE_END,
        BondDisplay.WAVY_WEDGE_BEGIN,
        BondDisplay.WAVY_WEDGE_END,
    ):
        return BondDisplay.SOLID
    return display


def enclosing(item: CDXMLElement) -> Scope | None:
    """A cell or private definition starts another sheet, even inside a group."""
    if isinstance(item, Page) or (
        isinstance(item, (Group, Fragment)) and isinstance(item.parent, Node)
    ):
        return None
    parent = item.parent
    while parent is not None and not isinstance(parent, Scope):
        parent = parent.parent
    return parent


def containers(item: CDXMLElement) -> Iterator[Scope]:
    current = item if isinstance(item, Scope) else enclosing(item)
    while current is not None:
        yield current
        current = enclosing(current)


def sheet(item: CDXMLElement) -> Scope | None:
    """A table cell is a sheet. Each abbreviation has its own private coordinates."""
    root: Scope | None = None
    current: CDXMLElement | None = item
    while current is not None:
        if isinstance(current, Page):
            return current
        if isinstance(current, (Fragment, Group)):
            root = current
            if isinstance(current.parent, Node):
                break
        current = current.parent
    return root


def above_crossing(source: Bond, target: Bond) -> bool:
    """A CrossingBonds reference only clears a stroke strictly above its source."""
    return (target.z or 0) > (source.z or 0)


def replacement_on_sheet(target: CDXMLElement, scope: Scope | None) -> TypeGuard[Representable]:
    """A replacement must be a drawable member of the original object's sheet."""
    return (
        isinstance(target, Representable)
        and sheet(target) is scope
        and isinstance(target.parent, Scope)
    )


def visible(
    item: Representable | ObjectTag, *, page: Scope | None = None, style: DrawingStyle | None = None
) -> bool:
    """Ignore a replacement when it is hidden or belongs to another page."""
    if not isinstance(item, EmbeddedObject) and not item.visible:
        return False
    if isinstance(item, ObjectTag) or item.superseded_by is None:
        return True
    scope = page if page is not None else sheet(item)
    current: Representable = item
    seen: set[Representable] = {item}
    while (replacement := current.superseded_by) is not None:
        if not replacement_on_sheet(replacement, scope):
            break
        if not isinstance(replacement, EmbeddedObject) and not replacement.visible:
            break
        if replacement in seen:
            if style:
                style.issue(item, "cyclic SupersededBy reference")
            return True
        seen.add(replacement)
        current = replacement
    return current is item


def charge_hosts(graphic: Graphic) -> Iterator[Node]:
    """Visit the atoms controlling this symbol in the source's representation order."""
    for mark in graphic.representations:
        try:
            if mark.attribute_id != "Charge":
                continue
            node = mark.object_reference
        except (CodecError, ReferenceResolutionError):
            continue
        if isinstance(node, Node) and sheet(graphic) is sheet(node):
            yield node


def _symbols(node: Node, attribute: str) -> Iterator[Graphic]:
    for reference in node.document.references_to(node):
        mark = reference.source
        if isinstance(mark, Represent) and mark.attribute_id == attribute:
            graphic = mark.parent
            if isinstance(graphic, Graphic) and sheet(graphic) is sheet(node):
                yield graphic


def charge_graphics(node: Node) -> Iterator[Graphic]:
    """The explicit charge representation and its attachment use the same edge."""
    return _symbols(node, "Charge")


def label_doublet(node: Node) -> bool:
    """Show an unpaired electron only when no graphic already draws it."""
    return node.radical is Radical.DOUBLET and not any(
        visible(mark) for mark in _symbols(node, "Radical")
    )


def label_charge(node: Node) -> int:
    """A visible charge graphic on this sheet supplies its own mark."""
    charge = node.charge
    if charge and any(visible(graphic) for graphic in charge_graphics(node)):
        return 0
    return charge


def attached_texts(
    item: Drawable | Fragment | ObjectTag, *, style: DrawingStyle | None = None
) -> Iterator[Text]:
    """Captions drawn separately from the primary symbol or atom label."""
    if isinstance(item, (Graphic, Fragment, ObjectTag)):
        yield from item.texts
    if isinstance(item, (ObjectTag, GEPPlate)):
        return
    for tag in item.object_tags:
        if style:
            with style.reading(tag):
                if visible(tag, style=style):
                    yield from tag.texts
        elif visible(tag):
            yield from tag.texts
