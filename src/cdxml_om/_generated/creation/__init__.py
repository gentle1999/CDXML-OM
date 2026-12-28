# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Static creation contracts. The runtime uses the XML editor directly."""

from collections.abc import Iterable, Mapping
from typing import Generic, TypeVar, Unpack, overload

from ..models import (
    AltGroup,
    Annotation,
    Arrow,
    BioShape,
    Bond,
    Border,
    BracketAttachment,
    BracketedGroup,
    ChemicalProperty,
    Color,
    ColoredMolecularArea,
    ColorTable,
    Constraint,
    CrossingBond,
    CrossReference,
    Curve,
    EmbeddedObject,
    Font,
    FontTable,
    Fragment,
    Geometry,
    GEPBand,
    GEPLane,
    GEPPlate,
    Graphic,
    Group,
    Marker,
    Node,
    ObjectTag,
    Page,
    PlasmidMap,
    PlasmidMarker,
    PlasmidRegion,
    ReactionScheme,
    ReactionStep,
    RegistryNumber,
    Represent,
    RLogic,
    RLogicItem,
    Sequence,
    SGComponent,
    SGDatum,
    Spectrum,
    Splitter,
    StoichiometryGrid,
    Table,
    TemplateGrid,
    Text,
    TextRun,
    TLCLane,
    TLCPlate,
    TLCSpot,
)
from .analysis import (
    GEPBandValues,
    GEPLaneValues,
    GEPPlateValues,
    MarkerValues,
    SpectrumValues,
    TLCLaneValues,
    TLCPlateValues,
    TLCSpotValues,
)
from .biology import (
    BioShapeValues,
    PlasmidMapValues,
    PlasmidMarkerValues,
    PlasmidRegionValues,
    SequenceValues,
)
from .document import (
    AltGroupValues,
    BorderValues,
    GroupValues,
    PageValues,
    SplitterValues,
    TableValues,
    TemplateGridValues,
)
from .drawing import (
    ArrowValues,
    ConstraintValues,
    CurveValues,
    EmbeddedObjectValues,
    GeometryValues,
    GraphicValues,
    RepresentValues,
)
from .reactions import (
    ReactionSchemeValues,
    ReactionStepValues,
    SGComponentValues,
    SGDatumValues,
    StoichiometryGridValues,
)
from .resources import ColorTableValues, ColorValues, FontTableValues, FontValues
from .structure import (
    BondValues,
    BracketAttachmentValues,
    BracketedGroupValues,
    ChemicalPropertyValues,
    ColoredMolecularAreaValues,
    CrossingBondValues,
    FragmentValues,
    NodeValues,
    RLogicItemValues,
    RLogicValues,
)
from .text import (
    AnnotationValues,
    CrossReferenceValues,
    ObjectTagValues,
    RegistryNumberValues,
    TextRunValues,
    TextValues,
)

_T = TypeVar("_T")


