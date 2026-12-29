# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Statically generated classes for the canonical CDXML schema subset."""

from __future__ import annotations

from typing import ClassVar

from cdxml_om.core.fields import (
    ChildCollection,
    Field,
    InputField,
    ReadOnlyField,
    RefField,
    RefListField,
    ResourceRefField,
)
from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.resources import BuiltinColor
from cdxml_om.core.values import ElementList, EnhancedStereoType, GenericList, LineHeight

from ..enums import (
    BondDisplay,
    BondOrder,
    BondStereochemistry,
    BracketUsage,
    Connectivity,
    DoublePosition,
    ExternalConnectionType,
    IsotopicAbundance,
    LabelJustification,
    NodeGeometry,
    NodeStereochemistry,
    NodeType,
    PolymerFlipType,
    PolymerRepeatPattern,
    PositioningType,
    Radical,
    RingBondCount,
    RxnParticipation,
    RxnStereo,
    SequenceType,
    Topology,
    Translation,
    UnsaturatedBonds,
)
from .drawing import Curve, Graphic
from .resources import Color, Font
from .text import Annotation, ObjectTag, RegistryNumber, Text, TextRun


class Fragment(CDXMLElement):
    __spec_id__: ClassVar[str] = "fragment"
    __slots__ = ()
    number_residue_blocks: Field[bool | None] = Field(property_id="chemdraw.number_residue_blocks")
    absolute: InputField[bool, None] = InputField(property_id="dtd.fragment.absolute")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    weight: Field[float | None] = Field(property_id="dtd.fragment.weight")
    sequence_type: InputField[SequenceType, None] = InputField(
        property_id="dtd.fragment.sequence_type"
    )
    racemic: InputField[bool, None] = InputField(property_id="dtd.fragment.racemic")
    relative: InputField[bool, None] = InputField(property_id="dtd.fragment.relative")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    formula: Field[str | None] = Field(property_id="dtd.fragment.formula")
    connection_order: RefListField[CDXMLElement] = RefListField(
        property_id="dtd.fragment.connection_order"
    )
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    nodes: ChildCollection[Node] = ChildCollection(
        object_type="node",
        collection_name="nodes",
    )
    bonds: ChildCollection[Bond] = ChildCollection(
        object_type="bond",
        collection_name="bonds",
    )
    texts: ChildCollection[Text] = ChildCollection(
        object_type="text",
        collection_name="texts",
    )
    graphics: ChildCollection[Graphic] = ChildCollection(
        object_type="graphic",
        collection_name="graphics",
    )
    curves: ChildCollection[Curve] = ChildCollection(
        object_type="curve",
        collection_name="curves",
    )
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )
    registry_numbers: ChildCollection[RegistryNumber] = ChildCollection(
        object_type="registry_number",
        collection_name="registry_numbers",
    )
    colored_molecular_areas: ChildCollection[ColoredMolecularArea] = ChildCollection(
        object_type="colored_molecular_area",
        collection_name="colored_molecular_areas",
    )


