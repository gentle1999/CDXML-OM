"""Typed fields and relation edges consumed or produced by a component rule."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from typing import Protocol

from cdxml_om._generated._metadata import PROPERTY_METADATA
from cdxml_om._generated.models import Annotation, Color, ColorTable, Font, FontTable, ObjectTag
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.effects import Effect

COMPONENT_IDS = {kind: key for key, kind in OBJECT_BY_SPEC_ID.items()}


class Property(Protocol):
    @property
    def property_id(self) -> str: ...


class Relation(Enum):
    """Edges between parts. A member is produced by its own registered adapter."""

    SELF = auto()
    MEMBERS = auto()
    MARKERS = auto()
    RESOURCES = auto()
    LINKS = auto()
    LABELS = auto()
    RAILS = auto()
    ATTACHMENT = auto()
    DRIVER = auto()
    PEN = auto()
    PARENT = auto()
    GEOMETRY = auto()
    REPLACEMENTS = auto()
    STRUCTURE = auto()


@dataclass(frozen=True, slots=True)
class Ports:
    fields: frozenset[str]
    relations: frozenset[Relation]
    members: frozenset[str]

    def __or__(self, other: Ports) -> Ports:
        return Ports(
            self.fields | other.fields,
            self.relations | other.relations,
            self.members | other.members,
        )

    def __sub__(self, other: Ports) -> Ports:
        return Ports(
            self.fields - other.fields,
            self.relations - other.relations,
            self.members - other.members,
        )

    def intersects(self, other: Ports) -> bool:
        return (
            not self.fields.isdisjoint(other.fields)
            or not self.relations.isdisjoint(other.relations)
            or not self.members.isdisjoint(other.members)
        )

    def includes(self, required: Ports) -> bool:
        return (
            required.fields <= self.fields
            and required.members <= self.members
            and required.relations <= self.relations
        )


def ports(*items: Property | Relation, members: tuple[type[CDXMLElement], ...] = ()) -> Ports:
    fields: set[str] = set()
    relations: set[Relation] = set()
    for item in items:
        if isinstance(item, Relation):
            relations.add(item)
        else:
            key = item.property_id
            if key not in PROPERTY_METADATA:
                raise TypeError(f"unknown native field {key}")
            fields.add(key)
    children = {COMPONENT_IDS[kind] for kind in members}
    if Relation.RESOURCES in relations:
        children.update(
            (Color.__spec_id__, ColorTable.__spec_id__, Font.__spec_id__, FontTable.__spec_id__)
        )
    if Relation.MARKERS in relations:
        children.add(Annotation.__spec_id__)
    return Ports(frozenset(fields), frozenset(relations), frozenset(children))


NONE = ports()
SELF = ports(Relation.SELF)
MARKERS = ports(Relation.MARKERS, Annotation.keyword, Annotation.content)
RESOURCES = ports(Relation.RESOURCES)
FONT_LOOKUP = RESOURCES | ports(Font.id)


@dataclass(frozen=True, slots=True)
class Dependencies:
    """Declare live edges separately from reads of the retained representation.

    An action that replaces glyphs may inspect their old sizes before another
    action assigns the final run sizes. Those reads belong to the same audit
    contract but are not prerequisites on the new values.
    """

    reads: Ports
    writes: Ports
    effects: Effect
    prior: Ports = NONE

    def __post_init__(self) -> None:
        if not (self.writes.fields or self.writes.relations or self.writes.members):
            raise TypeError("a rule must declare at least one output")
        if not self.effects:
            raise TypeError("a rule must declare its layout effects")
        if self.prior - self.reads != NONE:
            raise TypeError("prior values must be included in the read contract")
        if Relation.LINKS in self.writes.relations and not self.effects & (
            Effect.TOPOLOGY | Effect.ENDPOINTS
        ):
            raise TypeError("link updates must schedule topology or endpoints")

    def consumes(self, producer: Dependencies) -> bool:
        return (self.reads - self.prior).intersects(producer.writes)

    def precedes(self, other: Dependencies) -> bool:
        """Live readers follow a producer. Readers of the previous value run first.

        Marker requests are journalled until the end of the batch, so two actions
        can inspect the retained annotations while appending independent requests.
        """
        prior = self.prior - MARKERS if Relation.MARKERS in other.prior.relations else self.prior
        return other.consumes(self) or prior.intersects(other.writes)


# Marker writers inspect retained rows before the document assigns any new IDs.
AXES = Dependencies(SELF | MARKERS, MARKERS, Effect.METADATA, prior=MARKERS)
MEMBERS = Dependencies(
    SELF | ports(Relation.MEMBERS, Relation.LINKS),
    ports(Relation.MEMBERS, Relation.LINKS, members=(ObjectTag,)),
    Effect.FRAME | Effect.TOPOLOGY,
)
