"""Rebuild memberships and resolve forward references on an existing sheet."""

from __future__ import annotations

from types import MappingProxyType

from cdxml_om._generated.models import Bond as NativeBond
from cdxml_om._generated.models import Curve, Fragment, Graphic, Group, Text
from cdxml_om.core.document import CDXMLDocument
from cdxml_om.core.errors import CodecError
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.visibility import Representable, sheet, visible

from ..appearance import Presentation, Setting
from ..bounds import EdgeMargins, ReservedFrame
from ..coordinates import Space, Units
from ..drawing import Component, Item, Page, Surface
from ..drawing import Group as Collection
from ..structure import Condensed, Molecule
from ..style import RGB
from . import bounds, page_links
from .appearance import component_settings, read_defaults
from .context import Container, Projection
from .dependencies import Relation, ports
from .equilibrium import member_layers
from .graph.links import restore_connection
from .graph.topology import restore_references
from .illustrations import restore as restore_parts
from .protocol import page_header, recover
from .readers import optional
from .roles import Hint, hint
from .stylesheet import read_style
from .text import attach


def _hidden(native: Representable, aliases: dict[CDXMLElement, CDXMLElement]) -> bool:
    if optional(lambda: visible(native)) is not False:
        return False
    other = optional(lambda: native.superseded_by)
    if other is not None and sheet(other) is sheet(native):
        aliases[native] = other
    return True


def _contents(
    ctx: Projection,
    target: Surface,
    parent: Container,
    aliases: dict[CDXMLElement, CDXMLElement],
    links: list[tuple[Surface | Molecule, NativeBond]],
) -> None:
    parts: list[Item | Text] = []
    for native in parent.iter_children():
        # A group can own a bond whose endpoints live in separate fragments.
        # Hidden and replaced bonds still need both endpoints when rebuilt.
        if isinstance(native, NativeBond):
            links.append((target, native))
        elif isinstance(native, Representable) and _hidden(native, aliases):
            continue
        elif isinstance(native, Text) and hint(native, Hint.LEVEL):
            parts.append(native)
        elif part := recover(native, ctx, target):
            parts.append(part)
            if isinstance(part, Collection) and isinstance(native, Group):
                _contents(ctx, part, native, aliases, links)
            elif isinstance(part, Molecule) and isinstance(native, Fragment):
                _members(ctx, part, native, aliases, links)

    # Resolve forward references after binding the profile, preserving the
    # sibling order of captions that turn out to be independent.
    for entry in parts:
        if isinstance(entry, Text):
            if not attach(ctx, target, entry) and (free := recover(entry, ctx, target)):
                target.add(free)
        else:
            target.add(entry)


def _members(
    ctx: Projection,
    target: Molecule,
    graph: Fragment,
    aliases: dict[CDXMLElement, CDXMLElement],
    links: list[tuple[Surface | Molecule, NativeBond]],
) -> None:
    """Read the non-atom members after the entire fragment graph is bound."""
    for native in graph.iter_children():
        if native in ctx.logical:
            continue
        if isinstance(native, NativeBond):
            links.append((target, native))
        elif isinstance(native, (Graphic, Text, Curve)) and not _hidden(native, aliases):
            if member := recover(native, ctx, target):
                target.retain_member(member)
    for atom in target.atoms:
        if isinstance(atom, Condensed):
            _members(ctx, atom.contents, ctx.native(atom.contents, Fragment), aliases, links)


def _resolve_aliases(ctx: Projection, aliases: dict[CDXMLElement, CDXMLElement]) -> None:
    """A replacement can belong to a different group later on the same sheet."""
    while aliases:
        native, other = aliases.popitem()
        chain = [native]
        while other in aliases:
            chain.append(other)
            other = aliases.pop(other)
        if other in ctx.logical:
            ctx.alias(ctx.logical[other], *chain)


