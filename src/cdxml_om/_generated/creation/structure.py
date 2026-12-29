# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Input records for parent-scoped creation."""

from collections.abc import Sequence as InputSequence
from typing import Required, TypedDict

from cdxml_om.core.geometry import BoundingBox, Point2D, Point3D
from cdxml_om.core.models import CDXMLElement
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
from ..models import Bond, Node


class FragmentValues(TypedDict, total=False):
    number_residue_blocks: bool | None
    absolute: bool | None
    z: int | None
    weight: float | None
    sequence_type: SequenceType | None
    racemic: bool | None
    relative: bool | None
    id: int | None
    formula: str | None
    connection_order: InputSequence[CDXMLElement] | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None


class NodeValues(TypedDict, total=False):
    residue_id: int | None
    show_perspective: bool | None
    highlight_color: int | None
    bold_width: float | None
    bond_length: float | None
    show_residue_id: bool | None
    show_sequence_termini: bool | None
    abnormal_valence: bool | None
    z: int | None
    xyz: Point3D | tuple[float, float, float] | list[float] | None
    warning: str | None
    visible: bool | None
    unsaturated_bonds: UnsaturatedBonds | None
    translation: Translation | None
    superseded_by: CDXMLElement | None
    substituents_up_to: int | None
    substituents_exactly: int | None
    show_terminal_carbon_labels: bool | None
    show_non_terminal_carbon_labels: bool | None
    show_atom_stereo: bool | None
    show_atom_query: bool | None
    show_atom_number: bool | None
    show_atom_id: bool | None
    show_atom_enhanced_stereo: bool | None
    rxn_stereo: RxnStereo | None
    rxn_change: bool | None
    ring_bond_count: RingBondCount | None
    radical: Radical | None
    position: Point2D | tuple[float, float] | list[float] | None
    node_type: NodeType | None
    num_hydrogens: int | None
    needs_clean: bool | None
    margin_width: float | None
    link_count_low: int | None
    link_count_high: int | None
    line_width: float | None
    label_size: float | None
    label_font: int | None
    label_face: int | None
    label_display: LabelJustification | None
    isotopic_abundance: IsotopicAbundance | None
    isotope: int | None
    implicit_hydrogens: bool | None
    ignore_warnings: bool | None
    id: int | None
    hide_implicit_hydrogens: bool | None
    h_dot: bool | None
    h_dash: bool | None
    generic_nickname: str | None
    generic_list: GenericList | None
    node_geometry: NodeGeometry | None
    free_sites: int | None
    formula: str | None
    alpha: float | None
    external_connection_num: int | None
    external_connection_type: ExternalConnectionType | None
    enhanced_stereo_type: EnhancedStereoType | None
    enhanced_stereo_group_num: int | None
    element_list: ElementList | None
    element: int | None
    color: int | None
    charge: int | None
    bond_ordering: InputSequence[Bond | None] | None
    attachments: InputSequence[Node] | None
    atom_number: str | None
    atom_id: int | None
    as_value: NodeStereochemistry | None
    alt_group_id: CDXMLElement | None
    bgcolor: int | None


class BondValues(TypedDict, total=False):
    show_perspective: bool | None
    highlight_color: int | None
    alpha: float | None
    z: int | None
    warning: str | None
    visible: bool | None
    topology: Topology | None
    superseded_by: CDXMLElement | None
    show_bond_stereo: bool | None
    show_bond_rxn: bool | None
    show_bond_query: bool | None
    rxn_participation: RxnParticipation | None
    order: BondOrder | float | None
    margin_width: float | None
    line_width: float | None
    label_size: float | None
    label_font: int | None
    label_face: int | None
    ignore_warnings: bool | None
    id: int | None
    hash_spacing: float | None
    end_external_num: str | None
    end_attach: int | None
    end: Required[Node]
    double_position: DoublePosition | None
    display2: BondDisplay | int | None
    display: BondDisplay | int | None
    crossing_bonds_text: str | None
    crossing_bonds: InputSequence[CDXMLElement] | None
    connectivity: Connectivity | None
    color: int | None
    bs: BondStereochemistry | None
    bond_spacing_abs: float | None
    bond_spacing: float | None
    bond_length: float | None
    bond_circular_ordering: InputSequence[Bond | None] | None
    bold_width: float | None
    begin_external_num: str | None
    begin_attach: int | None
    begin: Required[Node]
    bgcolor: int | None


class BracketedGroupValues(TypedDict, total=False):
    bracketed_object_ids: InputSequence[CDXMLElement] | None
    sru_label: str | None
    repeat_count: float | None
    polymer_repeat_pattern: PolymerRepeatPattern | None
    polymer_flip_type: PolymerFlipType | None
    id: int | None
    component_order: int | None
    bracket_usage: BracketUsage | None


class BracketAttachmentValues(TypedDict, total=False):
    graphic_id: CDXMLElement | None
    id: int | None


class CrossingBondValues(TypedDict, total=False):
    bond_id: Required[Bond]
    inner_atom_id: Required[Node]
    id: int | None


class ChemicalPropertyValues(TypedDict, total=False):
    basis_objects: InputSequence[CDXMLElement] | None
    external_bonds: str | None
    positioning_type: PositioningType | None
    positioning_offset: Point2D | tuple[float, float] | list[float] | None
    positioning_angle: int | None
    name: str | None
    id: int | None
    chemical_property_type: int | None
    chemically_significant: bool | None
    chemical_property_is_active: bool | None
    chemical_property_display_id: CDXMLElement | None


class RLogicItemValues(TypedDict, total=False):
    id: int | None
    r_logic_rest_h: bool | None
    r_logic_occurrence: str | None
    r_logic_if_then_group: str | None
    r_logic_group: str | None


class RLogicValues(TypedDict, total=False):
    alpha: float | None
    z: int | None
    position: Point2D | tuple[float, float] | list[float] | None
    line_height: LineHeight | None
    id: int | None
    color: int | None
    bounding_box: BoundingBox | tuple[float, float, float, float] | list[float] | None


class ColoredMolecularAreaValues(TypedDict, total=False):
    id: int | None
    basis_objects: InputSequence[CDXMLElement] | None
    bgcolor: int | None
