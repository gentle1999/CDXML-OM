"""Identity, physical coordinates and shared resources of a retained projection."""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterable, Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import NamedTuple, Protocol, TypeAlias, TypeVar, cast, overload

from cdxml_om._generated.enums import Justification
from cdxml_om._generated.models import (
    Arrow,
    Fragment,
    Graphic,
    Group,
    Node,
    ObjectTag,
    Page,
    Text,
    TextRun,
)
from cdxml_om._generated.models import Bond as NativeBond
from cdxml_om.core.document import CDXMLDocument
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.handles import LiveHandle, restore_writer
from cdxml_om.core.models import CDXMLElement, CheckedIterator
from cdxml_om.core.resources import BuiltinColor
from cdxml_om.geometry.coordinates.bindings import Binding
from cdxml_om.geometry.coordinates.state import Control as NativeControl
from cdxml_om.geometry.operations.context import FollowerTarget, RetainedRuns
from cdxml_om.geometry.operations.gestures import Motion, MotionBatch
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.style import foreground_index
from cdxml_om.geometry.visibility import sheet

from ..controls import Control
from ..coordinates import Point, Space, Unit, Units
from ..drawing import EnergyProfile, EquilibriumArrow, Level, Route
from ..parts import Address, Decoration, Member, PartKey, Target
from ..solve import Delta as Delta
from ..solve import Displacement
from ..structure import Atom, Bond, Molecule
from ..style import RGB, Align, TextFlow
from .appearance import apply_defaults, configure, palette
from .dependencies import FONT_LOOKUP, NONE, RESOURCES, Ports, Relation
from .roles import Relations
from .targets import Bindings, Sources, Targets

Container: TypeAlias = Page | Group
MemberContainer: TypeAlias = Container | Fragment
Handle: TypeAlias = Space | Bond
_Rows: TypeAlias = dict[CDXMLElement, tuple[frozenset[str], Mapping[str, object]]]
T = TypeVar("T", bound=CDXMLElement)


@dataclass(slots=True)
class _Fields:
    motion: MotionBatch | None = None
    rows: _Rows = field(default_factory=_Rows)
    parts: list[tuple[NativeControl, ...]] = field(default_factory=list[tuple[NativeControl, ...]])
    followers: list[tuple[CDXMLElement, FollowerTarget]] = field(
        default_factory=list[tuple[CDXMLElement, FollowerTarget]]
    )


@dataclass(slots=True)
class _Stage:
    groups: dict[tuple[Space, Space | None], _Fields] = field(
        default_factory=dict[tuple[Space, Space | None], _Fields]
    )
    after: list[Callable[[], None]] = field(default_factory=list[Callable[[], None]])


POINT_DIGITS = 12


def points(value: float) -> float:
    """Use one point precision for new positions and incremental displacements."""
    # Never collapse a real sub-grid coordinate into a coincident handle.
    return round(value, POINT_DIGITS) or value


def point_motion(
    move: Displacement,
    start: Point,
    end: Point,
    targets: tuple[CDXMLElement, ...] = (),
) -> Motion:
    """One rounding grid for both live gestures and their first-write anchors."""
    return Motion(
        targets,
        Vec(*start) if move.turn or move.factor != 1 else Vec(0, 0),
        Vec(points(end[0] - start[0]), points(end[1] - start[1])),
        degrees=move.turn,
        factor=move.factor,
        include_external_vertices=False,
        point_digits=POINT_DIGITS,
    )


def pt(cm: float, *, precise: bool = False) -> float:
    value = Unit.CM.convert(cm, Unit.PT)
    return value if precise else points(value)


def xy(cm: Point, *, precise: bool = False) -> Point:
    return pt(cm[0], precise=precise), pt(cm[1], precise=precise)


def xyz(point: Point) -> tuple[float, float, float]:
    return point[0], point[1], 0.0


class Rail(NamedTuple):
    start: Node
    middle: Node
    end: Node


class _Layered(Protocol):
    z: int | None


class _AppendOnly(Protocol):
    def __len__(self) -> int: ...
    def popitem(self) -> object: ...


