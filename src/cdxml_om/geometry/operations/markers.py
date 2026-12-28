"""Authored frames expressed in the parent's units, independent of page ink."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass

from cdxml_om._generated.enums import BondDisplay, GraphicType
from cdxml_om._generated.models import (
    Annotation,
    Arrow,
    Bond,
    Fragment,
    Graphic,
    Group,
    Node,
    Page,
    Text,
)
from cdxml_om.core.errors import CodecError, ReferenceResolutionError
from cdxml_om.core.markers import Hint, LocalAxes, Role, Scalar, scalar
from cdxml_om.core.models import CDXMLElement

from ..coordinates.state import Parameter
from ..visibility import Scope, containers
from .authored import (
    CM_PER_POINT,
    authored_frame,
    axes,
)
from .authored import (
    Host as Host,
)
from .authored import (
    has_hint as has_hint,
)
from .authored import (
    hint as hint,
)
from .authored import (
    rows as rows,
)
from .authored import (
    transform as _transform,
)
from .changes import GeometryEdit
from .context import GeometrySource
from .equilibrium import members, paired
from .selection import Selection
from .transform import Transform


@dataclass(frozen=True, slots=True)
class NewMarker:
    """A local scale or turn that has no native attribute or retained row."""

    owner: Host
    key: Hint
    value: float

    def __post_init__(self) -> None:
        if self.key not in (Hint.ZOOM, Hint.TURN):
            raise ValueError("expected a local scale or turn")


def _scalar_change(owner: Host, key: Hint, delta: float) -> Iterator[Parameter | NewMarker]:
    markers = rows(owner, key)
    if len(markers) > 1:
        return
    if markers:
        typed = owner.document.__cdxml_marker__(markers[0])
        if not isinstance(typed, Scalar):
            # Leave an unrecognized annotation untouched.
            return
        current = typed.value
    else:
        current = scalar(key, None)
    value = current * delta if key is Hint.ZOOM else current + delta
    updated = scalar(key, value)
    if updated != current:
        if markers:
            yield Parameter(markers[0], Annotation.content.property_id, Scalar(updated))
        else:
            yield NewMarker(owner, key, updated)


def pose_candidates(selected: Sequence[CDXMLElement]) -> Iterator[CDXMLElement]:
    """Index explicit targets without walking their members or resolving directives."""
    for item in dict.fromkeys(selected):
        if isinstance(item, (Arrow, Graphic, Fragment, Text, Group)):
            yield item
        # A rigid selection of vertices is the same graph motion as
        # selecting their bonds. Only a single atom edits its local axes.
        elif isinstance(item, Node) and len(selected) == 1:
            yield item


def moved_pose(edit: GeometryEdit) -> Iterator[Parameter | NewMarker]:
    """Only explicitly moved parts change local pose relative to their parent.

    Text and rectangle turns already have native fields. Free strokes keep
    the direction of the local coordinate system independently of the slope
    drawn in it. A divider uses the same convention as a free line.
    """
    for item in pose_candidates(edit.selected):
        motion = edit.transforms.get(item)
        if not motion or (not motion.degrees and motion.factor == 1):
            continue
        if item.parent in edit.transforms:
            continue
        if isinstance(item, Group) and (pair := members(item)):
            item = pair[0]
        if isinstance(item, Arrow):
            turn = not paired(item)
        elif isinstance(item, Graphic):
            if item.graphic_type not in (GraphicType.LINE, GraphicType.RECTANGLE):
                continue
            turn = item.graphic_type is GraphicType.LINE
        elif isinstance(item, Fragment) and hint(item, Hint.ROLE) == Role.DIVIDER:
            turn = True
        elif isinstance(item, Node):
            turn = True
        elif isinstance(item, Text):
            turn = False
        else:
            continue
        if motion.factor != 1:
            yield from _scalar_change(item, Hint.ZOOM, motion.factor)
        if motion.degrees and turn:
            yield from _scalar_change(item, Hint.TURN, motion.degrees)


def companions(items: Sequence[CDXMLElement]) -> Iterator[Text]:
    """Find explicit profile labels stored as siblings, using indexed incoming links."""
    for graph in items:
        if not isinstance(graph, Fragment) or hint(graph, Hint.ROLE) != Role.PROFILE:
            continue
        for node in graph.nodes:
            links = graph.document.references_to(node)
            for link in links:
                row = link.source
                if (
                    not isinstance(row, Annotation)
                    or link.property_id != Annotation.content.property_id
                ):
                    continue
                text = row.parent
                if (
                    not isinstance(text, Text)
                    or text.parent is not graph.parent
                    or text in items
                    or rows(text, Hint.LEVEL) != [row]
                ):
                    continue
                # Damaged hints pointing to an endpoint or an ambiguous ID
                # must not acquire an unrelated caption.
                try:
                    if graph.document.get(link.target_id) is not node:
                        continue
                    halves = {
                        ref.source
                        for ref in links
                        if isinstance(ref.source, Bond)
                        and ref.source.parent is graph
                        and ref.property_id in (Bond.begin.property_id, Bond.end.property_id)
                        and ref.source.display is BondDisplay.BOLD
                    }
                except (CodecError, ReferenceResolutionError):
                    continue
                if len(halves) == 2:
                    yield text


def _frame(
    owner: Page | Group,
    view: GeometrySource,
    independent: Callable[[Scope], bool] | None = None,
) -> Transform:
    selection = Selection((owner,), view, independent_frame=independent)
    frame = authored_frame(owner, view.coords, selection.frame_anchor, infer=True)
    assert frame is not None
    return frame


def _children(parent: Page | Group) -> Iterator[Host]:
    for child in parent.iter_children():
        if isinstance(child, Host) and has_hint(child, Hint.AXES):
            yield child


def _change(owner: Host, motion: Transform) -> Iterator[Parameter]:
    if motion.identity:
        return
    markers = rows(owner, Hint.AXES)
    if len(markers) != 1:
        return
    local = owner.document.__cdxml_marker__(markers[0])
    if not isinstance(local, LocalAxes):
        return
    point = _transform(local).destination
    moved = motion.apply(point)
    updated = LocalAxes(
        local.x if moved.x == point.x else moved.x * CM_PER_POINT,
        local.y if moved.y == point.y else moved.y * CM_PER_POINT,
        (local.angle + motion.degrees) % 360,
        local.zoom * motion.factor,
    )
    if updated != local:
        yield Parameter(markers[0], Annotation.content.property_id, updated)


@dataclass(frozen=True, slots=True)
class InferredFrame:
    """The implicit group basis used to decode its directly authored children."""

    owner: Group
    before: Transform
    children: tuple[Host, ...]
    independent: Callable[[Scope], bool] | None

    def changes(self, view: GeometrySource, edit: GeometryEdit | None) -> Iterator[Parameter]:
        # A marked child travels with its parent's motion. A reader opening the
        # file again only knows the new ink center and the nearest recorded axes.
        # Express the difference there, preserving the child's own motion.
        expected = self.before
        if edit is not None:
            for scope in containers(self.owner):
                if move := edit.transforms.get(scope):
                    expected = expected.then(move)
                    break
        after = _frame(self.owner, view, self.independent)
        if expected != after:
            correction = expected.then(after.inverse())
            for child in self.children:
                if child.parent is self.owner:
                    yield from _change(child, correction)


def inferred_frames(
    members: Iterable[tuple[Group, Host]],
    view: GeometrySource,
    independent: Callable[[Scope], bool] | None = None,
) -> tuple[InferredFrame, ...]:
    """Capture only missing group frames on paths to valid local annotations."""
    groups: dict[Group, set[Host]] = {}
    for parent, child in members:
        groups.setdefault(parent, set()).add(child)
    # Correct an outer marker before using it to decode an inner group's axes.
    ordered = sorted(groups, key=lambda group: len(tuple(containers(group))))
    return tuple(
        InferredFrame(parent, _frame(parent, view, independent), tuple(groups[parent]), independent)
        for parent in ordered
        if axes(parent) is None and any(axes(child) for child in groups[parent])
    )


def moved_axes(
    edit: GeometryEdit, view: GeometrySource, frames: Sequence[InferredFrame] = ()
) -> Iterator[Parameter]:
    """Transport each selected frame once, leaving all inherited markers local."""
    captured: dict[Group | Page, Transform] = {frame.owner: frame.before for frame in frames}
    for item, motion in edit.transforms.items():
        if isinstance(item, Page):
            # A page has fixed sheet axes. Even an inherited gesture must carry
            # its directly authored frames across the sheet.
            page = _frame(item, view)
            local = page.then(motion).then(page.inverse())
            for child in _children(item):
                yield from _change(child, local)
        if not isinstance(item, Host) or item.parent in edit.transforms:
            continue
        parent = item.parent
        if not isinstance(parent, (Page, Group)) or not has_hint(item, Hint.AXES):
            continue
        outer = captured.get(parent) or _frame(parent, view)
        yield from _change(item, outer.then(motion).then(outer.inverse()))


def promoted_axes(group: Group, view: GeometrySource) -> Iterator[Parameter]:
    """Express surviving child frames in the axes of the removed group's parent."""
    children = tuple(_children(group))
    if not children:
        return
    if local := axes(group):
        motion = _transform(local)
    else:
        parent = group.parent
        if not isinstance(parent, (Page, Group)):
            return
        motion = _frame(group, view).then(_frame(parent, view).inverse())
    for child in children:
        yield from _change(child, motion)
