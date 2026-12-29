"""User-facing drawing objects. Coordinates passed to a container are local."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import islice, pairwise
from math import atan2, degrees, hypot
from typing import TYPE_CHECKING, TypeAlias, TypeVar

from .appearance import Paper, Setting
from .bounds import EdgeMargins
from .changes import Change, Control, LinkedHandle, edit
from .chemistry import MoleculeSpec, ProfileStroke, RailSpec
from .cleanup import validate_cleanup
from .coordinates import (
    ORIGIN,
    Painted,
    Placed,
    Point,
    RelativeFrame,
    Space,
    Transform,
    Units,
    number,
    positive,
)
from .parts import Association, CrossingRows, Decoration, Illustration, Part
from .pens import DEFAULT_PEN, FLAT, PAIR_HEADS, ArrowStyle, BondPen, Depths
from .reactions import Reaction
from .shapes import AxisGuide, Rectangle, Shaft, Stroke, StrokeKind, StrokePen
from .structure import Atom, Bond, Condensed, Molecule
from .style import RGB, Colored, Content, Lettering, TextSize, rgb, runs

if TYPE_CHECKING:
    from .importers import ReactionDepiction

T = TypeVar("T", bound="Item")
H = TypeVar("H", bound=Space | Bond)


class Component(Placed):
    """An existing visual with native geometry but no more specific drawing tool."""

    def __init__(self, parent: Space, at: Point, kind: str) -> None:
        super().__init__(parent, at)
        self._kind = kind
        self._illustration: Illustration | None = None
        self._attachment: RelativeFrame | None = None
        self._authored_follow = False

    @edit
    def follow(self, driver: Space) -> None:
        """Follow one driver on this sheet while preserving the current page pose."""
        self._bind_driver(driver, authored=True)

    def __cdxml_restore_follow__(self, driver: Space, *, authored: bool) -> None:
        """Keep native charge relations separate from explicitly authored links."""
        self.units.__cdxml_require_import__()
        self._bind_driver(driver, authored=authored)

    def _bind_driver(self, driver: Space, *, authored: bool) -> None:
        self.check_active()
        driver.check_active()
        if self._attachment is not None:
            if self._attachment.driver is driver:
                return
            raise ValueError("this component already follows a different driver")
        if driver is self.parent:
            return
        if isinstance(self.parent, Atom):
            raise ValueError("an atom marker already follows its owning atom")
        if not isinstance(driver, Placed):
            raise ValueError("a component needs a movable driver")
        if isinstance(driver, Level):
            driver.profile.require_level(driver)
        current: Space | None = driver
        while current is not None:
            if current is self:
                raise ValueError("a component cannot follow itself or form a cycle")
            if isinstance(current, Component) and current._attachment is not None:
                current = current._attachment.driver
            else:
                current = current.parent
        common = Surface.common(driver, self)
        assert self.parent is not None
        offset = self.parent.world.relative_to(driver.world)
        if authored:
            self._record(Control.FOLLOW, None, driver)
        else:
            self.units.__cdxml_changes__.remember(self)
        self._attachment = RelativeFrame(self, driver, self.parent, offset)
        self._authored_follow = authored
        self.units.__cdxml_changes__.follow_branch(self._attachment, common)

    @property
    def authored_driver(self) -> Space | None:
        """The explicitly selected target of a persistent attachment."""
        return self._attachment.driver if self._attachment and self._authored_follow else None

    @property
    def depth(self) -> int:
        """A later attachment of the driver can change an entire branch's ordering."""
        if self._attachment is None:
            return self._depth
        return max(self._depth, self._attachment.driver.depth + 1)

    def placement(self, pose: Transform) -> Transform:
        return self._attachment.local.compose(pose) if self._attachment else pose

    def previous_placement(self, change: Change) -> Transform | None:
        if Control.OFFSET in change:
            # A charge can be stored outside the fragment. Its own gesture
            # and its atom's movement share this same previous offset.
            plane = change.before[Control.OFFSET]
            assert isinstance(plane, Transform)
            return plane.compose(change.pose or self._local)
        return super().previous_placement(change)

    def _set_pose(self, pose: Transform) -> None:
        if self._attachment:
            pose = pose.relative_to(self._attachment.local)
        super()._set_pose(pose)

    @property
    def illustration(self) -> Illustration | None:
        return self._illustration

    def restore_illustration(self, picture: Illustration) -> None:
        self.units.__cdxml_require_import__()
        if self._illustration is not None:
            raise ValueError("a component already owns its drawing")
        self._illustration = picture
        self.retain_frame()

    @property
    def kind(self) -> str:
        return self._kind