class Node(CDXMLElement):
    __spec_id__: ClassVar[str] = "node"
    __slots__ = ()
    residue_id: Field[int | None] = Field(property_id="chemdraw.residue_id")
    show_perspective: Field[bool | None] = Field(property_id="chemdraw.show_perspective")
    highlight_color: Field[int | None] = Field(property_id="chemdraw.highlight_color")
    highlight_color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="chemdraw.highlight_color"
    )
    bold_width: Field[float | None] = Field(property_id="dtd.CDXML.bold_width")
    bond_length: Field[float | None] = Field(property_id="dtd.CDXML.bond_length")
    show_residue_id: InputField[bool, None] = InputField(property_id="dtd.CDXML.show_residue_id")
    show_sequence_termini: InputField[bool, None] = InputField(
        property_id="dtd.CDXML.show_sequence_termini"
    )
    abnormal_valence: InputField[bool, None] = InputField(property_id="dtd.n.abnormal_valence")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    xyz: InputField[Point3D | None, tuple[float, float, float] | list[float]] = InputField(
        property_id="dtd.n.xyz"
    )
    warning: Field[str | None] = Field(property_id="dtd.t.warning")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    unsaturated_bonds: InputField[UnsaturatedBonds, None] = InputField(
        property_id="dtd.n.unsaturated_bonds"
    )
    translation: InputField[Translation, None] = InputField(property_id="dtd.n.translation")
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    substituents_up_to: Field[int | None] = Field(property_id="dtd.n.substituents_up_to")
    substituents_exactly: Field[int | None] = Field(property_id="dtd.n.substituents_exactly")
    show_terminal_carbon_labels: InputField[bool, None] = InputField(
        property_id="dtd.CDXML.show_terminal_carbon_labels"
    )
    show_non_terminal_carbon_labels: InputField[bool, None] = InputField(
        property_id="dtd.CDXML.show_non_terminal_carbon_labels"
    )
    show_atom_stereo: InputField[bool, None] = InputField(property_id="dtd.CDXML.show_atom_stereo")
    show_atom_query: InputField[bool, None] = InputField(property_id="dtd.CDXML.show_atom_query")
    show_atom_number: InputField[bool, None] = InputField(property_id="dtd.CDXML.show_atom_number")
    show_atom_id: InputField[bool, None] = InputField(property_id="dtd.n.show_atom_id")
    show_atom_enhanced_stereo: InputField[bool, None] = InputField(
        property_id="dtd.CDXML.show_atom_enhanced_stereo"
    )
    rxn_stereo: InputField[RxnStereo, None] = InputField(property_id="dtd.n.rxn_stereo")
    rxn_change: InputField[bool, None] = InputField(property_id="dtd.n.rxn_change")
    ring_bond_count: InputField[RingBondCount, None] = InputField(
        property_id="dtd.n.ring_bond_count"
    )
    radical: InputField[Radical, None] = InputField(property_id="dtd.n.radical")
    position: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="node.position"
    )
    node_type: InputField[NodeType, None] = InputField(property_id="dtd.n.node_type")
    num_hydrogens: Field[int | None] = Field(property_id="dtd.n.num_hydrogens")
    needs_clean: InputField[bool, None] = InputField(property_id="dtd.n.needs_clean")
    margin_width: Field[float | None] = Field(property_id="dtd.CDXML.margin_width")
    link_count_low: Field[int | None] = Field(property_id="dtd.n.link_count_low")
    link_count_high: Field[int | None] = Field(property_id="dtd.n.link_count_high")
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    label_size: Field[float | None] = Field(property_id="dtd.CDXML.label_size")
    label_font: Field[int | None] = Field(property_id="dtd.CDXML.label_font")
    label_font_resource: ResourceRefField[Font | None] = ResourceRefField(
        property_id="dtd.CDXML.label_font"
    )
    label_face: Field[int | None] = Field(property_id="dtd.CDXML.label_face")
    label_display: InputField[LabelJustification, None] = InputField(
        property_id="dtd.n.label_display"
    )
    isotopic_abundance: InputField[IsotopicAbundance, None] = InputField(
        property_id="dtd.n.isotopic_abundance"
    )
    isotope: InputField[int, None] = InputField(property_id="node.isotope")
    implicit_hydrogens: InputField[bool, None] = InputField(property_id="dtd.n.implicit_hydrogens")
    ignore_warnings: InputField[bool, None] = InputField(property_id="text.ignore_warnings")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    hide_implicit_hydrogens: InputField[bool, None] = InputField(
        property_id="dtd.CDXML.hide_implicit_hydrogens"
    )
    h_dot: InputField[bool, None] = InputField(property_id="dtd.n.h_dot")
    h_dash: InputField[bool, None] = InputField(property_id="dtd.n.h_dash")
    generic_nickname: Field[str | None] = Field(property_id="dtd.n.generic_nickname")
    generic_list: Field[GenericList | None] = Field(property_id="dtd.n.generic_list")
    node_geometry: InputField[NodeGeometry, None] = InputField(property_id="dtd.n.geometry")
    free_sites: Field[int | None] = Field(property_id="dtd.n.free_sites")
    formula: Field[str | None] = Field(property_id="dtd.n.formula")
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    external_connection_num: Field[int | None] = Field(property_id="dtd.n.external_connection_num")
    external_connection_type: InputField[ExternalConnectionType, None] = InputField(
        property_id="dtd.n.external_connection_type"
    )
    enhanced_stereo_type: Field[EnhancedStereoType | None] = Field(
        property_id="dtd.n.enhanced_stereo_type"
    )
    enhanced_stereo_group_num: Field[int | None] = Field(
        property_id="dtd.n.enhanced_stereo_group_num"
    )
    element_list: Field[ElementList | None] = Field(property_id="dtd.n.element_list")
    element: InputField[int, None] = InputField(property_id="node.element")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    charge: InputField[int, None] = InputField(property_id="node.charge")
    bond_ordering: RefListField[Bond | None] = RefListField(property_id="dtd.n.bond_ordering")
    attachments: RefListField[Node] = RefListField(property_id="dtd.n.attachments")
    atom_number: Field[str | None] = Field(property_id="dtd.n.atom_number")
    atom_id: Field[int | None] = Field(property_id="dtd.n.atom_id")
    as_value: InputField[NodeStereochemistry, None] = InputField(property_id="dtd.n.as_value")
    alt_group_id: RefField[CDXMLElement | None] = RefField(property_id="dtd.n.alt_group_id")
    bgcolor: Field[int | None] = Field(property_id="dtd.CDXML.bgcolor")
    bgcolor_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="dtd.CDXML.bgcolor"
    )
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )
    texts: ChildCollection[Text] = ChildCollection(
        object_type="text",
        collection_name="texts",
    )
    fragments: ChildCollection[Fragment] = ChildCollection(
        object_type="fragment",
        collection_name="fragments",
    )


