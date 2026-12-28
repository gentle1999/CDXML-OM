"""Control adapters for tables, assay plates and circular maps."""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

from cdxml_om._generated.enums import Side
from cdxml_om._generated.models import (
    Border,
    GEPBand,
    GEPPlate,
    Page,
    PlasmidMap,
    PlasmidMarker,
    PlasmidRegion,
    Spectrum,
    Table,
    Text,
    TLCLane,
    TLCPlate,
    TLCSpot,
)
from cdxml_om.core.errors import MutationError
from cdxml_om.core.models import CDXMLElement

from ...components.tlc import PlateDrawing, SpotLabel
from ...coordinates import Role
from ...coordinates.bindings import (
    BORDER_SIDE,
    BOTTOM_LEFT,
    BOTTOM_RIGHT,
    BOX,
    CELL,
    HEIGHT,
    POSITION,
    RADIUS,
    TAIL_LENGTH,
    TOP_LEFT,
    TOP_RIGHT,
    WIDTH,
    Presence,
)
from ...primitives import Vec
from ..changes import GeometryEdit
from ..context import GeometrySource
from ..transform import Transform, midpoint, point2
from .common import Attachment, Controls, Reference
from .dependencies import Branch
from .effects import LABELS, Effect, affects, combine

if TYPE_CHECKING:
    from ..selection import Selection

_SIDES = (Side.TOP, Side.RIGHT, Side.BOTTOM, Side.LEFT)


def automatic_labels(plate: TLCPlate, layout: GeometrySource) -> dict[Text, SpotLabel]:
    anchors: dict[Text, SpotLabel] = {}
    if isinstance(drawing := layout.page(plate).inspect(plate), PlateDrawing):
        for lane in drawing.lanes:
            for spot in lane.spots:
                label = spot.label
                if label and label.source and label.automatic:
                    anchors[label.source] = label
    return anchors


class LaneControls(Controls[TLCLane]):
    @property
    def plate(self) -> TLCPlate | None:
        return self.item.parent if isinstance(self.item.parent, TLCPlate) else None

    effects = affects(Effect.PLATE, TLCLane.visible)


class SpotControls(Controls[TLCSpot | GEPBand]):
    @property
    def plate(self) -> TLCPlate | None:
        lane = self.item.parent
        return LaneControls(lane).plate if isinstance(lane, TLCLane) else None

    def places_automatic_caption(self, view: GeometrySource) -> bool:
        return True

    reference = True
    effects = affects(Effect.PLATE, TLCSpot.visible, TLCSpot.show_rf, TLCSpot.rf)

    def caption_basis(self, text: Text, view: GeometrySource) -> Reference | None:
        lane = self.item.parent
        if isinstance(lane, TLCLane) and isinstance(lane.parent, TLCPlate):
            if label := automatic_labels(lane.parent, view).get(text):
                return Reference(point2(label.anchor), (self.item, lane, lane.parent))
        return None

    def anchor(self, view: Selection) -> Vec | None:
        return self.attached_anchor(view) or super().anchor(view)

    def project(self, edit: GeometryEdit, move: Transform) -> None:
        if move.factor == 1:
            return
        slots = (WIDTH, HEIGHT, TAIL_LENGTH) if isinstance(self.item, TLCSpot) else (WIDTH, HEIGHT)
        for slot in slots:
            if (value := edit.before.get(self.item, slot)) is not None:
                edit.controls.set(self.item, slot, value * move.factor)


class PlateControls(Controls[TLCPlate | GEPPlate]):
    frame_role = Role.BOUNDS
    inherited_defaults = Effect.DRAWING | Effect.LABELS
    pen_inputs = frozenset((TLCPlate.hash_spacing.property_id,))

    @classmethod
    def defaults_for(cls, kind: type[CDXMLElement], parent: CDXMLElement | None) -> Effect:
        return cls.inherited_defaults if kind is TLCPlate else Effect.NONE

    @property
    def plate(self) -> TLCPlate | None:
        return self.item if isinstance(self.item, TLCPlate) else None

    reference = True
    effects = combine(
        LABELS,
        affects(
            Effect.PLATE,
            TLCPlate.origin_fraction,
            TLCPlate.solvent_front_fraction,
            TLCPlate.line_width,
            TLCPlate.show_origin,
            TLCPlate.show_side_ticks,
            TLCPlate.show_solvent_front,
            TLCPlate.show_borders,
        ),
    )

    def box_role(self, present: Presence) -> Role:
        if all(
            present(self.item, corner)
            for corner in (TOP_LEFT, TOP_RIGHT, BOTTOM_LEFT, BOTTOM_RIGHT)
        ):
            return self.frame_role
        return Role.PLACEMENT

    def anchor(self, view: Selection) -> Vec | None:
        if plate := view.coords.plate(self.item):
            return midpoint(plate.box)
        return None

    def project(self, edit: GeometryEdit, move: Transform) -> None:
        plate = self.item
        slots = (TOP_LEFT, TOP_RIGHT, BOTTOM_RIGHT, BOTTOM_LEFT)
        complete = all(edit.before.present(plate, slot) for slot in slots)
        if (quad := edit.before.plate(plate)) is None:
            raise MutationError("plate needs four corners or a placement box")
        if complete or move.degrees:
            for slot, point in zip(slots, quad.points, strict=True):
                edit.controls.set(plate, slot, point2(move.apply(point)))
        if (box := edit.before.box(plate)) and (
            isinstance(plate, GEPPlate) or not (complete or move.degrees)
        ):
            edit.controls.set(plate, BOX, move.envelope(box))


