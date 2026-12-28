"""Compile one bidirectional definition per logical component into dispatch indexes.

Each declaration owns recognition, creation, motion and the rules invalidated by
each logical input. The session does not need to know which native fields move.
Nested handles belong to a parent codec and use the same control update path.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import IntEnum
from functools import singledispatch, wraps
from types import MappingProxyType
from typing import Generic, TypeAlias, TypeVar, cast

from cdxml_om._generated.models import Fragment
from cdxml_om._generated.models import Page as Sheet
from cdxml_om.core.errors import CodecError, ReferenceResolutionError
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.operations.pens import PenTarget

from ..changes import Control
from ..coordinates import Placed, Space, Units
from ..drawing import Item, Page, Surface
from ..structure import Molecule
from .context import Container, Delta, MemberContainer, Projection
from .dependencies import AXES, MARKERS, SELF, Ports, ports
from .program import Handler, Owned, Rule, Update
from .program import Motion as Motion
from .program import derive as derive
from .program import on as on

S = TypeVar("S", bound=Space)
N = TypeVar("N", bound=CDXMLElement)
P = TypeVar("P", bound=Space)
Builder: TypeAlias = Callable[[S, Projection, Container], None]
Reader: TypeAlias = Callable[[N, Projection, P], Item | None]
Drivers: TypeAlias = Callable[[S, Projection], tuple[CDXMLElement, ...]]
Followers: TypeAlias = Callable[[S], tuple[Space, ...]]
Pens: TypeAlias = Callable[[S, Projection], Iterable[PenTarget]]


@dataclass(frozen=True, slots=True)
class Anchor(Generic[S]):
    """Keep a frame's authored axes before motion changes its inferred origin."""

    preserve: Callable[[S, Projection], None]
    reads: Ports = AXES.reads

    def __call__(self, item: S, ctx: Projection) -> None:
        with ctx.projecting(MARKERS, item=item, reads=self.reads):
            self.preserve(item, ctx)


class Priority(IntEnum):
    """Try unambiguous roles before inferred composites, ordinary native types last."""

    ROLE = 1
    COMPOSITE = 2
    SHAPE = 3
    FALLBACK = 4


@dataclass(frozen=True, slots=True)
class Source:
    native: type[CDXMLElement]
    read: Reader[CDXMLElement, Space]
    priority: Priority


def reads(native: type[N], read: Reader[N, P], *, priority: Priority = Priority.SHAPE) -> Source:
    # The registration key narrows the native type before the callback is invoked.
    return Source(native, cast(Reader[CDXMLElement, Space], read), priority)


@dataclass(frozen=True, slots=True)
class Header:
    """The page root uses document resources instead of a containing surface."""

    create: Callable[[Projection, Page, bool], None]
    read: Callable[[Sheet, Projection, Units], Page]


@dataclass(frozen=True, slots=True)
class Adapter(Generic[S]):
    """A surface item, a parent-owned handle or the root of a drawing."""

    kind: type[S]
    update: Update[S]
    create: Builder[S] | None
    create_reads: Ports
    sources: tuple[Source, ...]
    drivers: Drivers[S] | None
    driver_reads: Ports
    followers: Followers[S] | None
    pens: Pens[S] | None
    pen_reads: Ports
    owner: type[Space] | None
    primary: tuple[type[CDXMLElement], ...]
    frame: Handler[S] | None
    header: Header | None
    anchor: Anchor[S] | None

    @property
    def values(self) -> tuple[tuple[type[object], Control], ...]:
        return tuple((value.kind, value.control) for value in self.update.owned)


@singledispatch
def place(item: object, ctx: Projection, parent: MemberContainer) -> None:
    raise TypeError(f"no standalone OM adapter for {type(item).__name__}")


def place_members(item: Molecule, ctx: Projection, graph: Fragment) -> None:
    """Non-chemical children share the molecule's frame and the ordinary component codec."""
    for member in item.members:
        place(member, ctx, graph)


@singledispatch
def revise(item: Space, ctx: Projection, delta: Delta) -> None:
    raise TypeError(f"no update adapter for {type(item).__name__}")


@singledispatch
def drivers(item: Space, ctx: Projection) -> tuple[CDXMLElement, ...]:
    return (ctx.objects[item],)


@singledispatch
def followers(item: Space) -> tuple[Space, ...]:
    return ()


@singledispatch
def recover(native: CDXMLElement, ctx: Projection, parent: Surface | Molecule) -> Item | None:
    return None


_definitions: dict[type[Space], Adapter[Space]] = {}
definitions = MappingProxyType(_definitions)
_readers: dict[type[CDXMLElement], list[tuple[type[Space], Source]]] = {}


def _read(native: CDXMLElement, ctx: Projection, parent: Surface | Molecule) -> Item | None:
    candidates = next(_readers[base] for base in type(native).__mro__ if base in _readers)
    for kind, source in candidates:
        start = ctx.stage
        try:
            item = source.read(native, ctx, parent)
        except (CodecError, ReferenceResolutionError):
            # Unreadable values remain in the OM. A less specific representation
            # can still recover useful geometry or retain the original container.
            item = None
        if item is None:
            if ctx.stage != start:
                raise TypeError("a declined reader left a partial binding")
            continue
        if not isinstance(item, kind):
            raise TypeError(f"{source.read.__name__} must recover {kind.__name__}")
        if ctx.logical.get(native) is not item or item not in ctx.objects:
            raise TypeError(f"{kind.__name__} reader did not bind its source")
        return item
    return None