class Text(Painted):
    def __init__(
        self,
        parent: Space,
        at: Point,
        lettering: Lettering,
        *,
        layer: int | None = None,
        box_placement: bool = False,
    ) -> None:
        super().__init__(parent, at, layer=layer)
        self._lettering = lettering
        self._box_placement = box_placement

    @property
    def box_placement(self) -> bool:
        """The top-left corner of the frame supplies this caption's baseline."""
        return self._box_placement

    @property
    def lettering(self) -> Lettering:
        return self._lettering

    @lettering.setter
    @edit
    def lettering(self, style: Lettering) -> None:
        old = self._lettering
        if old.size_cm != style.size_cm and old.spans == style.spans:
            # As for .size, explicitly replacing only the base size applies
            # it to every character. An actual span replacement owns its ratios.
            style = style.uniform(style.size_cm)
        self._record(Control.CONTENT, old.style, style.style)
        # Replacing the runs can reset or restore their relative sizes without
        # changing the base size. Both belong to the same size control.
        self._record(Control.SIZE, old.size_input, style.size_input)
        self._lettering = style

    @property
    def value(self) -> str:
        return "".join(run.text for run in self._lettering.spans)

    @value.setter
    @edit
    def value(self, value: str) -> None:
        self.lettering = self.lettering.with_text(value)

    @edit
    def set_text(self, *content: Content) -> None:
        self.lettering = self.lettering.with_spans(runs(content))

    @property
    def size(self) -> float:
        return self._units.read_length(self.lettering.size_cm)

    @size.setter
    @edit
    def size(self, size: float) -> None:
        length = self._units.length(positive(size))
        old = self._lettering
        target = old.size_cm if self._same_length(old.size_cm, length) else length
        previous = old.size_input
        if target != old.size_cm:
            prior = self._original(Control.SIZE, previous)
            if self._units.read_length(prior.base_cm) == size:
                target = prior.base_cm
        self._record(Control.SIZE, previous, TextSize(target))
        if target != old.size_cm or previous.ratios:
            self._lettering = old.uniform(target)

    @property
    def sizes(self) -> tuple[float, ...]:
        """The local size of every logical span, in the canvas unit."""
        size = self.size
        return tuple(size * span.size_ratio for span in self.lettering.spans)


class Captions(Space):
    def __init__(self, units: Units, parent: Space | None, at: Point = ORIGIN) -> None:
        super().__init__(units, parent, at)
        self._children: list[Item] = []

    @property
    def children(self) -> tuple[Item, ...]:
        return tuple(self._children)

    def additions(self, start: int) -> tuple[Item, ...]:
        """Insertion order is independent of a label's existing layer."""
        return tuple(self._children[start:])

    def _check_child(self, item: Space) -> None:
        if isinstance(self, Level) and not isinstance(item, Text):
            raise TypeError("a level can only own text captions")

    @edit
    def add(self, item: T) -> T:
        item.check_active()
        self._check_child(item)
        if item.parent is not self or item in self._children:
            raise ValueError("a new child must belong to this container")
        self._append(len(self._children))
        self.units.__cdxml_changes__.append(self._children, item)
        return item

    @edit
    def text(
        self,
        *content: Content,
        at: Point,
        color: str | None = None,
        size: float | None = None,
        align: str = "left",
        bold: bool | None = None,
        italic: bool | None = None,
    ) -> Text:
        """Place the first baseline at a local point, aligned left, center or right."""
        style = Lettering.make(self._units, content, color, align, size, bold, italic)
        return self.add(Text(self, at, style))