class Bond(CDXMLElement):
    __spec_id__: ClassVar[str] = "bond"
    __slots__ = ()
    show_perspective: Field[bool | None] = Field(property_id="chemdraw.show_perspective")
    highlight_color: Field[int | None] = Field(property_id="chemdraw.highlight_color")
    highlight_color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="chemdraw.highlight_color"
    )
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    warning: Field[str | None] = Field(property_id="dtd.t.warning")
    visible: InputField[bool, None] = InputField(property_id="common.visible")
    topology: InputField[Topology, None] = InputField(property_id="dtd.b.topology")
    superseded_by: RefField[CDXMLElement | None] = RefField(property_id="dtd.t.superseded_by")
    show_bond_stereo: InputField[bool, None] = InputField(property_id="dtd.CDXML.show_bond_stereo")
    show_bond_rxn: InputField[bool, None] = InputField(property_id="dtd.CDXML.show_bond_rxn")
    show_bond_query: InputField[bool, None] = InputField(property_id="dtd.CDXML.show_bond_query")
    rxn_participation: InputField[RxnParticipation, None] = InputField(
        property_id="dtd.b.rxn_participation"
    )
    order: InputField[BondOrder, float | None] = InputField(property_id="bond.order")
    margin_width: Field[float | None] = Field(property_id="dtd.CDXML.margin_width")
    line_width: Field[float | None] = Field(property_id="dtd.CDXML.line_width")
    label_size: Field[float | None] = Field(property_id="dtd.CDXML.label_size")
    label_font: Field[int | None] = Field(property_id="dtd.CDXML.label_font")
    label_font_resource: ResourceRefField[Font | None] = ResourceRefField(
        property_id="dtd.CDXML.label_font"
    )
    label_face: Field[int | None] = Field(property_id="dtd.CDXML.label_face")
    ignore_warnings: InputField[bool, None] = InputField(property_id="text.ignore_warnings")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    hash_spacing: Field[float | None] = Field(property_id="dtd.CDXML.hash_spacing")
    end_external_num: Field[str | None] = Field(property_id="dtd.b.end_external_num")
    end_attach: Field[int | None] = Field(property_id="dtd.b.end_attach")
    end: RefField[Node] = RefField(property_id="bond.end")
    double_position: Field[DoublePosition | None] = Field(property_id="dtd.b.double_position")
    display2: InputField[BondDisplay, int | None] = InputField(property_id="dtd.b.display2")
    display: InputField[BondDisplay, int | None] = InputField(property_id="bond.display")
    crossing_bonds_text: Field[str | None] = Field(property_id="dtd.b.crossing_bondss")
    crossing_bonds: RefListField[CDXMLElement] = RefListField(property_id="dtd.b.crossing_bonds")
    connectivity: InputField[Connectivity, None] = InputField(property_id="dtd.b.connectivity")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    bs: InputField[BondStereochemistry, None] = InputField(property_id="dtd.b.bs")
    bond_spacing_abs: Field[float | None] = Field(property_id="dtd.CDXML.bond_spacing_abs")
    bond_spacing: Field[float | None] = Field(property_id="dtd.CDXML.bond_spacing")
    bond_length: Field[float | None] = Field(property_id="dtd.CDXML.bond_length")
    bond_circular_ordering: RefListField[Bond | None] = RefListField(
        property_id="dtd.b.bond_circular_ordering"
    )
    bold_width: Field[float | None] = Field(property_id="dtd.CDXML.bold_width")
    begin_external_num: Field[str | None] = Field(property_id="dtd.b.begin_external_num")
    begin_attach: Field[int | None] = Field(property_id="dtd.b.begin_attach")
    begin: RefField[Node] = RefField(property_id="bond.begin")
    bgcolor: Field[int | None] = Field(property_id="dtd.CDXML.bgcolor")
    bgcolor_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="dtd.CDXML.bgcolor"
    )
    object_tags: ChildCollection[ObjectTag] = ChildCollection(
        object_type="object_tag",
        collection_name="object_tags",
    )
    annotations: ChildCollection[Annotation] = ChildCollection(
        object_type="annotation",
        collection_name="annotations",
    )


