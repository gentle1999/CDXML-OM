"""Attach reviewed DTD attributes to existing or newly inferred property definitions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import cast

from tools.schema_importer.promotion.catalog import PropertyCatalog
from tools.schema_importer.promotion.enums import EnumCatalog
from tools.schema_importer.promotion.inventory import Inventory
from tools.schema_importer.promotion.policy import (
    FieldPolicy,
    LexicalType,
    check_cdx,
    convert_default,
    set_codec,
    set_reference,
)
from tools.schema_importer.promotion.records import (
    Row,
    enum_values,
    merge_property_provenance,
    pair_key,
    provenance_entries,
)
from tools.schema_importer.promotion.sdk import SdkFact, sdk_fact


@dataclass(frozen=True, slots=True)
class Attribute:
    policy: FieldPolicy
    fact: SdkFact
    values: tuple[str, ...]
    enum_id: str | None
    enum_type: str | None
    required: bool
    default_value: object

    @classmethod
    def read(cls, pair: Row, source: Inventory, enums: EnumCatalog) -> Attribute:
        key = pair_key(pair)
        enum_id = enums.by_pair.get(key)
        return cls(
            FieldPolicy.resolve(source, key),
            sdk_fact(pair, source.facts),
            enum_values(pair),
            enum_id,
            enums.datatype(enum_id) if enum_id else None,
            bool(pair.get("required")),
            pair.get("default_value"),
        )

    def _sdk_citations(self) -> list[dict[str, str]]:
        if self.fact.source and self.fact.locator:
            return [{"source": self.fact.source, "locator": self.fact.locator}]
        return []

    def citations(self) -> list[dict[str, str]]:
        owner, xml_name = self.policy.key
        provenance = [{"source": "revvity_dtd", "locator": f"<!ATTLIST {owner} {xml_name}>"}]
        provenance.extend(self._sdk_citations())
        if owner == "b" and xml_name == "Order":
            provenance.append(
                {
                    "source": "sdk_bond_order",
                    "locator": "If this property is absent, it is treated as a single bond",
                }
            )
        for rule in (
            self.policy.measurement,
            self.policy.family,
            self.policy.lexical,
            self.policy.conflict,
            self.policy.default,
        ):
            if rule:
                provenance.extend(provenance_entries(rule.get("provenance")))
        return provenance

    def _default(self, datatype: str) -> object:
        if self.policy.default is not None:
            return self.policy.default.get("value")
        return convert_default(self.default_value, datatype, self.values)

    def _apply_mapping(self, prop: Row) -> None:
        if self.policy.conflict is None and self.fact.cdx_id is not None:
            check_cdx(prop, self.policy.key, self.fact.cdx_id, self.fact.constant)

    def reconcile(self, existing: Row) -> None:
        """Preserve established names and specific targets unless explicitly overridden."""
        policy = self.policy
        if self.enum_id is not None:
            existing["enum"] = self.enum_id
            existing["datatype"] = self.enum_type
        if self.required:
            existing["required"] = True
        else:
            existing.pop("required", None)
        if self.default_value is not None or policy.default is not None:
            existing["default"] = self._default(cast(str, existing.get("datatype", "string")))
        if policy.default is not None:
            merge_property_provenance(existing, policy.default.get("provenance"))
        if policy.alias is not None:
            existing["name"] = policy.alias
        self._apply_mapping(existing)
        inferred = None
        if self.enum_id is None and self.fact.datatype is not None:
            inferred = policy.infer(self.fact.datatype, self.values)
            if existing.get("datatype") in {None, "string"} and inferred.datatype != "string":
                existing["datatype"] = inferred.datatype
                set_codec(existing, inferred.codec)
        # A reviewed XML rule also applies when the SDK has no binary field.
        # Keep precedence identical to FieldPolicy.infer for a fresh import.
        rule = policy.family or policy.measurement
        if rule is not None:
            override = policy.infer(self.fact.datatype, self.values)
            existing["datatype"] = override.datatype
            set_codec(existing, override.codec)
            merge_property_provenance(existing, rule.get("provenance"))
        if self.fact.source and self.fact.locator:
            merge_property_provenance(existing, self._sdk_citations())
        if policy.conflict is not None:
            merge_property_provenance(existing, policy.conflict.get("provenance"))
        if policy.lexical is not None:
            existing["datatype"] = "string"
            existing.pop("codec", None)
            merge_property_provenance(existing, policy.lexical.get("provenance"))
        set_reference(existing, inferred)

    def create(self, object_id: str) -> Row:
        policy = self.policy
        owner, xml_name = policy.key
        inferred = policy.infer(self.fact.datatype, self.values)
        if policy.key == ("font", "id"):
            inferred = LexicalType("local_id", "integer")
        elif xml_name == "id" and owner in {"colortable", "fonttable"}:
            inferred = LexicalType("string", "string")
        datatype = inferred.datatype
        enum_name = self.enum_id if inferred.enumeration else None
        if enum_name is not None and self.enum_type is not None:
            datatype = self.enum_type
        default = self._default(datatype)
        if policy.key == ("b", "Order"):
            datatype, enum_name, default = "integer", "bond_order", "1"
        if xml_name == "TagType" and owner in {"objecttag", "marker", "plasmidmarker"}:
            datatype, enum_name = "string", self.enum_id
        prop: Row = {
            "id": f"dtd.{owner}.{policy.field_name}",
            "owners": [object_id],
            "name": policy.field_name,
            "xml_name": xml_name,
            "datatype": datatype,
            "status": "known",
            "provenance": self.citations(),
        }
        self._apply_mapping(prop)
        if self.required:
            prop["required"] = True
        if default is not None:
            prop["default"] = default
        if enum_name is not None:
            prop["enum"] = enum_name
            if enum_name == "bond_order":
                prop["codec"] = "bond_order"
        else:
            set_codec(prop, inferred.codec)
        set_reference(prop, inferred)
        return prop


def promote_attributes(source: Inventory, enums: EnumCatalog, catalog: PropertyCatalog) -> None:
    shared = catalog.shared_id(
        [spec_id for tag, spec_id in source.tag_to_id.items() if source.has_document_id(tag)]
    )
    for pair in source.pairs:
        item = Attribute.read(pair, source, enums)
        key = item.policy.key
        owner, name = key
        if name == "id" and source.has_document_id(owner):
            merge_property_provenance(shared, item.citations())
            catalog.bind(key, shared)
        elif (existing := catalog.existing(key)) is not None:
            with catalog.revise(key, existing):
                item.reconcile(existing)
        else:
            catalog.add(key, item.create(source.tag_to_id[owner]))
