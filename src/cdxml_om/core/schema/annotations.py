"""Document references in reserved, nonprinting annotation fields.

Numeric Content on any other owner or keyword remains opaque metadata.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType

from lxml import etree

from cdxml_om._generated._metadata import DATATYPE_METADATA, PROPERTY_METADATA
from cdxml_om._generated.models import (
    AltGroup,
    Annotation,
    Arrow,
    BioShape,
    Curve,
    EmbeddedObject,
    Fragment,
    GEPPlate,
    Graphic,
    Group,
    Node,
    PlasmidMap,
    Spectrum,
    Table,
    Text,
    TLCPlate,
)
from cdxml_om.core.markers import Hint

from .bindings import spec_id_for

CONTENT = Annotation.content.property_id
REFERENCE_INPUTS = frozenset((CONTENT, Annotation.keyword.property_id))
_KEY = PROPERTY_METADATA[Annotation.keyword.property_id].xml_name
_VALUE = PROPERTY_METADATA[CONTENT].xml_name
_ID = DATATYPE_METADATA["object_id"]


@dataclass(frozen=True, slots=True)
class AnnotationLink:
    owners: frozenset[str]
    targets: frozenset[str]


# A free illustration can follow another visual or a movable container.
_FOLLOWERS = frozenset(
    kind.__spec_id__
    for kind in (
        Arrow,
        BioShape,
        GEPPlate,
        Curve,
        Graphic,
        Node,
        PlasmidMap,
        Spectrum,
        Table,
        Text,
        TLCPlate,
        EmbeddedObject,
        AltGroup,
    )
)
LINKS: MappingProxyType[str, AnnotationLink] = MappingProxyType(
    {
        Hint.LEVEL: AnnotationLink(frozenset((Text.__spec_id__,)), frozenset((Node.__spec_id__,))),
        Hint.FOLLOW: AnnotationLink(
            _FOLLOWERS, _FOLLOWERS | {Fragment.__spec_id__, Group.__spec_id__}
        ),
    }
)


def annotation_link(
    element: etree.Element, *, parent: etree.Element | None = None
) -> AnnotationLink | None:
    """A staged annotation can be checked before attachment to its final owner."""
    if (link := LINKS.get(element.get(_KEY, ""))) is None:
        return None
    if parent is None:
        parent = element.getparent()
    return link if parent is not None and spec_id_for(parent) in link.owners else None


def single_link(parent: etree.Element, keyword: str) -> bool:
    """A second marker, even one without valid Content, invalidates the choice."""
    return (
        sum(
            child.get(_KEY) == keyword and spec_id_for(child) == Annotation.__spec_id__
            for child in parent
        )
        == 1
    )


def annotation_target(element: etree.Element, *, parent: etree.Element | None = None) -> int | None:
    """Only a complete, valid object ID establishes an indexed relation."""
    if annotation_link(element, parent=parent) is None:
        return None
    value = element.get(_VALUE)
    if not value or not value.isdecimal():
        return None
    try:
        key = int(value)
    except ValueError:
        return None
    if _ID.maximum is not None and key > _ID.maximum:
        return None
    return key