class BracketedGroup(CDXMLElement):
    __spec_id__: ClassVar[str] = "bracketed_group"
    __slots__ = ()
    bracketed_object_ids: RefListField[CDXMLElement] = RefListField(
        property_id="dtd.bracketedgroup.bracketed_object_i_ds"
    )
    sru_label: Field[str | None] = Field(property_id="dtd.bracketedgroup.sru_label")
    repeat_count: Field[float | None] = Field(property_id="dtd.bracketedgroup.repeat_count")
    polymer_repeat_pattern: Field[PolymerRepeatPattern | None] = Field(
        property_id="dtd.graphic.polymer_repeat_pattern"
    )
    polymer_flip_type: Field[PolymerFlipType | None] = Field(
        property_id="dtd.graphic.polymer_flip_type"
    )
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    component_order: Field[int | None] = Field(property_id="dtd.bracketedgroup.component_order")
    bracket_usage: Field[BracketUsage | None] = Field(property_id="dtd.graphic.bracket_usage")
    bracket_attachments: ChildCollection[BracketAttachment] = ChildCollection(
        object_type="bracket_attachment",
        collection_name="bracket_attachments",
    )
    bracketed_groups: ChildCollection[BracketedGroup] = ChildCollection(
        object_type="bracketed_group",
        collection_name="bracketed_groups",
    )


class BracketAttachment(CDXMLElement):
    __spec_id__: ClassVar[str] = "bracket_attachment"
    __slots__ = ()
    graphic_id: RefField[CDXMLElement | None] = RefField(
        property_id="dtd.bracketattachment.graphic_id"
    )
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    crossing_bonds: ChildCollection[CrossingBond] = ChildCollection(
        object_type="crossing_bond",
        collection_name="crossing_bonds",
    )


