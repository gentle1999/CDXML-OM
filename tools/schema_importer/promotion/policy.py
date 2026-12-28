"""Resolve a field once using reviewed overrides, DTD enumerations and SDK types."""

from __future__ import annotations

from dataclasses import dataclass
from typing import cast

from tools.schema_importer.common import CANONICAL_ROOT
from tools.schema_importer.errors import ImporterError
from tools.schema_importer.promotion.inventory import Inventory
from tools.schema_importer.promotion.records import (
    Pair,
    Row,
    snake,
    tag_key,
)


def convert_default(value: object, datatype: str, enum_values: tuple[str, ...]) -> object:
    if value is None:
        return None
    if enum_values == ("yes", "no"):
        return value == "yes"
    if datatype in {"integer", "object_id", "local_id"}:
        try:
            return int(cast(str, value))
        except (TypeError, ValueError):
            return value
    if datatype == "float":
        try:
            return float(cast(str, value))
        except (TypeError, ValueError):
            return value
    return value


@dataclass(frozen=True, slots=True)
class LexicalType:
    datatype: str
    codec: str
    reference: str | None = None
    many: bool = False
    enumeration: bool = False


_SDK_TYPES = {
    "CDXBoolean": LexicalType("boolean", "bool"),
    "CDXBooleanImplied": LexicalType("boolean", "bool"),
    "CDXCoordinate": LexicalType("float", "float"),
    "FLOAT64": LexicalType("float", "float"),
    "CDXPoint2D": LexicalType("point_2d", "point_2d"),
    "CDXPoint3D": LexicalType("point_3d", "point_3d"),
    "CDXRectangle": LexicalType("bounding_box", "bounding_box"),
    "CDXCurvePoints": LexicalType("curve_points_2d", "curve_points2d"),
    "CDXCurvePoints3D": LexicalType("curve_points_3d", "curve_points3d"),
    "INT16ListWithCounts": LexicalType("integer_list", "uint16_list"),
    "CDXElementList": LexicalType("element_list", "element_list"),
    "CDXGenericList": LexicalType("generic_list", "generic_list"),
}


def _mapping(raw: object) -> Row | None:
    return cast(Row, raw) if isinstance(raw, dict) else None


@dataclass(frozen=True, slots=True)
class FieldPolicy:
    key: Pair
    alias: str | None
    family: Row | None
    measurement: Row | None
    lexical: Row | None
    default: Row | None
    conflict: Row | None
    target: str | None
    contextual: bool

    @classmethod
    def resolve(cls, source: Inventory, pair: Pair) -> FieldPolicy:
        owner, name = pair
        key = tag_key(owner, name)

        def table(section: str) -> Row:
            return cast(Row, source.overrides.get(section, {}))

        alias = table("field_aliases").get(key, table("global_field_aliases").get(name))
        family = table("property_type_families")
        measurement = table("measurement_fields").get(key)
        if measurement is None:
            measurement = table("measurement_property_families").get(name)
        target = table("reference_targets").get(key)
        return cls(
            key=pair,
            alias=alias if isinstance(alias, str) else None,
            family=_mapping(family.get(key, family.get(name))),
            measurement=_mapping(measurement),
            lexical=_mapping(table("lexical_string_fields").get(key)),
            default=_mapping(table("property_defaults").get(name)),
            conflict=source.conflicts.get(key),
            target=target if isinstance(target, str) else None,
            contextual=key in cast(list[str], source.overrides.get("contextual_value_fields", [])),
        )

    @property
    def field_name(self) -> str:
        return self.alias or snake(self.key[1])

    def infer(self, sdk_type: str | None, values: tuple[str, ...] = ()) -> LexicalType:
        if self.lexical is not None:
            return LexicalType("string", "string")
        if self.family is not None:
            return LexicalType(
                cast(str, self.family.get("datatype", "string")),
                cast(str, self.family.get("codec", "string")),
            )
        if self.measurement is not None:
            return LexicalType(
                cast(str, self.measurement.get("datatype", "float")),
                cast(str, self.measurement.get("codec", "float")),
            )
        if values == ("yes", "no"):
            return LexicalType("boolean", "bool")
        if values:
            return LexicalType("string", "enum", enumeration=True)
        if sdk_type in {"CDXObjectID", "CDXObjectIDArray", "CDXObjectIDArrayWithCounts"}:
            target = self.target or ("node" if self.key == ("n", "Attachments") else "*")
            return LexicalType(
                "object_id", "object_id", reference=target, many=sdk_type != "CDXObjectID"
            )
        if sdk_type == "varies" and self.contextual:
            return LexicalType("object_tag_value", "object_tag_value")
        if sdk_type in {"INT8", "INT16", "INT32", "UINT8", "UINT16", "UINT32"}:
            return LexicalType("integer", "integer")
        return _SDK_TYPES.get(sdk_type or "", LexicalType("string", "string"))


# Leave the basic scalar or coordinate codec implicit as in the canonical YAML.
_IMPLICIT_CODECS = {"integer", "string", "float", "bool", "point_2d", "point_3d", "bounding_box"}


def set_codec(prop: Row, codec: str) -> None:
    if codec in _IMPLICIT_CODECS:
        prop.pop("codec", None)
    else:
        prop["codec"] = codec


def set_reference(prop: Row, inferred: LexicalType | None) -> None:
    """Store ID targets separately from their scalar or whitespace-list syntax."""
    previous = prop.get("reference")
    if inferred is not None and inferred.reference is not None:
        target = inferred.reference
        if target == "*" and isinstance(previous, str):
            target = previous
        many = inferred.many
    elif isinstance(previous, str):
        target = previous
        many = bool(prop.get("reference_many", False))
    else:
        return
    prop["datatype"] = "object_id"
    prop["reference"] = target
    prop["reference_many"] = many
    prop["cardinality"] = "many" if many else "one"
    if many:
        prop["codec"] = "object_id_list"
    else:
        prop.pop("codec", None)


def check_cdx(prop: Row, key: Pair, cdx_id: int, constant: str | None) -> None:
    if prop.get("cdx_id") not in {None, cdx_id} or prop.get("cdx_constant") not in {None, constant}:
        raise ImporterError(
            "FULL_SCHEMA_SDK_CONFLICT",
            f"{tag_key(*key)} conflicts with canonical SDK mapping",
            str(CANONICAL_ROOT / "properties.yaml"),
        )
    prop["cdx_id"] = cdx_id
    prop["cdx_constant"] = constant
