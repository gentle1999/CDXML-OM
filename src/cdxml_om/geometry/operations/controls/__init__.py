"""One adapter per control convention, shared by reads, writes and layout."""

from __future__ import annotations

from cdxml_om._generated.models import (
    Annotation,
    Arrow,
    BioShape,
    Bond,
    Border,
    CDXMLRoot,
    ColoredMolecularArea,
    Curve,
    EmbeddedObject,
    Font,
    Fragment,
    GEPBand,
    GEPPlate,
    Graphic,
    Group,
    Node,
    ObjectTag,
    Page,
    PlasmidMap,
    PlasmidMarker,
    PlasmidRegion,
    Spectrum,
    Table,
    Text,
    TextRun,
    TLCLane,
    TLCPlate,
    TLCSpot,
)
from cdxml_om.core.models import CDXMLElement

from ..._registry import controls_for
from .common import (
    AnnotationControls,
    ContainerControls,
    Controls,
    DocumentControls,
    FontControls,
    PageControls,
)
from .defaults import DefaultConsumers
from .diagrams import (
    BorderControls,
    GelPlateControls,
    LaneControls,
    MapControls,
    MarkerControls,
    PlateControls,
    RegionControls,
    SpectrumControls,
    SpotControls,
    TableControls,
)
from .drawings import BioShapeControls, CurveControls, ImageControls, ShaftControls
from .effects import Effect
from .labels import RunControls, TagControls, TextControls, place_caption
from .molecules import AreaControls, AtomControls, BondControls

controls_for.register(CDXMLElement, Controls)
controls_for.register(Page, PageControls)
controls_for.register(CDXMLRoot, DocumentControls)
controls_for.register(Annotation, AnnotationControls)
controls_for.register(Font, FontControls)
controls_for.register(TextRun, RunControls)
controls_for.register(Border, BorderControls)
controls_for.register(Spectrum, SpectrumControls)
controls_for.register(PlasmidRegion, RegionControls)
controls_for.register(TLCLane, LaneControls)
controls_for.register(Group, ContainerControls)
controls_for.register(Fragment, ContainerControls)
controls_for.register(Node, AtomControls)
controls_for.register(Bond, BondControls)
controls_for.register(ColoredMolecularArea, AreaControls)
controls_for.register(Curve, CurveControls)
controls_for.register(Arrow, ShaftControls)
controls_for.register(Graphic, ShaftControls)
controls_for.register(BioShape, BioShapeControls)
controls_for.register(EmbeddedObject, ImageControls)
controls_for.register(Text, TextControls)
controls_for.register(ObjectTag, TagControls)
controls_for.register(Table, TableControls)
controls_for.register(PlasmidMap, MapControls)
controls_for.register(PlasmidMarker, MarkerControls)
controls_for.register(TLCPlate, PlateControls)
controls_for.register(GEPPlate, GelPlateControls)
controls_for.register(TLCSpot, SpotControls)
controls_for.register(GEPBand, SpotControls)

_ADAPTERS: dict[type[CDXMLElement], type[Controls[CDXMLElement]]] = {
    model: adapter
    for model, adapter in controls_for.registry.items()
    if isinstance(adapter, type) and issubclass(adapter, Controls)
}
INHERITANCE = {
    model: adapter.inheritance
    for model, adapter in _ADAPTERS.items()
    if adapter.inheritance is not None
}
PARAMETERS = {model: adapter.parameters(model) for model, adapter in _ADAPTERS.items()}
CONTEXTS = {
    model: adapter.decode_context for model, adapter in _ADAPTERS.items() if adapter.decode_context
}
METADATA_ONLY = frozenset(model for model, adapter in _ADAPTERS.items() if adapter.metadata_only)
DEFAULT_CONSUMERS = DefaultConsumers(_ADAPTERS)

# Query only registered adapters with restricted turns during group preflight.
RESTRICTED_ROTATIONS: tuple[type[CDXMLElement], ...] = tuple(
    model
    for model, adapter in _ADAPTERS.items()
    if adapter.check_rotation is not Controls.check_rotation
)

__all__ = [
    "DEFAULT_CONSUMERS",
    "RESTRICTED_ROTATIONS",
    "INHERITANCE",
    "PARAMETERS",
    "CONTEXTS",
    "METADATA_ONLY",
    "Effect",
    "TextControls",
    "CurveControls",
    "TableControls",
    "controls_for",
    "place_caption",
]