class CrossingBond(CDXMLElement):
    __spec_id__: ClassVar[str] = "crossing_bond"
    __slots__ = ()
    bond_id: RefField[Bond] = RefField(property_id="dtd.crossingbond.bond_id")
    inner_atom_id: RefField[Node] = RefField(property_id="dtd.crossingbond.inner_atom_id")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")


class ChemicalProperty(CDXMLElement):
    __spec_id__: ClassVar[str] = "chemical_property"
    __slots__ = ()
    basis_objects: RefListField[CDXMLElement] = RefListField(
        property_id="dtd.geometry.basis_objects"
    )
    external_bonds: Field[str | None] = Field(property_id="dtd.chemicalproperty.external_bonds")
    positioning_type: InputField[PositioningType, None] = InputField(
        property_id="dtd.objecttag.positioning_type"
    )
    positioning_offset: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="dtd.objecttag.positioning_offset"
    )
    positioning_angle: Field[int | None] = Field(property_id="dtd.objecttag.positioning_angle")
    name: Field[str | None] = Field(property_id="dtd.CDXML.name")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    chemical_property_type: Field[int | None] = Field(
        property_id="dtd.chemicalproperty.chemical_property_type"
    )
    chemically_significant: InputField[bool, None] = InputField(
        property_id="dtd.chemicalproperty.chemically_significant"
    )
    chemical_property_is_active: InputField[bool, None] = InputField(
        property_id="dtd.chemicalproperty.chemical_property_is_active"
    )
    chemical_property_display_id: RefField[CDXMLElement | None] = RefField(
        property_id="dtd.chemicalproperty.chemical_property_display_id"
    )


class RLogicItem(CDXMLElement):
    __spec_id__: ClassVar[str] = "rlogic_item"
    __slots__ = ()
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    r_logic_rest_h: InputField[bool, None] = InputField(property_id="dtd.rlogicitem.r_logic_rest_h")
    r_logic_occurrence: Field[str | None] = Field(property_id="dtd.rlogicitem.r_logic_occurrence")
    r_logic_if_then_group: Field[str | None] = Field(
        property_id="dtd.rlogicitem.r_logic_if_then_group"
    )
    r_logic_group: Field[str | None] = Field(property_id="dtd.rlogicitem.r_logic_group")


class RLogic(CDXMLElement):
    __spec_id__: ClassVar[str] = "rlogic"
    __slots__ = ()
    alpha: Field[float | None] = Field(property_id="dtd.CDXML.alpha")
    z: Field[int | None] = Field(property_id="dtd.page.z")
    position: InputField[Point2D | None, tuple[float, float] | list[float]] = InputField(
        property_id="node.position"
    )
    line_height: Field[LineHeight | None] = Field(property_id="dtd.t.line_height")
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    color: Field[int | None] = Field(property_id="text_run.color")
    color_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="text_run.color"
    )
    bounding_box: InputField[
        BoundingBox | None, tuple[float, float, float, float] | list[float]
    ] = InputField(property_id="geometry.bounding_box")
    runs: ChildCollection[TextRun] = ChildCollection(
        object_type="text_run",
        collection_name="runs",
    )
    r_logic_items: ChildCollection[RLogicItem] = ChildCollection(
        object_type="rlogic_item",
        collection_name="r_logic_items",
    )


class ColoredMolecularArea(CDXMLElement):
    __spec_id__: ClassVar[str] = "colored_molecular_area"
    __slots__ = ()
    id: ReadOnlyField[int | None] = ReadOnlyField(property_id="common.id")
    basis_objects: RefListField[CDXMLElement] = RefListField(
        property_id="dtd.geometry.basis_objects"
    )
    bgcolor: Field[int | None] = Field(property_id="dtd.CDXML.bgcolor")
    bgcolor_resource: ResourceRefField[Color | BuiltinColor | None] = ResourceRefField(
        property_id="dtd.CDXML.bgcolor"
    )