class GelPlateControls(PlateControls):
    # GEP stores a placement even with four corners. Only TLC has an ink frame.
    frame_role = Role.PLACEMENT


class BorderControls(Controls[Border]):
    effects = affects(Effect.FRAME, Border.line_width, Border.line_type)


class TableControls(Controls[Table]):
    inherited_defaults = Effect.DRAWING
    branch = Branch.TABLE
    frame_role = Role.BOUNDS
    reference = True
    effects = affects(Effect.FRAME, Table.line_width)

    @staticmethod
    def check_rotation(degrees: float) -> None:
        if degrees % 90:
            raise MutationError("table cells are axis-aligned and require quarter turns")

    @staticmethod
    def moves_contents(degrees: float, factor: float) -> bool:
        """A drag changes the parent placement while preserving every local point."""
        return degrees != 0 or factor != 1

    def cells(self, edit: GeometryEdit, move: Transform) -> Iterator[tuple[Page, Transform]]:
        """Move borders once. Rebase each cell's content into its new local frame."""
        self.check_rotation(move.degrees)
        turns = int(move.degrees // 90)
        for cell in self.item.pages:
            saved = edit.before.cell(cell)
            if saved is None:
                raise MutationError("a table cell is missing its parent placement")
            box = move.envelope(saved)
            edit.controls.set(cell, CELL if edit.before.present(cell, CELL) else BOX, box)
            if turns:
                for border in cell.borders:
                    side = edit.before.get(border, BORDER_SIDE)
                    if side is not None and side in _SIDES:
                        index = (_SIDES.index(side) + turns) % 4
                        edit.controls.set(border, BORDER_SIDE, _SIDES[index])
            if self.moves_contents(move.degrees, move.factor):
                yield cell, move.cell(saved, box)


class MapControls(Controls[PlasmidMap]):
    frame_role = Role.BOUNDS
    inherited_defaults = Effect.DRAWING | Effect.CAPTIONS

    def attachments(self) -> Iterator[Attachment]:
        yield from super().attachments()
        yield from self.item.plasmid_markers

    reference = True
    effects = combine(
        LABELS, affects(Effect.FRAME, PlasmidMap.number_base_pairs, PlasmidMap.line_width)
    )

    def box_role(self, present: Presence) -> Role:
        return self.frame_role if present(self.item, POSITION) else Role.PLACEMENT

    def anchor(self, view: Selection) -> Vec | None:
        if point := super().anchor(view):
            return point
        if (detail := view.detail(self.item)) and detail.anchor:
            return Vec.of(detail.anchor)
        return None

    @staticmethod
    def check_rotation(degrees: float) -> None:
        if degrees:
            raise MutationError("a plasmid map has a fixed base-pair origin and cannot rotate")

    def project(self, edit: GeometryEdit, move: Transform) -> None:
        self.check_rotation(move.degrees)
        if move.factor != 1 and (radius := edit.before.get(self.item, RADIUS)) is not None:
            edit.controls.set(self.item, RADIUS, radius * move.factor)
        self.project_slots(edit, move)


class SpectrumControls(Controls[Spectrum]):
    inherited_defaults = Effect.DRAWING | Effect.LABELS

    @staticmethod
    def check_rotation(degrees: float) -> None:
        if degrees:
            raise MutationError("Spectrum has no orientation control")

    reference = True
    effects = combine(
        LABELS,
        affects(
            Effect.FRAME,
            Spectrum.data,
            Spectrum.x_axis_label,
            Spectrum.x_spacing,
            Spectrum.x_low,
            Spectrum.line_width,
        ),
    )


class RegionControls(Controls[PlasmidRegion]):
    effects = affects(
        Effect.FRAME,
        PlasmidRegion.line_type,
        PlasmidRegion.region_start,
        PlasmidRegion.region_end,
        PlasmidRegion.region_offset,
        PlasmidRegion.arrowhead_center_size,
        PlasmidRegion.arrow_shaft_spacing,
        PlasmidRegion.head_size,
        PlasmidRegion.arrowhead_width,
        PlasmidRegion.arrowhead_type,
        PlasmidRegion.arrowhead_head,
        PlasmidRegion.arrowhead_tail,
    )


class MarkerControls(Controls[PlasmidMarker]):
    reference = True
    decode_context = (PlasmidMarker.tag_type.property_id, PlasmidMarker.value.property_id)

    def attachments(self) -> Iterator[Attachment]:
        yield self.item

    effects = affects(
        Effect.FRAME,
        PlasmidMarker.display_name,
        PlasmidMarker.marker_offset,
        PlasmidMarker.tag_type,
        PlasmidMarker.value,
    )

    def anchors_children(self, view: Selection) -> bool:
        # Relative marker captions use the ring center rather than the tick.
        return view.coords.offset(self.item) is None

    def anchor(self, view: Selection) -> Vec | None:
        return self.attached_anchor(view) or super().anchor(view)