class Level(Colored, Captions):
    def __init__(self, profile: EnergyProfile, at: Point, width: float, color: str | None) -> None:
        super().__init__(profile, at)
        self._width = width
        self._midpoint_fraction = ORIGIN
        self._precision = 0.0
        self._proportional_arms = False
        self._original_width: float | None = None
        self._pens = (DEFAULT_PEN, DEFAULT_PEN)
        self._spec: RailSpec | None = None
        self._inks: tuple[RGB, RGB, RGB, RGB, RGB] | None = None
        self.color = self.units.stylesheet.ink if color is None else color

    def _set_color(self, color: RGB) -> None:
        super()._set_color(color)
        self._inks = None

    @property
    def inks(self) -> tuple[RGB, RGB, RGB, RGB, RGB]:
        """Three controls and two strokes retain separate colours until painted."""
        return self._inks or (self.color, self.color, self.color, self.color, self.color)

    @property
    def spec(self) -> RailSpec | None:
        return self._spec

    def restore(self, spec: RailSpec, inks: tuple[RGB, RGB, RGB, RGB, RGB]) -> None:
        self.units.__cdxml_require_import__()
        self._spec = spec
        self.retain_frame()
        if any(ink != self.color for ink in inks):
            self._inks = inks
            self.units.__cdxml_changes__.mixed(self, Control.COLOR)

    @property
    def profile(self) -> EnergyProfile:
        parent = self.parent
        assert isinstance(parent, EnergyProfile)
        return parent

    @property
    def children(self) -> tuple[Text, ...]:
        """Preserve the original stacking of formerly independent captions."""
        labels = (item for item in self._children if isinstance(item, Text))
        return tuple(sorted(labels, key=lambda label: label.layer))

    @edit
    def attach(self, label: Text) -> Text:
        """Attach a free caption on this surface, preserving its current page pose."""
        self._check_child(label)
        self.check_active()
        label.check_active()
        parent = label.parent
        if parent is self:
            return label
        if not isinstance(parent, Surface) or parent is not self.profile.parent:
            raise ValueError("attach a free text label from the same drawing surface")
        self.profile.require_level(self)
        if self.profile not in parent._children:
            raise ValueError("add the profile to its drawing surface before attaching a caption")
        index = parent._children.index(label)
        self._adopt(label)
        self.units.__cdxml_changes__.extend_branch(label, parent)
        self.units.__cdxml_changes__.remove_at(parent._children, index)
        self.units.__cdxml_changes__.withdraw(parent, index, len(parent._children))
        return self.add(label)

    @property
    def width(self) -> float:
        return self._units.read_length(self._width)

    @width.setter
    @edit
    def width(self, width: float) -> None:
        length = self._input_length(Control.LENGTH, positive(width))
        if self._same_length(self._width, length):
            return
        self._record(Control.LENGTH, self._width, length)
        if self._spec is not None and self._original_width is None:
            self._original_width = self._width
        self._width = length

    def _offset_radius(self, half: float) -> float:
        return half if self._proportional_arms else min(half, self._precision)

    def local_ends(self, *, original: bool = False) -> tuple[Point, Point]:
        # Deliberately unequal arms resize about the caption anchor. Ordinary
        # rounding stays fixed until the whole span approaches its precision.
        width = self._original_width if original and self._original_width else self._width
        half = width / 2
        radius = self._offset_radius(half)
        dx, dy = self._midpoint_fraction
        x, y = dx * radius, dy * radius
        return (x - half, y), (x + half, y)

    @property
    def ends_cm(self) -> tuple[Point, Point]:
        pose = self.world
        start, end = self.local_ends()
        return pose.apply(start), pose.apply(end)

    @property
    def arms_within_precision(self) -> bool:
        """A deliberate asymmetry can look like rounding after a width reduction."""
        return self._proportional_arms and (
            hypot(*self._midpoint_fraction) * self._width / 2 <= self._precision
        )

    @property
    def pens(self) -> tuple[BondPen, BondPen]:
        """Local styles from the logical start to the center and then the end."""
        return self._pens

    @staticmethod
    def from_span(
        profile: EnergyProfile,
        *,
        at: Point,
        start: Point,
        end: Point,
        zoom: float,
        color: str | None,
        precision: float,
        pens: tuple[BondPen, BondPen],
        proportional: bool = False,
    ) -> Level:
        """Recover three points in profile axes and their local rounding precision."""
        ax, ay = start
        bx, by = end
        left, right = pens
        width = hypot(bx - ax, by - ay) / positive(zoom)
        turn = degrees(atan2(by - ay, bx - ax))
        with profile.units.__cdxml_changes__.operation():
            tolerance = profile.units.length(positive(precision))
            midpoint = profile.units.point(((ax + bx) / 2, (ay + by) / 2))
            level = profile.level(at=at, width=width, color=color)
            level._pens = left, right
            if abs(turn) >= 1e-8:
                level.rotate(turn)
            level.scale(zoom)
            offset = level.local.inverse(midpoint)
            if not level._same_vector(offset, ORIGIN):
                level._precision = tolerance
                level._proportional_arms = proportional or hypot(*offset) >= tolerance
                radius = level._offset_radius(level._width / 2)
                level._midpoint_fraction = offset[0] / radius, offset[1] / radius
            return level


@dataclass(frozen=True, slots=True, eq=False)
class Route(LinkedHandle):
    """Two paths can traverse the same levels with the same ink independently."""

    levels: tuple[Level, ...]
    color: RGB
    layer: int = field(repr=False)
    pens: tuple[BondPen, ...] = field(repr=False)
    segments: tuple[ProfileStroke, ...] = field(default=(), repr=False)
    first_segment: int = field(default=0, repr=False)

    def __post_init__(self) -> None:
        self._bind(object.__getattribute__(self, "levels")[0])


