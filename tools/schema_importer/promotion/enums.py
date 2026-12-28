"""Attach each DTD vocabulary to a canonical enum, preserving reviewed extensions."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import cast

from tools.schema_importer.promotion.inventory import Inventory, canonical_rows
from tools.schema_importer.promotion.records import Pair, Row, enum_values, pair_key, snake
from tools.schema_importer.promotion.sdk import sdk_fact

# Permit measured extra spellings only on their original native fields.
_EXTENSIONS = {
    ("b", "Display", "bond_display"): "DottedHydrogen",
    ("b", "Display2", "bond_display"): "DottedHydrogen",
    ("fragment", "SequenceType", "dtd.sequence_type.35f3b725"): "Biopolymer",
}


def _enum_name(values: tuple[str, ...], semantic_name: str) -> str:
    digest = hashlib.sha1("\0".join(values).encode("utf-8")).hexdigest()[:8]
    return f"dtd.{snake(semantic_name)}.{digest}"


def _pascal(value: str) -> str:
    return "".join(part[:1].upper() + part[1:] for part in snake(value).split("_"))


def _enum_member(value: str, used: set[str]) -> str:
    name = snake(value).strip("_").upper()
    if not name or name[0].isdigit():
        name = f"VALUE_{name}"
    if name in {"CLASS", "FROM", "GLOBAL", "NONLOCAL", "TRUE", "FALSE", "NONE"}:
        name = f"VALUE_{name}"
    candidate = name
    suffix = 2
    while candidate in used:
        candidate = f"{name}_{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


@dataclass(frozen=True, slots=True)
class EnumCatalog:
    definitions: dict[str, Row]
    by_pair: dict[Pair, str]

    def datatype(self, enum_id: str) -> str:
        return cast(str, self.definitions[enum_id].get("underlying_datatype", "string"))


def build_enums(source: Inventory) -> EnumCatalog:
    existing_enums = canonical_rows("enums")
    by_id = {str(item["id"]): item for item in existing_enums}
    pair_enum_ids: dict[Pair, str] = {}
    enum_type_names = cast(Row, source.overrides.get("enum_type_names", {}))
    for pair in source.pairs:
        owner, name = pair_key(pair)
        values = enum_values(pair)
        if not values or values == ("yes", "no"):
            continue
        semantic_name_raw = enum_type_names.get(name)
        semantic_name = semantic_name_raw if isinstance(semantic_name_raw, str) else _pascal(name)
        sdk_type, cdx_id, constant, source_id, source_locator = sdk_fact(pair, source.facts)
        existing_id = None
        for item in existing_enums:
            raw_values = item.get("values", [])
            if isinstance(raw_values, list):
                existing_values = tuple(
                    cast(str, cast(Row, value).get("xml_value"))
                    for value in cast(list[object], raw_values)
                )
                extra = _EXTENSIONS.get((owner, name, str(item["id"])))
                if existing_values == values or (extra and existing_values == (*values, extra)):
                    existing_id = str(item["id"])
                    # Semantic public names in the reviewed override file are
                    # stronger than provisional token-derived names from this
                    # still-unreleased generated schema.
                    if isinstance(semantic_name_raw, str):
                        item["python_name"] = semantic_name
                    break
        if existing_id is not None:
            pair_enum_ids[(owner, name)] = existing_id
            continue
        enum_id = _enum_name(values, semantic_name)
        if enum_id in by_id:
            pair_enum_ids[(owner, name)] = enum_id
            continue
        used: set[str] = set()
        value_rows = [{"name": _enum_member(value, used), "xml_value": value} for value in values]
        provenance = [
            {"source": "revvity_dtd", "locator": f"<!ATTLIST {owner} {name}> enumeration"}
        ]
        if source_id:
            provenance.append(
                {
                    "source": source_id,
                    "locator": source_locator
                    or f"SDK property mapping {constant or sdk_type or cdx_id}",
                }
            )
        by_id[enum_id] = {
            "id": enum_id,
            "python_name": semantic_name,
            "underlying_datatype": "string",
            "representation": "str",
            "status": "known",
            "provenance": provenance,
            "values": value_rows,
        }
        pair_enum_ids[(owner, name)] = enum_id
    return EnumCatalog(by_id, pair_enum_ids)
