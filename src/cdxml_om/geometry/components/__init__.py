"""Local frames, numerical outlines and label placements for compound diagrams."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeAlias

from cdxml_om._generated.models import (
    BioShape,
    GEPPlate,
    Page,
    PlasmidMap,
    Spectrum,
    Table,
    TLCPlate,
)

from ..style import DrawingStyle
from .bioshape import BioDrawing, bio_geometry
from .gel import GelDrawing, gel_geometry
from .plasmid import PlasmidDrawing, plasmid_geometry
from .spectrum import SpectrumDrawing, spectrum_geometry
from .table import TableDrawing, table_geometry
from .tlc import PlateDrawing, plate_geometry

Component: TypeAlias = BioShape | GEPPlate | PlasmidMap | Spectrum | Table | TLCPlate


Diagram: TypeAlias = (
    BioDrawing | GelDrawing | PlasmidDrawing | SpectrumDrawing | TableDrawing | PlateDrawing
)


def component_geometry(
    item: Component, style: DrawingStyle, visit: Callable[[Page], None] | None = None
) -> Diagram | None:
    if isinstance(item, BioShape):
        return bio_geometry(item, style)
    if isinstance(item, GEPPlate):
        return gel_geometry(item, style)
    if isinstance(item, PlasmidMap):
        return plasmid_geometry(item, style)
    if isinstance(item, Spectrum):
        return spectrum_geometry(item, style)
    if isinstance(item, Table):
        return table_geometry(item, style, visit)
    return plate_geometry(item, style)