class EnergyProfile(Placed):
    """Shared levels have one center. Paths follow their ends, including after edits."""

    def __init__(self, parent: Space, at: Point, width: float) -> None:
        super().__init__(parent, at)
        self._width = self._units.length(positive(width))
        self._levels: dict[Level, None] = {}
        self._paths: list[Route] = []
        self._segments = 0
        self._original_segments = 0
        self._spec: MoleculeSpec | None = None
        self._order: tuple[int, ...] = ()

    @property
    def spec(self) -> MoleculeSpec | None:
        return self._spec

    def restore(self, spec: MoleculeSpec, order: tuple[int, ...]) -> None:
        """Remember the permutation of interleaved segments, excluding level arms."""
        self.units.__cdxml_require_import__()
        if len(order) != self._segments or set(order) != set(range(self._segments)):
            raise ValueError("an imported segment order must be a permutation")
        self._spec = spec
        self._original_segments = len(order)
        self._order = order if any(i != k for i, k in enumerate(order)) else ()

    def original_segment(self, index: int) -> bool:
        return index < self._original_segments

    @property
    def segment_order(self) -> tuple[int, ...]:
        """Later appends always follow every imported segment in drawing order."""
        if not self._order:
            return ()
        return (*self._order, *range(len(self._order), self._segments))

    def path_lengths(self) -> Iterator[int]:
        """Retain only the requested lengths, never the mutable list of routes."""
        with self.units.__cdxml_changes__.reading():
            return iter(tuple(len(route.pens) for route in self._paths))

    @property
    def default_width(self) -> float:
        """Width of future levels in the current drawing unit."""
        return self._units.read_length(self._width)

    @property
    def levels(self) -> tuple[Level, ...]:
        return tuple(self._levels)

    def require_level(self, level: Level) -> None:
        """A parent pointer alone cannot establish membership in an energy profile."""
        if level not in self._levels:
            raise ValueError("create levels with profile.level() before linking them")

    @property
    def paths(self) -> tuple[Route, ...]:
        return tuple(self._paths)

    @property
    def segment_count(self) -> int:
        return self._segments

    def added_levels(self, start: int) -> tuple[Level, ...]:
        if not start:
            return tuple(self._levels)
        # Reach the new suffix without scanning the existing levels.
        size = len(self._levels)
        count = size - slice(start, None).indices(size)[0]
        return tuple(islice(reversed(self._levels), count))[::-1]

    def added_paths(self, start: int) -> tuple[Route, ...]:
        return tuple(self._paths[start:]) if start else tuple(self._paths)

    @edit
    def level(self, *, at: Point, color: str | None = None, width: float | None = None) -> Level:
        length = self._width if width is None else self._units.length(positive(width))
        level = Level(self, at, length, color)
        self._append(len(self._levels))
        self.units.__cdxml_changes__.assign(self._levels, level, None)
        return level

    @edit
    def path(self, *levels: Level, color: str | None = None) -> None:
        """Connect successive levels. Later paths cross over earlier ones."""
        self.path_from_segments(levels, color, (DEFAULT_PEN,) * (len(levels) - 1))

    @edit
    def path_from_segments(
        self,
        levels: tuple[Level, ...],
        color: str | None,
        pens: tuple[BondPen, ...],
        *,
        segments: tuple[ProfileStroke, ...] = (),
    ) -> Route:
        """Build one logical path using its ordered segment styles."""
        levels, pens, segments = tuple(levels), tuple(pens), tuple(segments)
        if len(levels) < 2 or any(level.profile is not self for level in levels):
            raise ValueError("a path needs at least two levels from this profile")
        for level in levels:
            level.check_active()
            self.require_level(level)
        if any(a is b for a, b in pairwise(levels)):
            raise ValueError("a level cannot connect to itself")
        if len(pens) != len(levels) - 1:
            raise ValueError("a path needs one style per segment")
        if segments and len(segments) != len(pens):
            raise ValueError("a path needs one stroke per segment")
        route = Route(
            levels,
            self.units.stylesheet.ink if color is None else rgb(color),
            self._units.__cdxml_changes__.draw(len(levels) - 1),
            pens,
            segments,
            self._segments,
        )
        self._append(len(self._paths), Control.LINKS)
        self.units.__cdxml_changes__.append(self._paths, route)
        self._segments += len(levels) - 1
        return route


class Side(StrEnum):
    ABOVE = "above"
    BELOW = "below"
    LEFT = "left"
    RIGHT = "right"


