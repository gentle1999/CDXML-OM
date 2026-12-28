"""Solve tracked baselines from effective anchors, independent of the edited control."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from cdxml_om._generated.models import (
    Fragment,
    Group,
    ObjectTag,
    Text,
    TLCSpot,
)
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates.bindings import OFFSET, POSITION
from cdxml_om.geometry.operations import GeometryEdit, Selection
from cdxml_om.geometry.operations.context import GeometrySource
from cdxml_om.geometry.operations.controls import controls_for
from cdxml_om.geometry.operations.controls.common import Attachment
from cdxml_om.geometry.operations.transform import Transform, point2
from cdxml_om.geometry.primitives import Vec
from cdxml_om.geometry.visibility import sheet

from ..plan import Adjustment, Layout


def _anchor(item: Attachment, layout: GeometrySource) -> Vec:
    origin = Selection((item,), layout).parent_origin(item)
    if not isinstance(item, Text) and (point := layout.coords.offset(item)):
        return origin + Vec.of(point)
    return origin


def _start(item: Attachment, first: Text, before: GeometrySource, edit: GeometryEdit) -> Vec | None:
    if isinstance(item, Text):
        return _anchor(item, before)
    if not edit.controls.tracks(item):
        return None
    if edit.controls.offset(item) is not None:
        if before.coords.offset(item) is None:
            # A newly enabled offset pins the first baseline. Sibling lines
            # retain their relative positions.
            return Selection((item,), before).anchor(first)
    elif before.coords.offset(item) is not None or not before.coords.tracks(item):
        # Turning tracking off or retiring an offset leaves the caption in place.
        return None
    elif item.parent is not None and controls_for(item.parent).places_automatic_caption(before):
        # Automatic chemical labels follow the local graph or the spot, including
        # directional changes. Those constraints already supply their displacement.
        return None
    return _anchor(item, before)


@dataclass(frozen=True, slots=True)
class RelativeCaptions:
    host: Group | Fragment | TLCSpot
    origin: Vec
    offsets: tuple[tuple[ObjectTag, Vec], ...]
    edit: GeometryEdit | None = None

    def __call__(self, layout: Layout, motion: Transform | None = None) -> None:
        new = Selection((self.host,), layout).anchor(self.host)
        if new is None:
            return
        for tag, offset in self.offsets:
            if self.edit is not None and tag in self.edit.caption_moves:
                delta = self.edit.caption_moves[tag]
                target = self.origin + offset + delta
                layout.coords.set(tag, OFFSET, point2((target - new).cleaned()))
                for text in tag.texts:
                    if text not in self.edit.transforms:
                        layout.translate(text, delta)
            elif motion is not None:
                # The baseline already moved rigidly. The center of an axis-aligned
                # envelope need not follow that same motion. Express the transformed
                # anchor relative to the *final* body, retaining any authored residual.
                target = motion.apply(self.origin + offset)
                layout.coords.set(tag, OFFSET, point2((target - new).cleaned()))
            else:
                for text in tag.texts:
                    if not layout.pending(text, POSITION):
                        layout.translate(text, new - self.origin)


def relative_captions(
    host: Group | Fragment | TLCSpot, before: GeometrySource, edit: GeometryEdit | None = None
) -> RelativeCaptions | None:
    """A container or spot can move without any change to its own controls."""
    offsets = tuple(
        (tag, Vec.of(point)) for tag in host.object_tags if (point := before.coords.offset(tag))
    )
    if not offsets or (old := Selection((host,), before).anchor(host)) is None:
        return None
    return RelativeCaptions(host, old, offsets, edit)


def follow_attachments(
    owners: Iterable[CDXMLElement], before: GeometrySource, edit: GeometryEdit
) -> Adjustment | None:
    """Retain any authored residual between the nominal anchor and the saved text.

    A child explicitly included in the gesture already received the full transform.
    A relative child affected only through a changed host follows its final origin.
    """
    pending: list[tuple[Attachment, Vec, tuple[Text, ...]]] = []
    resized = {owner for owner, _ in edit.fixed if owner in edit.transforms}
    attachments = (tag for owner in owners for tag in controls_for(owner).attachments())
    for item in dict.fromkeys(attachments):
        if isinstance(item, ObjectTag) and item in edit.caption_moves:
            continue  # The host frame owns this placement, including any extra baselines.
        candidates = (item,) if isinstance(item, Text) else item.texts
        parent = item.parent
        if parent is not None and parent in resized:
            # The gesture carried the baseline. A simultaneous reshape can
            # move the actual parent anchor away from its rigid prediction.
            texts = tuple(
                t for t in candidates if edit.transforms.get(t) == edit.transforms[parent]
            )
            if texts and (start := _start(item, texts[0], before, edit)) is not None:
                pending.append((item, edit.transforms[parent].apply(start), texts))
        texts = tuple(t for t in candidates if t not in edit.transforms)
        if texts and sheet(item) is not None:
            if (start := _start(item, texts[0], before, edit)) is not None:
                pending.append((item, start, texts))
    if not pending:
        return None

    def update(layout: Layout) -> None:
        for item, initial, texts in pending:
            delta = _anchor(item, layout) - initial
            for text in texts:
                layout.translate(text, delta)

    return update