def _swatches(doc: CDXMLDocument) -> dict[RGB, tuple[float, float, float]]:
    """Keep original channel precision for unambiguous logical colours.

    Two values that quantize to the same RGB can produce different native
    gradients. Do not guess between them when rebuilding a fresh palette.
    """
    values: dict[RGB, tuple[float, float, float]] = {}
    ambiguous: set[RGB] = set()
    for row in doc.colors:
        try:
            precise = row.r, row.g, row.b
        except CodecError:
            continue
        if not all(0 <= c <= 1 for c in precise):
            continue
        key = RGB(*(round(c * 255) for c in precise))
        if values.setdefault(key, precise) != precise:
            ambiguous.add(key)
    return {key: value for key, value in values.items() if key not in ambiguous}


def template_units(doc: CDXMLDocument, initial: Units) -> Units:
    """Read drawing defaults only. Leave pages, object keys and crop behind."""
    with doc.__cdxml_operation__():
        width, defaults = read_defaults(doc)
        sheet = read_style(type(initial.stylesheet), width, defaults)
        settings = Presentation(
            defaults=defaults,
            swatches=MappingProxyType(_swatches(doc)),
            paper=True,
            crop=None,
            grids=(),
            settings=MappingProxyType({}),
            layers=MappingProxyType({}),
            layer_offset=0,
            frames=MappingProxyType({}),
            linked_pages=MappingProxyType({}),
        )
        return Units.from_source(initial, sheet, lambda _: settings)


def __cdxml_open_owned__(
    doc: CDXMLDocument, initial: Units
) -> tuple[Projection, list[Page], Units]:
    """Consume the canvas's private copy or freshly parsed document exactly once."""
    ctx = Projection(doc, recovering=True)
    # Readers can establish logical identities and attachment tables. The source
    # fields, child collections and pending marker queue must stay untouched.
    with ctx.projecting(ports(Relation.MEMBERS, Relation.LABELS)):
        width, defaults = read_defaults(doc)
        pages: list[Page] = []
        sheet = read_style(type(initial.stylesheet), width, defaults)
        units = Units.from_source(initial, sheet, lambda u: _recover(ctx, u, pages, defaults))
    return ctx, pages, units


def _recover(
    ctx: Projection, units: Units, pages: list[Page], defaults: tuple[Setting, ...]
) -> Presentation:
    doc = ctx.doc

    def z(item: CDXMLElement) -> int:
        return optional(lambda: getattr(item, "z", 0)) or 0

    originals = doc.find(CDXMLElement)
    highest = max(map(z, originals), default=0)
    # Assign only relative ranks. The native Z value and equal-Z sibling order
    # stay in the source. Reparenting a caption must not bring it to the front.
    labels = sorted((item for item in originals if isinstance(item, Text)), key=z)
    ctx.caption_order.update((label, i - len(labels)) for i, label in enumerate(labels))
    aliases: dict[CDXMLElement, CDXMLElement] = {}
    for native in doc.pages:
        page = page_header().read(native, ctx, units)
        if ctx.objects.get(page) is not native:
            raise TypeError("page reader did not bind its source")
        links: list[tuple[Surface | Molecule, NativeBond]] = []
        _contents(ctx, page, native, aliases, links)
        for target, bond in links:
            restore_connection(ctx, target, bond)
        pages.append(page)
    restore_references(ctx, pages)
    _resolve_aliases(ctx, aliases)
    grids = restore_parts(ctx, pages)
    frames: dict[Space, EdgeMargins | ReservedFrame] = {}
    for page in pages:
        bounds.capture(ctx, page, frames)
    ctx.above(highest, units.__cdxml_changes__.last_layer)
    paper, crop = bounds.capture_crop(ctx)
    layers = member_layers(ctx)
    settings: dict[Space, tuple[Setting, ...]] = {}
    for item, obj in ctx.objects.items():
        if isinstance(item, Space) and not isinstance(item, Component):
            if options := component_settings(obj):
                settings[item] = options
        if hasattr(type(obj), "z"):
            layers[item] = z(obj)
    ctx.caption_order.clear()
    return Presentation(
        defaults=defaults,
        swatches=MappingProxyType(_swatches(doc)),
        paper=paper,
        crop=crop,
        grids=grids,
        settings=MappingProxyType(settings),
        layers=MappingProxyType(layers),
        layer_offset=max(0, highest) - units.__cdxml_changes__.last_layer,
        frames=MappingProxyType(frames),
        linked_pages=MappingProxyType(page_links.capture(ctx, pages)),
    )