class _Captions(LiveHandle, Sequence[Text]):
    """A live read-only stack. Even a retained view uses the active component's contract."""

    __slots__ = ("_read",)

    def __init__(self, read: Callable[[], list[Text]]) -> None:
        self._read = read

    def _check(self) -> None:
        self._read()

    def __iter__(self) -> Iterator[Text]:
        return CheckedIterator(iter(self._read()), self._check)

    def __reversed__(self) -> Iterator[Text]:
        return CheckedIterator(reversed(self._read()), self._check)

    def __len__(self) -> int:
        return len(self._read())

    @overload
    def __getitem__(self, index: int) -> Text: ...

    @overload
    def __getitem__(self, index: slice) -> list[Text]: ...

    def __getitem__(self, index: int | slice) -> Text | list[Text]:
        return self._read()[index]


CaptionAlignment: TypeAlias = tuple[Align | None, TextFlow | None]


class Projection(LiveHandle):
    """A stable correspondence between live logical handles and one private OM."""

    def __init__(self, doc: CDXMLDocument, *, recovering: bool = False) -> None:
        doc.__cdxml_canvas_projection__()
        self.doc = doc
        self._recovering = recovering
        self.relative_only: frozenset[Space] = frozenset()
        self.restored: Mapping[Space, frozenset[str]] = {}
        self.ink_origin: Callable[[Space, CDXMLElement, int | None], int | None] | None = None
        self.caption_origin: (
            Callable[[Text, CaptionAlignment], tuple[CaptionAlignment, Justification | None]] | None
        ) = None
        self.inherited_face: Callable[[TextRun], bool] | None = None
        self.turn_origin: (
            Callable[
                [Space, tuple[Binding, ...], frozenset[Control] | None, frozenset[str]],
                tuple[NativeControl, ...],
            ]
            | None
        ) = None
        self.decorated: frozenset[Space] = frozenset()
        self.relations = Relations(self._require_marker)
        self._sources: Sources | None = None
        self._fields: _Stage | None = None
        self._objects: dict[Handle, CDXMLElement] = {}
        self._logical: dict[CDXMLElement, Handle] = {}
        self._frames: dict[Space, BoundingBox] = {}
        self._members: dict[Target, CDXMLElement] = {}
        self._targets: dict[CDXMLElement, Target] = {}
        self._rails: dict[Level, Rail] = {}
        self._inferred_starts: dict[EnergyProfile, list[Level]] = {}
        self._halves: dict[Level, tuple[NativeBond, NativeBond]] = {}
        self._routes: dict[Route, tuple[NativeBond, ...]] = {}
        self._captions: dict[EquilibriumArrow, list[Text]] = {}
        self._moved: dict[Fragment, set[Node]] = {}
        self._active_cleanup: set[Molecule] = set()

        def current() -> Sources | None:
            return self._sources

        self.objects: Mapping[Handle, CDXMLElement] = Bindings(
            current, self._objects, Sources.require
        )
        self.logical: Mapping[CDXMLElement, Handle] = Bindings(
            current, self._logical, Sources.require_native
        )
        self.frames = Bindings(current, self._frames, Sources.require)
        self.rails = Bindings(current, self._rails, lambda s, key: s.require(key, Relation.RAILS))
        self.halves = Bindings(current, self._halves, lambda s, key: s.require(key, Relation.RAILS))
        self.routes = Bindings(
            current, self._routes, lambda s, key: s.require(key.levels[0].profile, Relation.LINKS)
        )
        self._views: dict[EquilibriumArrow, _Captions] = {}
        self.captions = Bindings(
            current, self._views, lambda s, key: s.require(key, Relation.LABELS)
        )
        self.moved = Bindings(current, self._moved)
        # Built once on import. The targets are identities, never solved positions.
        self.body_tags = Bindings[Space, dict[ObjectTag, Decoration]](current, {})
        self.sector_tags = Bindings[Space, dict[ObjectTag, Decoration]](current, {})
        self._colors: dict[RGB, int] = {
            RGB(0, 0, 0): BuiltinColor.BLACK.index,
            RGB(255, 255, 255): BuiltinColor.WHITE.index,
        }
        self._swatches: Mapping[RGB, tuple[float, float, float]] = {}
        self._fonts: dict[str, int] = {}
        self._base = 0
        self._rule: Ports | None = None
        self._reads: Ports | None = None
        self._scope: Targets | None = None
        self.caption_order = Bindings[Text, int](current, {})
        self._tag_slots: dict[Space, dict[int, list[Decoration]]] = {}
        self._staged_tags: dict[PartKey, CDXMLElement] = {}
        self.staged_tags: Mapping[PartKey, CDXMLElement] = Bindings(current, self._staged_tags)
        self._staged: list[Space] = []
        self._pages: dict[Space, list[Space]] = {}
        self._caption_starts: dict[EquilibriumArrow, int] = {}
        self._retired: set[CDXMLElement] = set()
        self._publication: ExitStack | None = None

    def cleanup_transitions(self, switches: Mapping[Molecule, bool]) -> set[Atom]:
        """Invalidate a label only when its last active driver changes state."""
        self._require_unscoped()
        if self._publication is None:
            raise RuntimeError("a cleanup transition needs a projection batch")
        changed: set[Molecule] = set()
        current = self._active_cleanup
        for source, active in switches.items():
            if (source in current) == active:
                continue
            changed.add(source)
            if active:
                self._publication.callback(current.discard, source)
                current.add(source)
            else:
                self._publication.callback(current.add, source)
                current.discard(source)
        targets = {atom for source in changed for atom in source.relations.cleanup}
        return {
            atom
            for atom in targets
            if any((s in current) != (s in changed) for s in atom.cleanup_sources)
            != any(s in current for s in atom.cleanup_sources)
        }

    def _require_unscoped(self) -> None:
        if self._sources is not None:
            raise TypeError("undeclared projection input outside a component")

    @contextmanager
    def component_fields(
        self, motions: Mapping[tuple[Space, Space | None], MotionBatch] | None = None
    ) -> Generator[None, None, None]:
        """Collect independent targets only during one parent-first submission."""
        self._require_unscoped()
        with restore_writer(self, "_fields"):
            self._fields = _Stage(
                {key: _Fields(motion=batch) for key, batch in (motions or {}).items()}
            )
            yield
            self.flush_fields()

    def flush_fields(self) -> None:
        """Finish the current stage before a reader or a structural operation."""
        self._require_unscoped()
        if self._fields is not None and self._fields.groups:
            stage, self._fields = self._fields, _Stage()
            for group in stage.groups.values():
                if group.motion is not None and not (group.rows or group.parts or group.followers):
                    self.doc.__cdxml_project_motions__(group.motion)
                else:
                    self.doc.__cdxml_project_controls__(
                        group.rows, tuple(group.parts), tuple(group.followers), motion=group.motion
                    )
            for finish in stage.after:
                finish()

    def after_fields(self, action: Callable[[], None]) -> None:
        """Preserve action order, including palette allocation across independent groups."""
        self._require_unscoped()
        if self._fields is not None and self._fields.groups:
            self._fields.after.append(action)
        else:
            action()

    @property
    def collecting(self) -> bool:
        return self._fields is not None

    def _group(self, item: Space) -> _Fields:
        assert self._fields is not None
        # Components with a dependency on a prior output flush the stage
        # before reading. Different group depths can otherwise share one fit
        # of their enclosing frames, even for parts stored on the surface.
        key = item.sheet, item.definition
        groups = self._fields.groups
        if key not in groups:
            groups[key] = _Fields()
        return groups[key]

    def require_follower(self, item: Space, target: FollowerTarget) -> None:
        """Validate retained glyphs before leaving their component's write scope."""
        if self._scope is None or self._rule is None or self._scope.item is not item:
            raise TypeError("undeclared projection owner")
        for owner in target.owners:
            self._scope.require(owner)
        if isinstance(target.relabel, RetainedRuns):
            if target.relabel.owner is not self.objects[item]:
                raise TypeError("undeclared projection owner")
            if target.relabel.changes and TextRun.content.property_id not in self._rule.fields:
                raise TypeError("undeclared projection output")
            for run, _ in target.relabel.changes:
                self._scope.require(run)
        for param in target.parameters:
            self._scope.require(param.owner)
            if param.property_id not in self._rule.fields:
                raise TypeError("undeclared projection output")

    def stage_follower(self, item: Space, target: FollowerTarget) -> None:
        """A retained follower and its driver are measured in the same candidate."""
        self.require_follower(item, target)
        for group in target.parts:
            self.stage_parts(item, group)
        self._group(item).followers.append((self.objects[item], target))

    def stage_parts(self, item: Space, parts: tuple[NativeControl, ...]) -> bool:
        """Check ownership inside the rule. No anonymous parts enter a later solve."""
        if not parts or self._fields is None:
            return False
        if self._scope is None or self._rule is None or self._scope.item is not item:
            raise TypeError("undeclared projection owner")
        for part in parts:
            self._scope.require(part.owner)
            if part.property_id not in self._rule.fields:
                raise TypeError("undeclared projection output")
        self._group(item).parts.append(parts)
        return True

    def project_fields(
        self, item: Space, fields: frozenset[str], values: Mapping[str, object], *, local: bool
    ) -> None:
        self._require_unscoped()
        owner = self.objects[item]
        if not local or self._fields is None:
            self.doc.__cdxml_project_controls__({owner: (fields, values)})
            return
        rows = self._group(item).rows
        if owner in rows:
            raise ValueError("a component can have only one field target per stage")
        rows[owner] = fields, values

    def _require(self, *relations: Relation) -> None:
        if self._rule is not None and self._rule.relations.isdisjoint(relations):
            raise TypeError(f"undeclared projection relation {relations[0].name}")

    def require_inputs(self, required: Ports) -> None:
        """Check a shared operation at its call site, before reading a native input."""
        if self._reads is not None and not self._reads.includes(required):
            raise TypeError(f"undeclared projection input {required - self._reads}")

    def _require_marker(self, owner: CDXMLElement) -> None:
        self._require(Relation.MARKERS)
        if self._scope is not None:
            self._scope.require_marker(owner)

    @contextmanager
    def projecting(
        self,
        rule: Ports | None,
        *,
        item: Space | None = None,
        reads: Ports | None = None,
        parent: CDXMLElement | None = None,
        roots: frozenset[str] = frozenset(),
    ) -> Generator[None, None, None]:
        """A member delegates to its own creation contract. Claims never cross sessions."""
        if rule is None:
            self._require(Relation.MEMBERS)
            if (
                item is None
                or parent is None
                or not roots
                or reads is None
                or (self._scope is None and self._rule is not None)
            ):
                raise TypeError("undeclared projection factory")
            if self._scope is not None:
                self._scope.delegate(item, parent)
        elif parent is not None or roots:
            raise TypeError("only a projection factory can delegate to a parent")
        elif rule != NONE and (self._scope is not None or self._rule is not None):
            raise TypeError("undeclared projection delegation")
        elif self._reads is not None and (item is not None or reads is not None):
            if not (
                self._scope
                and self._scope.writes is None
                and item is self._scope.item
                and self._reads.includes(reads or NONE)
            ):
                raise TypeError("undeclared projection input delegation")
        # A read-only calculation inside distribute keeps the selected action's
        # input contract. A child factory owns its independent construction.
        if reads is None and rule == NONE:
            reads = self._reads
        paths = (reads or NONE).relations | (rule or NONE).relations
        scope = (
            Targets(self, self._logical, item, rule, paths, parent, roots)
            if item is not None
            else None
        )
        if scope and parent is not None and self._scope is None and scope.item not in self.objects:
            scope.delegate(scope.item, parent)
        previous = self._scope, self._rule, self._reads, self._sources
        try:
            self._scope, self._rule, self._reads = scope, rule, reads
            if reads is not None and item is not None:
                self._sources = Sources(self._logical, item, reads, scope if rule is None else None)
            with self.doc.__cdxml_projecting__(
                rule.fields if rule else None,
                rule.members if rule else None,
                scope,
                self._sources,
            ):
                yield
        finally:
            self._scope, self._rule, self._reads, self._sources = previous

    def retire_alias(self, native: CDXMLElement) -> None:
        """Drop a removed auxiliary object only after its OM transaction succeeds."""
        self._require(Relation.MEMBERS, Relation.LABELS)
        if self._scope is not None:
            self._scope.require(native)
        item = self.logical.get(native)
        if item is not None:
            if self.objects.get(item) is native:
                raise ValueError("a primary binding cannot be retired as an alias")
            self._retired.add(native)

    @property
    def additions(self) -> tuple[Space, ...]:
        """Only bindings awaiting acceptance, including recovered handles on open."""
        self._require_unscoped()
        return tuple(self._staged)

    @property
    def stage(self) -> int:
        """Bookmark the current run of additions in a multi-page transaction."""
        self._require_unscoped()
        return len(self._staged)

    def added_since(self, start: int) -> tuple[Space, ...]:
        self._require_unscoped()
        return tuple(self._staged[start:])

    def added_on(self, page: Space) -> tuple[Space, ...]:
        """Never revisit another sheet's additions while resolving this one."""
        self._require_unscoped()
        return tuple(self._pages.get(page, ()))

    def bind_captions(self, item: EquilibriumArrow, rows: Iterable[Text] = ()) -> None:
        self._require(Relation.LABELS)
        if item in self.captions:
            raise ValueError("captions are already bound")
        self._captions[item] = list(rows)
        self._views[item] = _Captions(lambda: self._read_stack(item))

    def append_caption(self, item: EquilibriumArrow, text: Text) -> None:
        self._require(Relation.LABELS)
        if self._scope is not None:
            self._scope.bind(item, self.objects[item], text)
        captions = self._captions[item]
        self._caption_starts.setdefault(item, len(captions))
        captions.append(text)

    def register_tag(self, owner: Space, slot: int, tag: Decoration) -> None:
        self._require(Relation.MEMBERS)
        if self._sources is not None:
            self._sources.require(owner, Relation.MEMBERS)
        self._tag_slots.setdefault(owner, {}).setdefault(slot, []).append(tag)

    def tag_slots(self, owner: Space) -> Mapping[int, tuple[Decoration, ...]] | None:
        if self._sources is not None:
            self._sources.require(owner, Relation.MEMBERS)
        if rows := self._tag_slots.get(owner):
            return MappingProxyType({slot: tuple(tags) for slot, tags in rows.items()})
        return None

    def stage_tag(self, key: PartKey, native: CDXMLElement) -> None:
        self._require(Relation.MEMBERS)
        if self._scope is not None:
            self._scope.require(native)
        self._staged_tags[key] = native

    def _clear_batch(self) -> None:
        self._tag_slots.clear()
        self._staged_tags.clear()
        self._staged.clear()
        self._pages.clear()
        self._retired.clear()
        # The publication may still need the previous offsets on a late abort.
        self._caption_starts = {}

    def publish(self, *, watch: bool = True) -> None:
        """Install the new observers while both journals can still roll back."""
        self._require_unscoped()
        if watch:
            for item in self._staged:
                item.units.__cdxml_changes__.watch(item)

    def open(self) -> None:
        """Finish recovering an unshared source without starting a native edit."""
        self._require_unscoped()
        if not self._recovering:
            raise RuntimeError("this projection already belongs to a session")
        self._recovering = False
        self.publish()
        self._clear_batch()

    @contextmanager
    def batch(
        self,
        *,
        validate: bool = False,
        watch: bool = True,
        transaction: ExitStack | None = None,
    ) -> Generator[ExitStack, None, None]:
        """Prepare the OM and bindings in the same journal as the next drawing."""
        if self._publication is not None:
            raise RuntimeError("cannot nest a projection batch")
        undo = transaction if transaction is not None else ExitStack()
        tables: tuple[_AppendOnly, ...] = (
            self._objects,
            self._members,
            self._targets,
            self.frames,
            self.rails,
            self.halves,
            self.routes,
            self.captions,
            self._captions,
            self._colors,
            self._fonts,
        )
        offsets = tuple(len(table) for table in tables)
        base = self._base
        captions = self._caption_starts

        def rollback() -> None:
            self._publication = None
            self._base = base
            for table, offset in zip(tables, offsets, strict=True):
                while len(table) > offset:
                    table.popitem()
            for item, start in captions.items():
                if item in self._captions:
                    del self._captions[item][start:]
            self.moved.clear()
            self.relations = Relations(self._require_marker)
            self._clear_batch()

        undo.callback(rollback)
        try:
            self._publication = undo
            with self.doc.__cdxml_recording__(undo), self.doc.__cdxml_batch__():
                yield undo
                self.relations.finish()
                if validate and (errors := self.doc.validate().errors):
                    raise ValueError(f"invalid drawing: {errors[0]}")
                if watch and self._staged:
                    self._staged[0].units.__cdxml_changes__.guard_watches(undo, self._staged)
                self.publish(watch=watch)
            # Aliases can disappear as well as appear. Keep the inverse for
            # each affected identity until the outer revision is visible.
            for native in self._retired:
                undo.callback(self._logical.__setitem__, native, self._logical[native])
                del self._logical[native]
            self._clear_batch()
            if transaction is None:
                undo.pop_all()
        except BaseException:
            undo.close()
            raise
        finally:
            self._publication = None

    def _identify(self, native: CDXMLElement, item: Handle) -> None:
        if native not in self._logical and self._publication is not None:
            self._publication.callback(self._logical.pop, native, None)
        self._logical[native] = item

    def defaults(self, units: Units) -> None:
        """Install initial document controls once per newly created projection."""
        self._require_unscoped()
        if presentation := units.presentation:
            self._swatches = presentation.swatches
            self._base = presentation.layer_offset
        apply_defaults(self, units)

    def bind(self, item: Handle, native: T) -> T:
        self._require(Relation.MEMBERS)
        if self._scope is not None:
            self._scope.bind(item, native)
        if item in self.objects or native in self._logical:
            raise ValueError("a binding must have a unique logical and native owner")
        self._objects[item] = native
        self._identify(native, item)
        units = item.units if isinstance(item, Space) else item.start.units
        if (style := units.presentation) and item in style.layers:
            cast(_Layered, native).z = style.layers[item]
        if isinstance(item, Space):
            if style and (settings := style.settings.get(item)):
                configure(self, native, settings)
            self._staged.append(item)
            self._pages.setdefault(item.sheet, []).append(item)
        return native

    def alias(self, item: Handle, *natives: CDXMLElement) -> None:
        """Retain every physical part under the same logical owner."""
        self._require(Relation.MEMBERS, Relation.LABELS)
        if item not in self.objects or any(
            self._logical.get(part, item) is not item for part in natives
        ):
            raise ValueError("each native part requires one bound logical owner")
        if self._scope is not None:
            self._scope.bind(item, self.objects[item], *natives)
        for part in natives:
            self._identify(part, item)

    def bind_members(
        self, item: Handle, role: Member, *parts: CDXMLElement, start: int = 0
    ) -> None:
        """A chemical slot always addresses the actual member, even in another fragment."""
        if not parts:
            return
        self._require(Relation.MEMBERS)
        keys = tuple(Target(item, Address(role, i)) for i in range(start, start + len(parts)))
        if (
            len(set(parts)) != len(parts)
            or any(key in self._members for key in keys)
            or any(part in self._logical for part in parts)
        ):
            raise ValueError("each graph member needs its own address")
        self.alias(item, *parts)
        for key, part in zip(keys, parts, strict=True):
            self._members[key] = part
            self._targets[part] = key

    def _require_address(self, target: Target) -> None:
        if self._sources is None or target.address is None or isinstance(target.owner, PartKey):
            return
        role = target.address.role
        if role in (Member.RAIL, Member.HALF):
            relation = Relation.RAILS
        elif role is Member.SEGMENT:
            relation = Relation.LINKS
        else:
            relation = Relation.MEMBERS
        self._sources.require(target.owner, relation)

    def require_selection(self, native: CDXMLElement) -> None:
        """Check retained handles returned by a motion selector before leaving its scope."""
        owner = self.logical.get(native)
        if owner is None:
            raise TypeError("undeclared projection input for motion")
        if native is self._objects.get(owner):
            return
        if address := self._targets.get(native):
            self._require_address(address)
        elif isinstance(native, Text) and self._sources is not None:
            self._sources.require(owner, Relation.LABELS)
        else:
            raise TypeError("undeclared projection input for auxiliary motion target")

    def target(self, native: CDXMLElement) -> Target | None:
        if key := self._targets.get(native):
            self._require_address(key)
            return key
        owner = self.logical.get(native)
        return Target(owner) if owner is not None and self.objects.get(owner) is native else None

    def resolve(self, target: Target) -> CDXMLElement | None:
        if isinstance(target.owner, PartKey):
            return None
        if target.address is not None:
            self._require_address(target)
            return self._members.get(target)
        return self.objects.get(target.owner)

    def bind_halves(self, item: Level, start: NativeBond, end: NativeBond) -> None:
        self._require(Relation.MEMBERS)
        if item in self._halves or start is end or start in self._logical or end in self._logical:
            raise ValueError("a level needs two distinct unbound bonds")
        self.bind_members(item, Member.HALF, start, end)
        self._halves[item] = (start, end)

    def bind_route(self, route: Route, links: tuple[NativeBond, ...]) -> None:
        """Keep each segment's identity even when two paths coincide."""
        self._require(Relation.MEMBERS)
        if route in self._routes or not links or len(links) != len(route.levels) - 1:
            raise ValueError("a path must bind one bond per segment exactly once")
        if len(set(links)) != len(links) or any(link in self._logical for link in links):
            raise ValueError("a path cannot reuse an existing bond")
        self.bind_members(
            route.levels[0].profile, Member.SEGMENT, *links, start=route.first_segment
        )
        self._routes[route] = links

    def rail(self, item: Level, nodes: Rail, *, inferred_start: bool = False) -> None:
        self._require(Relation.MEMBERS)
        if inferred_start and self._publication is not None:
            raise ValueError("only an imported level may have an inferred start")
        if len(set(nodes)) != 3 or any(node in self._logical for node in nodes):
            raise ValueError("a level needs three distinct unbound nodes")
        self.bind(item, nodes.middle)
        self.bind_members(item, Member.RAIL, nodes.start, nodes.end)
        self._rails[item] = nodes
        if inferred_start:
            self._inferred_starts.setdefault(item.profile, []).append(item)

    def claim_inferred_starts(self, item: EnergyProfile) -> tuple[Node, ...]:
        """Claim inferred starts once, restoring them if this projection is undone."""
        self._require(Relation.MARKERS)
        levels = self._inferred_starts.get(item)
        if not levels:
            return ()
        if self._publication is None:
            raise RuntimeError("recording inferred level starts requires a projection batch")
        starts = tuple(self.read_rail(level).start for level in levels)
        self._publication.callback(self._inferred_starts.__setitem__, item, levels)
        del self._inferred_starts[item]
        return starts

    def native(self, item: Handle, expected: type[T]) -> T:
        native = self.objects[item]
        if not isinstance(native, expected):
            raise TypeError(f"{type(item).__name__} requires a {expected.__name__}")
        return native

    def read_rail(self, item: Level) -> Rail:
        return self.rails[item]

    def read_route(self, route: Route) -> tuple[NativeBond, ...]:
        return self.routes[route]

    def read_halves(self, item: Level) -> tuple[NativeBond, NativeBond]:
        return self.halves[item]

    def _read_stack(self, item: EquilibriumArrow) -> list[Text]:
        if self._sources is not None:
            self._sources.require(item, Relation.LABELS)
        return self._captions[item]

    def read_captions(self, item: EquilibriumArrow) -> Sequence[Text]:
        return self.captions[item]

    def container(self, item: Space) -> Container:
        native = self.objects[item]
        if isinstance(native, (Group, Page)):
            return native
        if isinstance(item, Level) and item.profile.parent is not None:
            return self.container(item.profile.parent)
        raise TypeError(f"{type(item).__name__} is not a drawing surface")

    def zoom(self, item: Space) -> float:
        """A definition's internal lengths exclude the pose of the containing label."""
        if self._sources is not None:
            self._sources.require(item)
        base = item.definition.world.zoom if item.definition else 1.0
        return item.world.zoom / base

    def angle(self, item: Space) -> float:
        """Orientation in the same page or local definition plane as point()."""
        if self._sources is not None:
            self._sources.require(item)
        base = item.definition.world.angle if item.definition else 0.0
        return item.world.angle - base

    def point(self, item: Space, cm: Point, *, precise: bool = False) -> Point:
        if self._sources is not None:
            self._sources.require_point(item)
        if item.definition:
            return xy(item.definition.world.inverse(cm), precise=precise)
        box = self._frames[item.sheet]
        x, y = xy(cm, precise=precise)
        return x + box.left, y + box.top

    def local(self, parent: Space, point: Point) -> Point:
        if self._sources is not None:
            self._sources.require(parent)
        if parent.definition:
            x, y = point
            local = Unit.PT.convert(x, Unit.CM), Unit.PT.convert(y, Unit.CM)
            absolute = parent.definition.world.apply(local)
            return parent.units.read(parent.world.inverse(absolute))
        frame = self._frames[parent.sheet]
        x, y = point
        cm = Unit.PT.convert(x - frame.left, Unit.CM), Unit.PT.convert(y - frame.top, Unit.CM)
        return parent.units.read(parent.world.inverse(cm))

    def contacts(self, atom: Atom) -> tuple[Bond, ...]:
        """Read the logical neighbourhood without consulting the materialized bond table."""
        if self._sources is not None:
            self._sources.require(atom, Relation.LINKS)
        return atom.molecule.visible_incident(atom)

    def track(self, *nodes: Node) -> None:
        self._require(Relation.LINKS)
        for node in nodes:
            if self._scope is not None:
                self._scope.require(node)
            if isinstance(parent := node.parent, Fragment):
                self._moved.setdefault(parent, set()).add(node)

    def atom_ink(self, node: Node) -> str:
        """An implicit element uses the document label colour before the sheet ink."""
        index = self.doc.root.label_color if node.color is None else None
        if index is None:
            return self.ink(node)
        return "#" + "".join(f"{v:02x}" for v in self.palette(index))

    def ink(self, source: Arrow | Graphic | Node | NativeBond | Text | TextRun) -> str:
        """Use the same sheet foreground as SVG when a colour is inherited."""
        index = source.color
        if index is None and isinstance(owner := sheet(source), Page):
            index = foreground_index(self.doc.root, owner)
        return "#" + "".join(f"{v:02x}" for v in self.palette(index or 0))

    def palette(self, index: int) -> RGB:
        """Decode an explicit resource index before retaining a logical colour."""
        return palette(self.doc, index)

    def retire_palette(self, undo: ExitStack) -> None:
        """Keep the color bindings in sync with a private table's lifetime."""
        self._require_unscoped()
        if len(self._colors) <= len(BuiltinColor) or not self.doc.__cdxml_retire_palette__():
            return
        while len(self._colors) > len(BuiltinColor):
            key = next(reversed(self._colors))
            undo.callback(self._colors.__setitem__, key, self._colors[key])
            del self._colors[key]

    def project_ink(
        self, item: Space, owner: Graphic | Arrow | NativeBond | Node, color: RGB
    ) -> int | None:
        """A withdrawn paint should inherit again, even if black has a palette ID."""
        if self.ink_origin is not None:
            prior = self.ink_origin(item, owner, owner.color)
            if Graphic.color.property_id in self.restored.get(item, ()):
                return prior
        return self.color(color)

    def color(self, color: RGB) -> int:
        self._require(Relation.RESOURCES)
        self.require_inputs(RESOURCES)
        if color not in self._colors:
            components = self._swatches.get(color)
            if components is None:
                components = color.red / 255, color.green / 255, color.blue / 255
            resource = self.doc.get_or_create_color(*components)
            self._colors[color] = self.doc.__cdxml_index__(resource)
        return self._colors[color]

    def font(self, name: str) -> int:
        self._require(Relation.RESOURCES)
        self.require_inputs(FONT_LOOKUP)
        if name not in self._fonts:
            self._fonts[name] = self.doc.__cdxml_index__(self.doc.get_or_create_font(name))
        return self._fonts[name]

    def above(self, highest_z: int, restored: int) -> None:
        # Recovery creates handles too. Those already own their native layers.
        self._require_unscoped()
        self._base = max(highest_z, 0) - restored

    def z(self, layer: int) -> int:
        """Map new drawing commands above the retained document's native layers."""
        return self._base + layer