def _builder(create: Builder[S], sources: tuple[Source, ...], inputs: Ports = SELF) -> Builder[S]:
    """Delegate a new member to its own typed factory, outside the parent's write set."""
    roots = ports(members=tuple(source.native for source in sources)).members

    @wraps(create)
    def build(item: S, ctx: Projection, parent: Container) -> None:
        with ctx.projecting(None, item=item, parent=parent, roots=roots, reads=inputs):
            create(item, ctx, parent)
            if item not in ctx.objects:
                raise TypeError(f"{type(item).__name__} factory did not bind its primary target")

    return build


def define(
    kind: type[S],
    *rules: Rule[S],
    create: Builder[S] | None = None,
    create_reads: Ports = SELF,
    sources: tuple[Source, ...] = (),
    moves: Drivers[S] | None = None,
    driver_reads: Ports = SELF,
    follows: Followers[S] | None = None,
    pens: Pens[S] | None = None,
    pen_reads: Ports = SELF,
    owner: type[Space] | None = None,
    values: tuple[Owned[S], ...] = (),
    primary: tuple[type[CDXMLElement], ...] = (),
    frame: Handler[S] | None = None,
    header: Header | None = None,
    anchor: Anchor[S] | None = None,
) -> Adapter[S]:
    """Declare both directions together, including the inputs of owned values."""
    if kind in _definitions:
        raise TypeError(f"duplicate adapter for {kind.__name__}")
    if (header is not None) != (kind is Page):
        raise TypeError("only the page adapter owns the sheet header")
    if owner is not None and (create is not None or sources):
        raise TypeError("a parent-owned component is created and recovered by its owner")
    if (create is None) != (not sources):
        raise TypeError("a standalone component must declare both directions")
    if create is None and owner is None and kind is not Page:
        raise TypeError("a nested component must declare its owner")
    if create is None and create_reads != SELF:
        raise TypeError("extra construction inputs require a builder")
    if (moves is None and driver_reads != SELF) or (pens is None and pen_reads != SELF):
        raise TypeError("extra motion inputs require a selector")
    controls = {key for rule in rules for key in rule.inputs}
    if issubclass(kind, Placed):
        controls.add(Control.POSE)
    if frame is not None:
        if not issubclass(kind, Placed):
            raise TypeError("a frame requires a placed component")
        keys = (Control.POSE, Control.ATTACH) if Control.ATTACH in controls else (Control.POSE,)
        rules = (on(frame, *keys, depends=AXES), *rules)
    for value in values:
        if not any(
            value.control in rule.inputs and rule.dependencies.reads.includes(value.reads)
            for rule in rules
        ):
            raise TypeError("an owned value needs a controlling update rule with its inputs")
    create_reads |= SELF
    identities = primary or tuple(s.native for s in sources)
    if not identities:
        raise TypeError("a binding must declare its primary OM type")
    # Validate every source before publishing any part of this definition.
    seen: set[tuple[type[CDXMLElement], Priority]] = set()
    for source in sources:
        key = (source.native, source.priority)
        if key in seen or any(
            other.priority == source.priority for _, other in _readers.get(source.native, ())
        ):
            raise TypeError(f"ambiguous recovery priority for {source.native.__name__}")
        seen.add(key)
    update = Update[S].compile(controls, rules, values)
    if create is not None:
        create = _builder(create, sources, create_reads)
    adapter = Adapter(
        kind=kind,
        update=update,
        create=create,
        create_reads=create_reads,
        sources=sources,
        drivers=moves,
        driver_reads=driver_reads,
        followers=follows,
        pens=pens,
        pen_reads=pen_reads,
        owner=owner,
        primary=identities,
        frame=frame,
        header=header,
        anchor=anchor,
    )
    _definitions[kind] = cast(Adapter[Space], adapter)
    revise.register(kind, update)
    if create is not None:
        place.register(kind, create)
    if moves is not None:
        drivers.register(kind, moves)
    if follows is not None:
        followers.register(kind, follows)
    for source in sources:
        candidates = _readers.setdefault(source.native, [])
        candidates.append((kind, source))
        candidates.sort(key=lambda pair: pair[1].priority)
        recover.register(source.native, _read)
    return adapter


def page_header() -> Header:
    header = definitions[Page].header
    assert header is not None
    return header


def initial_fields(item: Space, ctx: Projection) -> dict[str, object]:
    return definitions[type(item)].update.initial(item, ctx)


def accept_bindings(ctx: Projection, *, imported: bool = False) -> None:
    """Check each primary binding once, before committing its transaction."""
    initial = Delta(initial=True)
    relative: set[Space] = set()
    for item in ctx.additions:
        spec = definitions[type(item)]
        if not isinstance(ctx.objects[item], spec.primary):
            raise TypeError(f"invalid native binding for {spec.kind.__name__}")
        if spec.owner is not None and not isinstance(item.parent, spec.owner):
            raise TypeError(f"{spec.kind.__name__} must belong to a {spec.owner.__name__}")
        spec.update.verify(item, ctx)
        if imported:
            try:
                if spec.update.needs_gesture(item, ctx):
                    relative.add(item)
            except (CodecError, ReferenceResolutionError):
                relative.add(item)
        elif spec.frame is not None:
            with ctx.projecting(MARKERS, item=item, reads=AXES.reads):
                spec.frame(item, ctx, initial)
    if imported:
        ctx.relative_only = frozenset(relative)
        ctx.decorated = frozenset(
            row.driver
            for page in ctx.frames
            if isinstance(page, Page)
            for row in page.decorations
            if isinstance(row.driver, Space)
        )
