"""Machine-readable review diff from imported evidence to canonical schema."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict

from tools.schema_compiler.index import SchemaIndex
from tools.schema_compiler.ir import ObjectSpec, PropertySpec, Schema
from tools.schema_importer.candidate import (
    CandidateDocument,
    DTDAttributeCandidate,
    DTDElementCandidate,
    SDKEntryCandidate,
)

DiffEntry = dict[str, object]


class _Review:
    """Compare raw spellings with canonical declarations, retaining source locations."""

    def __init__(self, schema: Schema) -> None:
        self.entries: list[DiffEntry] = []
        self.index = SchemaIndex(schema)
        self.objects = {obj.xml_tag: obj for obj in schema.objects}
        self.properties: dict[str, dict[str, PropertySpec]] = {}
        for obj in schema.objects:
            fields = (self.index.properties[key] for key in obj.properties)
            self.properties[obj.xml_tag] = {field.xml_name: field for field in fields}

    def _record(self, kind: str, target: str, **details: object) -> None:
        self.entries.append({"kind": kind, "target": target, **details})

    def _compare(
        self,
        target: str,
        expected: object,
        observed: object,
        source: DTDAttributeCandidate | SDKEntryCandidate,
        **details: object,
    ) -> None:
        if expected != observed:
            self._record(
                "changed",
                target,
                canonical=expected,
                candidate=observed,
                **details,
                evidence=asdict(source),
            )

    def _attribute(self, target: str, prop: PropertySpec, item: DTDAttributeCandidate) -> None:
        self._compare(target, prop.required, item.required, item, field="required")
        self._compare(
            f"{target}.default",
            None if prop.default is None else str(prop.default),
            item.default_value,
            item,
            candidate_default_kind=item.default_kind,
            interpretation="lexical comparison only; no datatype normalization applied",
        )
        enum = self.index.enums.get(prop.enum) if prop.enum is not None else None
        self._compare(
            f"{target}.enum_values",
            [value.xml_value for value in enum.values] if enum else None,
            list(item.enum_values) or None,
            item,
            interpretation="raw lexical alternatives; no enum normalization applied",
        )
        # A non-CDATA DTD type is evidence even when it spells a datatype ID.
        if item.declared_type.casefold() != "cdata":
            self._record(
                "changed",
                f"{target}.declared_type",
                canonical=prop.datatype,
                candidate=item.declared_type,
                interpretation="raw DTD declared type; no datatype mapping applied",
                evidence=asdict(item),
            )

    def _element(self, item: DTDElementCandidate, obj: ObjectSpec) -> None:
        attributes = {
            name: prop
            for name, prop in self.properties[obj.xml_tag].items()
            if prop.storage == "attribute"
        }
        source = {attribute.name: attribute for attribute in item.attributes}
        for name, attribute in source.items():
            target = f"attribute:{obj.xml_tag}.{name}"
            if name in attributes:
                self._attribute(target, attributes[name], attribute)
            else:
                self._record("added", target, evidence=asdict(attribute))
        self._missing_properties("attribute", obj.xml_tag, attributes, set(source))

        targets = {link.object_type for link in obj.children}
        children = [child.xml_tag for child in self.index.objects.values() if child.id in targets]
        if set(item.children) != set(children):
            self._record(
                "changed",
                f"children:{item.xml_name}",
                canonical=children,
                candidate=list(item.children),
                evidence=asdict(item.content_model) if item.content_model is not None else None,
            )

    def dtd(self, candidate: CandidateDocument) -> None:
        seen: set[str] = set()
        for item in candidate.dtd_elements:
            seen.add(item.xml_name)
            obj = self.objects.get(item.xml_name)
            if obj is None:
                self._record("added", f"object:{item.xml_name}", evidence=asdict(item))
            else:
                self._element(item, obj)
        self._missing_objects(seen, inventory=False)

    def _missing_objects(self, seen: set[str], *, inventory: bool) -> None:
        for tag, obj in self.objects.items():
            if tag in seen or (inventory and _namespace(obj) == "xml-only"):
                continue
            self._record("missing", f"object:{tag}", canonical_object_id=obj.id)

    def _missing_properties(
        self, kind: str, owner: str, fields: dict[str, PropertySpec], seen: set[str]
    ) -> None:
        for name, prop in fields.items():
            if name not in seen:
                self._record("missing", f"{kind}:{owner}.{name}", canonical_property_id=prop.id)

    def _cdx(self, target: str, spec: ObjectSpec | PropertySpec, item: SDKEntryCandidate) -> None:
        self._compare(
            f"{target}.cdx_id", spec.cdx_id, item.cdx_id, item, candidate_lexical=item.value_text
        )
        self._compare(f"{target}.cdx_constant", spec.cdx_constant, item.cdx_constant, item)

    def sdk(self, candidate: CandidateDocument) -> None:
        inventory = candidate.scope == "inventory"
        relation = "inventory" if inventory else "summary"
        owners: list[str] = []
        for item in candidate.sdk_entries:
            if item.relation != relation:
                continue
            tag = item.xml_name or ""
            owners.append(tag)
            obj = self.objects.get(tag)
            if obj is None:
                prefix = f"sdk:{item.namespace}" if inventory else "object"
                self._record("added", f"{prefix}:{tag or item.cdx_constant}", evidence=asdict(item))
                continue
            self._compare(
                f"namespace:{tag}", _namespace(obj), item.namespace, item, field="CDX namespace"
            )
            self._cdx(f"object:{tag}", obj, item)
        if inventory:
            self._missing_objects(set(owners), inventory=True)
        else:
            self._sdk_properties(candidate, owners)

    def _sdk_properties(self, candidate: CandidateDocument, owners: list[str]) -> None:
        observed: dict[str, set[str]] = {}
        for item in candidate.sdk_entries:
            if item.relation != "property" or item.xml_name is None:
                continue
            owner = item.owner_xml_name or ""
            observed.setdefault(owner, set()).add(item.xml_name)
            target = f"property:{owner}.{item.xml_name}"
            prop = self.properties.get(owner, {}).get(item.xml_name)
            if prop is None:
                self._record("added", target, evidence=asdict(item))
                continue
            self._cdx(target, prop, item)
            if item.type_name is not None:
                self._compare(
                    f"{target}.type_evidence",
                    prop.datatype,
                    item.type_name,
                    item,
                    interpretation="raw SDK type evidence; no normalization applied",
                )
        # A detail page can only establish omissions for its own object.
        for owner in owners:
            self._missing_properties(
                "property", owner, self.properties.get(owner, {}), observed.get(owner, set())
            )


def _namespace(obj: ObjectSpec) -> str:
    return "object" if obj.cdx_id is not None or obj.cdx_constant is not None else "xml-only"


def compare_candidate(candidate: CandidateDocument, schema: Schema) -> dict[str, object]:
    """Compare source evidence without converting its syntax into semantics."""
    review = _Review(schema)
    if candidate.source.kind == "dtd":
        review.dtd(candidate)
    else:
        review.sdk(candidate)
    review.entries.sort(key=lambda item: (str(item["kind"]), str(item["target"])))
    counts = Counter(item["kind"] for item in review.entries)
    return {
        "format": "cdxml-om-schema-diff",
        "format_version": 1,
        "candidate_source": asdict(candidate.source),
        "candidate_scope": candidate.scope,
        "canonical_schema_version": schema.version,
        "differences": review.entries,
        "summary": {key: counts[key] for key in ("added", "changed", "missing")},
    }