@dataclass(frozen=True, slots=True)
class Attachment:
    side: Side
    gap_cm: float
    lettering: Lettering
    layer: int = field(compare=False, repr=False)
    placement: Transform | None = None


class EquilibriumArrow(Shaft):
    def __init__(
        self,
        parent: Space,
        at: Point,
        length: float,
        color: str | None,
        angle: float,
        *,
        pen: StrokePen | None = None,
        arrow_style: ArrowStyle = PAIR_HEADS,
        grouped: bool = True,
        depths: Depths = FLAT,
        guide: AxisGuide | None = None,
        margins: EdgeMargins | None = None,
    ) -> None:
        super().__init__(
            parent,
            at,
            pen=pen,
            depths=depths,
            arrow_style=arrow_style,
            guide=guide,
            margins=margins,
        )
        self._length = self._units.length(positive(length))
        self.rotate(angle)
        self.color = self.units.stylesheet.ink if color is None else color
        self._grouped = grouped
        self._labels: list[Attachment] = []
        self._sides: dict[Side, int] = {}
        self._previous: list[int | None] = []

    @property
    def grouped(self) -> bool:
        return self._grouped or bool(self._labels)

    @property
    def labels(self) -> tuple[Attachment, ...]:
        return tuple(self._labels)

    @edit
    def set_length(self, length: float) -> None:
        width = self._input_length(Control.LENGTH, positive(length))
        if self._same_length(self._length, width):
            return
        self._record(Control.LENGTH, self._length, width)
        self._length = width

    @property
    def length(self) -> float:
        return self._units.read_length(self._length)

    @length.setter
    @edit
    def length(self, length: float) -> None:
        self.set_length(length)

    @property
    def ends_cm(self) -> tuple[Point, Point]:
        return self.world.span(self._length)

    @edit
    def label(
        self,
        *content: Content,
        side: str = "above",
        gap: float = 0,
        size: float | None = None,
        color: str | None = None,
        at: Point | None = None,
    ) -> None:
        """Use automatic stacking, or pin the baseline in this arrow's local frame."""
        self.check_active()
        if at is not None and gap:
            raise ValueError("a manually positioned caption cannot also have a gap")
        if number(gap) < 0:
            raise ValueError("label gap must be nonnegative")
        style = Lettering.make(self._units, content, color, "center", size, None, None)
        pose = Transform(self._units.point(at)) if at is not None else None
        self.add_label(
            Attachment(
                Side(side),
                self._units.length(gap),
                style,
                self._units.__cdxml_changes__.draw(),
                pose,
            )
        )

    @edit
    def add_label(self, label: Attachment) -> None:
        """Retain a hand-positioned baseline or an automatic side constraint."""
        self._append(len(self._labels), Control.LABELS)
        changes = self.units.__cdxml_changes__
        changes.append(self._previous, self._sides.get(label.side))
        changes.assign(self._sides, label.side, len(self._labels))
        changes.append(self._labels, label)

    @property
    def label_count(self) -> int:
        return len(self._labels)

    def previous_label(self, index: int) -> int | None:
        return self._previous[index]

    def added_labels(self, start: int) -> tuple[Attachment, ...]:
        return tuple(self._labels[start:])