class Creation(Generic[_T]):
    @overload
    def create(self: "Creation[ColorTable]", **values: Unpack[ColorTableValues]) -> ColorTable: ...
    @overload
    def create(self: "Creation[Color]", **values: Unpack[ColorValues]) -> Color: ...
    @overload
    def create(self: "Creation[FontTable]", **values: Unpack[FontTableValues]) -> FontTable: ...
    @overload
    def create(self: "Creation[Font]", **values: Unpack[FontValues]) -> Font: ...
    @overload
    def create(self: "Creation[Page]", **values: Unpack[PageValues]) -> Page: ...
    @overload
    def create(self: "Creation[Group]", **values: Unpack[GroupValues]) -> Group: ...
    @overload
    def create(self: "Creation[Fragment]", **values: Unpack[FragmentValues]) -> Fragment: ...
    @overload
    def create(self: "Creation[Text]", **values: Unpack[TextValues]) -> Text: ...
    @overload
    def create(self: "Creation[TextRun]", **values: Unpack[TextRunValues]) -> TextRun: ...
    @overload
    def create(self: "Creation[Node]", **values: Unpack[NodeValues]) -> Node: ...
    @overload
    def create(self: "Creation[Bond]", **values: Unpack[BondValues]) -> Bond: ...
    @overload
    def create(self: "Creation[Graphic]", **values: Unpack[GraphicValues]) -> Graphic: ...
    @overload
    def create(self: "Creation[Arrow]", **values: Unpack[ArrowValues]) -> Arrow: ...
    @overload
    def create(self: "Creation[Curve]", **values: Unpack[CurveValues]) -> Curve: ...
    @overload
    def create(self: "Creation[AltGroup]", **values: Unpack[AltGroupValues]) -> AltGroup: ...
    @overload
    def create(
        self: "Creation[ReactionStep]", **values: Unpack[ReactionStepValues]
    ) -> ReactionStep: ...
    @overload
    def create(
        self: "Creation[ReactionScheme]", **values: Unpack[ReactionSchemeValues]
    ) -> ReactionScheme: ...
    @overload
    def create(self: "Creation[Geometry]", **values: Unpack[GeometryValues]) -> Geometry: ...
    @overload
    def create(self: "Creation[Constraint]", **values: Unpack[ConstraintValues]) -> Constraint: ...
    @overload
    def create(
        self: "Creation[TemplateGrid]", **values: Unpack[TemplateGridValues]
    ) -> TemplateGrid: ...
    @overload
    def create(self: "Creation[Spectrum]", **values: Unpack[SpectrumValues]) -> Spectrum: ...
    @overload
    def create(
        self: "Creation[EmbeddedObject]", **values: Unpack[EmbeddedObjectValues]
    ) -> EmbeddedObject: ...
    @overload
    def create(self: "Creation[Represent]", **values: Unpack[RepresentValues]) -> Represent: ...
    @overload
    def create(self: "Creation[ObjectTag]", **values: Unpack[ObjectTagValues]) -> ObjectTag: ...
    @overload
    def create(self: "Creation[Sequence]", **values: Unpack[SequenceValues]) -> Sequence: ...
    @overload
    def create(
        self: "Creation[CrossReference]", **values: Unpack[CrossReferenceValues]
    ) -> CrossReference: ...
    @overload
    def create(
        self: "Creation[RegistryNumber]", **values: Unpack[RegistryNumberValues]
    ) -> RegistryNumber: ...
    @overload
    def create(self: "Creation[Splitter]", **values: Unpack[SplitterValues]) -> Splitter: ...
    @overload
    def create(self: "Creation[Table]", **values: Unpack[TableValues]) -> Table: ...
    @overload
    def create(self: "Creation[TLCPlate]", **values: Unpack[TLCPlateValues]) -> TLCPlate: ...
    @overload
    def create(self: "Creation[TLCLane]", **values: Unpack[TLCLaneValues]) -> TLCLane: ...
    @overload
    def create(self: "Creation[TLCSpot]", **values: Unpack[TLCSpotValues]) -> TLCSpot: ...
    @overload
    def create(self: "Creation[GEPPlate]", **values: Unpack[GEPPlateValues]) -> GEPPlate: ...
    @overload
    def create(self: "Creation[GEPLane]", **values: Unpack[GEPLaneValues]) -> GEPLane: ...
    @overload
    def create(self: "Creation[GEPBand]", **values: Unpack[GEPBandValues]) -> GEPBand: ...
    @overload
    def create(self: "Creation[Marker]", **values: Unpack[MarkerValues]) -> Marker: ...
    @overload
    def create(
        self: "Creation[StoichiometryGrid]", **values: Unpack[StoichiometryGridValues]
    ) -> StoichiometryGrid: ...
    @overload
    def create(
        self: "Creation[SGComponent]", **values: Unpack[SGComponentValues]
    ) -> SGComponent: ...
    @overload
    def create(self: "Creation[SGDatum]", **values: Unpack[SGDatumValues]) -> SGDatum: ...
    @overload
    def create(self: "Creation[PlasmidMap]", **values: Unpack[PlasmidMapValues]) -> PlasmidMap: ...
    @overload
    def create(
        self: "Creation[PlasmidRegion]", **values: Unpack[PlasmidRegionValues]
    ) -> PlasmidRegion: ...
    @overload
    def create(
        self: "Creation[PlasmidMarker]", **values: Unpack[PlasmidMarkerValues]
    ) -> PlasmidMarker: ...
    @overload
    def create(
        self: "Creation[BracketedGroup]", **values: Unpack[BracketedGroupValues]
    ) -> BracketedGroup: ...
    @overload
    def create(
        self: "Creation[BracketAttachment]", **values: Unpack[BracketAttachmentValues]
    ) -> BracketAttachment: ...
    @overload
    def create(
        self: "Creation[CrossingBond]", **values: Unpack[CrossingBondValues]
    ) -> CrossingBond: ...
    @overload
    def create(self: "Creation[Border]", **values: Unpack[BorderValues]) -> Border: ...
    @overload
    def create(
        self: "Creation[ChemicalProperty]", **values: Unpack[ChemicalPropertyValues]
    ) -> ChemicalProperty: ...
    @overload
    def create(self: "Creation[BioShape]", **values: Unpack[BioShapeValues]) -> BioShape: ...
    @overload
    def create(self: "Creation[Annotation]", **values: Unpack[AnnotationValues]) -> Annotation: ...
    @overload
    def create(self: "Creation[RLogicItem]", **values: Unpack[RLogicItemValues]) -> RLogicItem: ...
    @overload
    def create(self: "Creation[RLogic]", **values: Unpack[RLogicValues]) -> RLogic: ...
    @overload
    def create(
        self: "Creation[ColoredMolecularArea]", **values: Unpack[ColoredMolecularAreaValues]
    ) -> ColoredMolecularArea: ...
    def create(self, **values: object) -> object:
        raise NotImplementedError

    @overload
    def create_many(
        self: "Creation[ColorTable]", values: Iterable[ColorTableValues]
    ) -> list[ColorTable]: ...
    @overload
    def create_many(self: "Creation[Color]", values: Iterable[ColorValues]) -> list[Color]: ...
    @overload
    def create_many(
        self: "Creation[FontTable]", values: Iterable[FontTableValues]
    ) -> list[FontTable]: ...
    @overload
    def create_many(self: "Creation[Font]", values: Iterable[FontValues]) -> list[Font]: ...
    @overload
    def create_many(self: "Creation[Page]", values: Iterable[PageValues]) -> list[Page]: ...
    @overload
    def create_many(self: "Creation[Group]", values: Iterable[GroupValues]) -> list[Group]: ...
    @overload
    def create_many(
        self: "Creation[Fragment]", values: Iterable[FragmentValues]
    ) -> list[Fragment]: ...
    @overload
    def create_many(self: "Creation[Text]", values: Iterable[TextValues]) -> list[Text]: ...
    @overload
    def create_many(
        self: "Creation[TextRun]", values: Iterable[TextRunValues]
    ) -> list[TextRun]: ...
    @overload
    def create_many(self: "Creation[Node]", values: Iterable[NodeValues]) -> list[Node]: ...
    @overload
    def create_many(self: "Creation[Bond]", values: Iterable[BondValues]) -> list[Bond]: ...
    @overload
    def create_many(
        self: "Creation[Graphic]", values: Iterable[GraphicValues]
    ) -> list[Graphic]: ...
    @overload
    def create_many(self: "Creation[Arrow]", values: Iterable[ArrowValues]) -> list[Arrow]: ...
    @overload
    def create_many(self: "Creation[Curve]", values: Iterable[CurveValues]) -> list[Curve]: ...
    @overload
    def create_many(
        self: "Creation[AltGroup]", values: Iterable[AltGroupValues]
    ) -> list[AltGroup]: ...
    @overload
    def create_many(
        self: "Creation[ReactionStep]", values: Iterable[ReactionStepValues]
    ) -> list[ReactionStep]: ...
    @overload
    def create_many(
        self: "Creation[ReactionScheme]", values: Iterable[ReactionSchemeValues]
    ) -> list[ReactionScheme]: ...
    @overload
    def create_many(
        self: "Creation[Geometry]", values: Iterable[GeometryValues]
    ) -> list[Geometry]: ...
    @overload
    def create_many(
        self: "Creation[Constraint]", values: Iterable[ConstraintValues]
    ) -> list[Constraint]: ...
    @overload
    def create_many(
        self: "Creation[TemplateGrid]", values: Iterable[TemplateGridValues]
    ) -> list[TemplateGrid]: ...
    @overload
    def create_many(
        self: "Creation[Spectrum]", values: Iterable[SpectrumValues]
    ) -> list[Spectrum]: ...
    @overload
    def create_many(
        self: "Creation[EmbeddedObject]", values: Iterable[EmbeddedObjectValues]
    ) -> list[EmbeddedObject]: ...
    @overload
    def create_many(
        self: "Creation[Represent]", values: Iterable[RepresentValues]
    ) -> list[Represent]: ...
    @overload
    def create_many(
        self: "Creation[ObjectTag]", values: Iterable[ObjectTagValues]
    ) -> list[ObjectTag]: ...
    @overload
    def create_many(
        self: "Creation[Sequence]", values: Iterable[SequenceValues]
    ) -> list[Sequence]: ...
    @overload
    def create_many(
        self: "Creation[CrossReference]", values: Iterable[CrossReferenceValues]
    ) -> list[CrossReference]: ...
    @overload
    def create_many(
        self: "Creation[RegistryNumber]", values: Iterable[RegistryNumberValues]
    ) -> list[RegistryNumber]: ...
    @overload
    def create_many(
        self: "Creation[Splitter]", values: Iterable[SplitterValues]
    ) -> list[Splitter]: ...
    @overload
    def create_many(self: "Creation[Table]", values: Iterable[TableValues]) -> list[Table]: ...
    @overload
    def create_many(
        self: "Creation[TLCPlate]", values: Iterable[TLCPlateValues]
    ) -> list[TLCPlate]: ...
    @overload
    def create_many(
        self: "Creation[TLCLane]", values: Iterable[TLCLaneValues]
    ) -> list[TLCLane]: ...
    @overload
    def create_many(
        self: "Creation[TLCSpot]", values: Iterable[TLCSpotValues]
    ) -> list[TLCSpot]: ...
    @overload
    def create_many(
        self: "Creation[GEPPlate]", values: Iterable[GEPPlateValues]
    ) -> list[GEPPlate]: ...
    @overload
    def create_many(
        self: "Creation[GEPLane]", values: Iterable[GEPLaneValues]
    ) -> list[GEPLane]: ...
    @overload
    def create_many(
        self: "Creation[GEPBand]", values: Iterable[GEPBandValues]
    ) -> list[GEPBand]: ...
    @overload
    def create_many(self: "Creation[Marker]", values: Iterable[MarkerValues]) -> list[Marker]: ...
    @overload
    def create_many(
        self: "Creation[StoichiometryGrid]", values: Iterable[StoichiometryGridValues]
    ) -> list[StoichiometryGrid]: ...
    @overload
    def create_many(
        self: "Creation[SGComponent]", values: Iterable[SGComponentValues]
    ) -> list[SGComponent]: ...
    @overload
    def create_many(
        self: "Creation[SGDatum]", values: Iterable[SGDatumValues]
    ) -> list[SGDatum]: ...
    @overload
    def create_many(
        self: "Creation[PlasmidMap]", values: Iterable[PlasmidMapValues]
    ) -> list[PlasmidMap]: ...
    @overload
    def create_many(
        self: "Creation[PlasmidRegion]", values: Iterable[PlasmidRegionValues]
    ) -> list[PlasmidRegion]: ...
    @overload
    def create_many(
        self: "Creation[PlasmidMarker]", values: Iterable[PlasmidMarkerValues]
    ) -> list[PlasmidMarker]: ...
    @overload
    def create_many(
        self: "Creation[BracketedGroup]", values: Iterable[BracketedGroupValues]
    ) -> list[BracketedGroup]: ...
    @overload
    def create_many(
        self: "Creation[BracketAttachment]", values: Iterable[BracketAttachmentValues]
    ) -> list[BracketAttachment]: ...
    @overload
    def create_many(
        self: "Creation[CrossingBond]", values: Iterable[CrossingBondValues]
    ) -> list[CrossingBond]: ...
    @overload
    def create_many(self: "Creation[Border]", values: Iterable[BorderValues]) -> list[Border]: ...
    @overload
    def create_many(
        self: "Creation[ChemicalProperty]", values: Iterable[ChemicalPropertyValues]
    ) -> list[ChemicalProperty]: ...
    @overload
    def create_many(
        self: "Creation[BioShape]", values: Iterable[BioShapeValues]
    ) -> list[BioShape]: ...
    @overload
    def create_many(
        self: "Creation[Annotation]", values: Iterable[AnnotationValues]
    ) -> list[Annotation]: ...
    @overload
    def create_many(
        self: "Creation[RLogicItem]", values: Iterable[RLogicItemValues]
    ) -> list[RLogicItem]: ...
    @overload
    def create_many(self: "Creation[RLogic]", values: Iterable[RLogicValues]) -> list[RLogic]: ...
    @overload
    def create_many(
        self: "Creation[ColoredMolecularArea]", values: Iterable[ColoredMolecularAreaValues]
    ) -> list[ColoredMolecularArea]: ...
    def create_many(self, values: Iterable[Mapping[str, object]]) -> object:
        raise NotImplementedError


