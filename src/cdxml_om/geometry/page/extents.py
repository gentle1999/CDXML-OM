"""Cache the union of child frames, including ink outside a saved frame."""

from __future__ import annotations

from collections.abc import Callable, Iterable, MutableMapping
from enum import Enum, auto

from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.revisions import RevisionMap

from ..cache import CacheHistory, commit, fork
from ..primitives import union
from ..visibility import Scope
from .selection import Contents, Member


def _capacity(length: int) -> int:
    return 1 << (length - 1).bit_length()


class ExtentKind(Enum):
    """The same members have different limits for selection, tags and saved margins."""

    SELECTION = auto()
    BODY = auto()
    FRAME = auto()


class Extents:
    """One binary union tree per measured scope and caption policy.

    Leaves follow document order. Removing one leaf and its ancestors also
    handles the case where the sole item on an outside edge moves inwards.
    Unvisited ranges have no entries and require no invalidation.
    """

    def __init__(self, contents: Contents) -> None:
        self.contents = contents
        self._boxes: MutableMapping[tuple[Scope, ExtentKind, int, int], BoundingBox | None] = (
            RevisionMap()
        )

    def preserve(self, history: CacheHistory) -> None:
        history.watch(self._boxes)

    def reuse(self, previous: Extents, changed: Iterable[CDXMLElement]) -> None:
        previous._boxes, self._boxes = fork(previous._boxes)
        for item in changed:
            self.discard(item)

    def publish(self) -> None:
        self._boxes = commit(self._boxes)

    def discard(self, item: CDXMLElement) -> None:
        for owner, position in self.contents.locations(item):
            # The key is an absolute half-open range, independent of tree
            # capacity. Appending past a power of two preserves all old leaves.
            capacity = _capacity(len(self.contents.slots(owner)))
            length = 1
            while length <= capacity:
                start = position // length * length
                for kind in ExtentKind:
                    self._boxes.pop((owner, kind, start, length), None)
                length *= 2

    def measure(
        self, owner: Scope, kind: ExtentKind, member: Callable[[Member], Iterable[BoundingBox]]
    ) -> BoundingBox | None:
        children = self.contents.slots(owner)
        if not children:
            return None
        capacity = _capacity(len(children))

        def visit(start: int, length: int) -> BoundingBox | None:
            if start >= len(children):
                return None
            key = owner, kind, start, length
            if key not in self._boxes:
                if length == 1:
                    item = children[start]
                    boxes = [] if self.contents.suppressed(item) else list(member(item))
                    box = union(boxes) if boxes else None
                else:
                    half = length // 2
                    left = visit(start, half)
                    right = visit(start + half, half)
                    box = union((left, right)) if left and right else left or right
                self._boxes[key] = box
            return self._boxes[key]

        return visit(0, capacity)