class Surface(Captions):
    def __init__(self, units: Units, parent: Space | None, at: Point = ORIGIN) -> None:
        super().__init__(units, parent, at)
        self._bonds: dict[Bond, Surface | Molecule] = {}
        self._layers: dict[Bond, int] = {}
        self._boundary: dict[Space, list[Bond]] = {}
        self._reaction: Reaction | None = None
        self._retained_reaction = False
        self.__cdxml_extra_pluses__: tuple[Text, ...] = ()

    @property
    def bonds(self) -> tuple[Bond, ...]:
        """Edges drawn in this frame, including links between fragments."""
        return tuple(self._bonds)

    def owns_bond(self, bond: Bond) -> bool:
        """An edge may be drawn here even when both endpoints live outside this surface."""
        return bond in self._bonds

    def layer_of(self, bond: Bond) -> int:
        return self._layers[bond]

    def storage_of(self, bond: Bond) -> Surface | Molecule:
        """The containing component may differ from the edge's drawing frame."""
        return self._bonds[bond]

    @staticmethod
    def common(first: Space, *others: Space) -> Surface:
        """Lowest drawing surface containing the participants."""
        participants = (first, *others)
        if any(item.sheet is not first.sheet for item in others):
            raise ValueError("a connection needs two endpoints on the same page")
        shared: set[Surface] | None = None
        for item in participants:
            path: set[Surface] = set()
            frame: Space | None = item
            while frame is not None:
                if isinstance(frame, Surface):
                    path.add(frame)
                frame = frame.parent
            shared = path if shared is None else shared & path
        if not shared:
            raise ValueError("a connection needs a common drawing surface")
        return max(shared, key=lambda frame: frame.depth)

    def retain_bond(self, bond: Bond, *, storage: Surface | Molecule | None = None) -> None:
        """Index each participating frame once, including the storage owner."""
        self.units.__cdxml_require_import__()
        owner = storage or self
        common = Surface.common(bond.start, bond.end, owner, self)
        if bond in self._bonds:
            raise ValueError("these atoms are already connected")
        changes = self.units.__cdxml_changes__
        changes.assign(self._bonds, bond, owner)
        changes.assign(self._layers, bond, changes.draw())
        Molecule.index_bond(bond)
        affected: set[Space] = set()
        # A fragment can store a bond between two atoms in another fragment.
        # Moving the storage frame changes which of its own edges cross that bond.
        for participant in (bond.start.molecule, bond.end.molecule, owner):
            frame: Space | None = participant
            while frame is not None and frame is not common:
                affected.add(frame)
                frame = frame.parent
        page = self.sheet
        assert isinstance(page, Surface)
        for frame in affected:
            changes.preserve(page._boundary, frame)
            changes.append(page._boundary.setdefault(frame, []), bond)

    def boundary_bonds(self, frame: Space) -> tuple[Bond, ...]:
        """Only those edges whose external relations depend on this frame."""
        return tuple(self._boundary.get(frame, ()))

    def find(self, kind: type[H]) -> tuple[H, ...]:
        """Visit logical descendants, including handles without a native ID."""
        with self.units.__cdxml_changes__.reading():
            return tuple(item for item in descendants(self) if isinstance(item, kind))

    @edit
    def group(self, *, at: Point = ORIGIN) -> Group:
        return self.add(Group(self, at))

    @edit
    def molecule(self, *, at: Point = ORIGIN) -> Molecule:
        return self.add(Molecule(self, at))

    @edit
    def biopolymer_from_sequence(
        self,
        sequence: str | Sequence[str],
        *,
        kind: str,
        at: Point = ORIGIN,
        residues_per_line: int | None = None,
        residues_per_block: int | None = None,
        clean_up: bool = True,
    ) -> Molecule:
        """Draw a contracted peptide, DNA or RNA chain. Each label is one residue.

        Use a string for single letters or an ordered sequence of label strings.
        This creates a diagram without inventing atom-level definitions.
        """
        from .cleanup.biopolymer import create

        validate_cleanup(clean_up)
        return self.add(
            create(
                self, sequence, kind, at, residues_per_line, residues_per_block, clean_up=clean_up
            )
        )

    @edit
    def molecule_from_rdkit(
        self,
        mol: object,
        *,
        at: Point = ORIGIN,
        conformer: int | None = None,
        bond_length: float | None = None,
        clean_up: bool = True,
        explicit_metal_hydrogens: bool = False,
    ) -> Molecule:
        """Add a copy of an RDKit Mol as editable atoms and bonds.

        The centre of the atom coordinates' bounding box is placed at a local
        point. Recompute the layout on a private copy by default. Set clean_up=False
        or choose a conformer ID to keep a supplied 2D pose. The median bond
        length follows the document style unless overridden in canvas units.
        Set explicit_metal_hydrogens to draw counted H on specified SP, TB
        and OH metal centres as separate atoms. These stay in the graph on
        export, including when reading the drawing back into RDKit.
        """
        from .importers import depict
        from .importers.placement import place, view_selector

        validate_cleanup(clean_up)
        drawing = depict(
            mol,
            conformer=conformer,
            clean_up=clean_up,
            explicit_metal_hydrogens=explicit_metal_hydrogens,
            select_view=view_selector(self, bond_length) if clean_up else None,
            chain_angle=self.units.stylesheet.chain_angle,
        )
        return self.add(place(self, drawing, at, bond_length))

    @edit
    def reaction_from_rdkit(
        self,
        reaction: object,
        *,
        at: Point = ORIGIN,
        bond_length: float | None = None,
        clean_up: bool = True,
        explicit_metal_hydrogens: bool = False,
    ) -> Reaction:
        """Draw one ChemicalReaction as a grouped, editable reaction scheme.

        The local point centres the first line at its baseline. Long steps wrap
        within the page width unless clean_up=False.
        All participants use the same physical bond length. Agents sit underneath
        the shaft. Input templates and their conformers remain unchanged.
        Set clean_up=False to keep supplied 2D poses. Both clean_up and
        explicit_metal_hydrogens apply to every participant.
        """
        from .importers import depict_reaction
        from .importers.placement import view_selector

        validate_cleanup(clean_up)
        return Group.from_reaction(
            self,
            depict_reaction(
                reaction,
                clean_up=clean_up,
                explicit_metal_hydrogens=explicit_metal_hydrogens,
                select_view=view_selector(self, bond_length) if clean_up else None,
                chain_angle=self.units.stylesheet.chain_angle,
            ),
            at,
            bond_length,
            clean_up=clean_up,
        )

    @property
    def reactions(self) -> tuple[Reaction, ...]:
        """Find an ungrouped page step and all independently editable reaction groups."""
        with self.units.__cdxml_changes__.reading():
            here = (self.reaction,) if isinstance(self, Page) and self.reaction else ()
            return here + tuple(
                reaction for group in self.find(Group) if (reaction := group.reaction)
            )

    @property
    def reaction(self) -> Reaction | None:
        """A single step whose participants and arrow belong to this surface."""
        return self._reaction

    def __cdxml_restore_reaction__(self, reaction: Reaction) -> None:
        self.units.__cdxml_require_import__()
        if reaction.group is not self or self._reaction is not None:
            raise ValueError("a reaction surface must own exactly one step")
        self._reaction = reaction
        self._retained_reaction = True

    def __cdxml_has_retained_reaction__(self) -> bool:
        return self._retained_reaction

    @edit
    def __cdxml_add_separators__(self, count: int) -> None:
        """The child append journals both the new signs and their membership."""
        signs = tuple(self.text("+", at=ORIGIN, align="center") for _ in range(count))
        self.__cdxml_extra_pluses__ += signs

    @edit
    def molecule_from_smiles(
        self,
        text: str,
        *,
        at: Point = ORIGIN,
        bond_length: float | None = None,
        clean_up: bool = True,
        explicit_metal_hydrogens: bool = False,
    ) -> Molecule:
        """Draw one SMILES string."""
        from .importers.formats import molecule_from_smiles

        return self.molecule_from_rdkit(
            molecule_from_smiles(text),
            at=at,
            bond_length=bond_length,
            clean_up=clean_up,
            explicit_metal_hydrogens=explicit_metal_hydrogens,
        )

    @edit
    def molecule_from_molblock(
        self,
        text: str,
        *,
        at: Point = ORIGIN,
        bond_length: float | None = None,
        clean_up: bool = True,
        explicit_metal_hydrogens: bool = False,
    ) -> Molecule:
        """Draw one V2000 or V3000 MolBlock, keeping explicit hydrogens."""
        from .importers.formats import molecule_from_molblock

        return self.molecule_from_rdkit(
            molecule_from_molblock(text),
            at=at,
            bond_length=bond_length,
            clean_up=clean_up,
            explicit_metal_hydrogens=explicit_metal_hydrogens,
        )

    @edit
    def molecule_from_inchi(
        self,
        text: str,
        *,
        at: Point = ORIGIN,
        bond_length: float | None = None,
        clean_up: bool = True,
        explicit_metal_hydrogens: bool = False,
    ) -> Molecule:
        """Draw one standard InChI string."""
        from .importers.formats import molecule_from_inchi

        return self.molecule_from_rdkit(
            molecule_from_inchi(text),
            at=at,
            bond_length=bond_length,
            clean_up=clean_up,
            explicit_metal_hydrogens=explicit_metal_hydrogens,
        )

    @edit
    def reaction_from_smiles(
        self,
        text: str,
        *,
        at: Point = ORIGIN,
        bond_length: float | None = None,
        clean_up: bool = True,
        explicit_metal_hydrogens: bool = False,
    ) -> Reaction:
        """Draw one reaction SMILES, including its optional agents."""
        from .importers.formats import reaction_from_smiles

        return self.reaction_from_rdkit(
            reaction_from_smiles(text),
            at=at,
            bond_length=bond_length,
            clean_up=clean_up,
            explicit_metal_hydrogens=explicit_metal_hydrogens,
        )

    @edit
    def reaction_from_rxnblock(
        self,
        text: str,
        *,
        at: Point = ORIGIN,
        bond_length: float | None = None,
        clean_up: bool = True,
        explicit_metal_hydrogens: bool = False,
    ) -> Reaction:
        """Draw one V2000 or V3000 RXN block."""
        from .importers.formats import reaction_from_rxnblock

        return self.reaction_from_rdkit(
            reaction_from_rxnblock(text),
            at=at,
            bond_length=bond_length,
            clean_up=clean_up,
            explicit_metal_hydrogens=explicit_metal_hydrogens,
        )

    @edit
    def energy_profile(self, *, width: float, at: Point = ORIGIN) -> EnergyProfile:
        return self.add(EnergyProfile(self, at, width))

    @edit
    def line(self, start: Point, end: Point, *, color: str | None = None) -> Stroke:
        return self.add(Stroke(self, start, end, StrokeKind.LINE, 0, color))

    @edit
    def stage_divider(self, *, at: Point, height: float, color: str | None = None) -> Stroke:
        """Mark a reaction-stage boundary, with its top end at the given point."""
        x, y = at
        return self.add(
            Stroke(self, at, (x, number(y) + positive(height)), StrokeKind.DIVIDER, 0, color)
        )

    @edit
    def arc(self, start: Point, end: Point, *, sweep: float, color: str | None = None) -> Stroke:
        return self.add(Stroke(self, start, end, StrokeKind.ARC, sweep, color))

    @edit
    def arrow(
        self, start: Point, end: Point, *, sweep: float = 0, color: str | None = None
    ) -> Stroke:
        return self.add(Stroke(self, start, end, StrokeKind.ARROW, sweep, color))

    @edit
    def equilibrium_arrow(
        self, *, at: Point, length: float, color: str | None = None, angle: float = 0
    ) -> EquilibriumArrow:
        return self.add(EquilibriumArrow(self, at, length, color, angle))

    @edit
    def rectangle(
        self,
        *,
        at: Point,
        size: Point,
        radius: float = 0,
        dashed: bool = False,
        filled: bool = False,
        color: str | None = None,
    ) -> Rectangle:
        return self.add(Rectangle(self, at, size, radius, dashed, color, filled=filled))