__all__ = [
    "AltGroupValues",
    "AnnotationValues",
    "ArrowValues",
    "BioShapeValues",
    "BondValues",
    "BorderValues",
    "BracketAttachmentValues",
    "BracketedGroupValues",
    "ChemicalPropertyValues",
    "ColorValues",
    "ColoredMolecularAreaValues",
    "ColorTableValues",
    "ConstraintValues",
    "CrossingBondValues",
    "CrossReferenceValues",
    "CurveValues",
    "EmbeddedObjectValues",
    "FontValues",
    "FontTableValues",
    "FragmentValues",
    "GeometryValues",
    "GEPBandValues",
    "GEPLaneValues",
    "GEPPlateValues",
    "GraphicValues",
    "GroupValues",
    "MarkerValues",
    "NodeValues",
    "ObjectTagValues",
    "PageValues",
    "PlasmidMapValues",
    "PlasmidMarkerValues",
    "PlasmidRegionValues",
    "ReactionSchemeValues",
    "ReactionStepValues",
    "RegistryNumberValues",
    "RepresentValues",
    "RLogicValues",
    "RLogicItemValues",
    "SequenceValues",
    "SGComponentValues",
    "SGDatumValues",
    "SpectrumValues",
    "SplitterValues",
    "StoichiometryGridValues",
    "TableValues",
    "TemplateGridValues",
    "TextValues",
    "TextRunValues",
    "TLCLaneValues",
    "TLCPlateValues",
    "TLCSpotValues",
]