class Group(Placed, Surface):
    """A collection of components in one local coordinate system."""

    @classmethod
    def from_reaction(
        cls,
        parent: Surface,
        drawing: ReactionDepiction,
        at: Point,
        bond_length: float | None,
        *,
        clean_up: bool = True,
    ) -> Reaction:
        from .importers.equation import compose

        group = cls(parent, at)
        result = compose(group, drawing, bond_length, clean_up=clean_up)
        group._reaction = result
        parent.add(group)
        return result


class Page(Surface):
    def __init__(
        self,
        units: Units,
        width: float,
        height: float,
        *,
        origin_cm: Point = ORIGIN,
        settings: tuple[Setting, ...] = (),
        paper: Paper | None = None,
        parts: tuple[Part, ...] = (),
    ) -> None:
        super().__init__(units, None)
        self._size = units.point((positive(width), positive(height)))
        self._origin_cm = origin_cm
        self._settings = settings
        self._paper = paper or Paper(*self._size)
        self._parts = parts
        self._decorations: tuple[Decoration, ...] = ()
        self._associations: tuple[Association, ...] = ()
        self._crossings = CrossingRows(units)

    @property
    def parts(self) -> tuple[Part, ...]:
        """Independent parts created with this page, separate from editable handles."""
        return self._parts

    @property
    def crossings(self) -> CrossingRows:
        return self._crossings

    @property
    def decorations(self) -> tuple[Decoration, ...]:
        return self._decorations

    @property
    def associations(self) -> tuple[Association, ...]:
        return self._associations

    def restore_decorations(
        self, parts: tuple[Decoration, ...], relations: tuple[Association, ...]
    ) -> None:
        self.units.__cdxml_require_import__()
        self._decorations = parts
        self._associations = relations

    @property
    def paper(self) -> Paper:
        return self._paper

    @property
    def settings(self) -> tuple[Setting, ...]:
        return self._settings

    @property
    def origin_cm(self) -> Point:
        """Physical sheet offset. Drawing positions remain relative to its top left."""
        return self._origin_cm

    @property
    def size(self) -> Point:
        return self._units.read(self._size)

    @property
    def size_cm(self) -> Point:
        return self._size


Item: TypeAlias = (
    Component | Text | EnergyProfile | Stroke | Rectangle | EquilibriumArrow | Molecule | Group
)


def descendants(parent: Space) -> Iterator[Space | Bond]:
    if isinstance(parent, Captions):
        for child in parent.children:
            yield child
            yield from descendants(child)
        if isinstance(parent, Surface):
            yield from parent.bonds
    elif isinstance(parent, EnergyProfile):
        for level in parent.levels:
            yield level
            yield from descendants(level)
    elif isinstance(parent, Molecule):
        for member in parent.members:
            yield member
            yield from descendants(member)
        for atom in parent.atoms:
            yield atom
            if isinstance(atom, Condensed):
                yield atom.contents
                yield from descendants(atom.contents)
        yield from parent.bonds
