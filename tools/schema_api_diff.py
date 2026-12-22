"""Compare public APIs from canonical schema snapshots or check pinned DTD bytes."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from tools.schema_compiler.errors import SchemaError
from tools.schema_compiler.ir import (
    ContentModelSpec,
    DatatypeSpec,
    EnumSpec,
    EnumValueSpec,
    ObjectSpec,
    PropertySpec,
    ReferenceSpec,
    ResourceReferenceSpec,
    Schema,
)
from tools.schema_compiler.loader import load_schema
from tools.schema_compiler.sources import SOURCES
from tools.schema_compiler.validate import validate_schema

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_CANONICAL_FILES = ("objects.yaml", "properties.yaml", "datatypes.yaml", "enums.yaml")
_LOCK_PATH = Path("schema/schema.lock.json")
_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")


class SchemaApiDiffError(RuntimeError):
    """Raised when a snapshot or pinned upstream source cannot be checked."""


@dataclass(frozen=True, slots=True)
class SchemaChange:
    """One stable, machine-readable change to the generated public API."""

    kind: str
    path: str
    breaking: bool
    before: object | None = None
    after: object | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "path": self.path,
            "breaking": self.breaking,
            "before": self.before,
            "after": self.after,
        }


@dataclass(frozen=True, slots=True)
class SchemaApiDiff:
    """A comparison result that can be rendered as text or JSON."""

    before_version: int
    after_version: int
    changes: tuple[SchemaChange, ...]

    @property
    def breaking_count(self) -> int:
        return sum(change.breaking for change in self.changes)

    def as_dict(self) -> dict[str, object]:
        return {
            "format": "cdxml-om-schema-api-diff",
            "format_version": 1,
            "before_schema_version": self.before_version,
            "after_schema_version": self.after_version,
            "summary": {
                "total": len(self.changes),
                "breaking": self.breaking_count,
                "additive": len(self.changes) - self.breaking_count,
            },
            "changes": [change.as_dict() for change in self.changes],
        }

    def to_json(self) -> str:
        return json.dumps(self.as_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"

    def to_text(self) -> str:
        lines = [
            f"Schema API diff: version {self.before_version} -> {self.after_version}; "
            f"{len(self.changes)} change(s), {self.breaking_count} breaking"
        ]
        if not self.changes:
            lines.append("No public API changes.")
            return "\n".join(lines) + "\n"
        for change in self.changes:
            marker = "BREAKING" if change.breaking else "ADDITIVE"
            lines.append(f"- {marker} {change.kind} {change.path}")
            if change.before is not None or change.after is not None:
                lines.append(f"  before: {change.before!r}")
                lines.append(f"  after:  {change.after!r}")
        return "\n".join(lines) + "\n"


def _canonical_directory(snapshot: Path) -> Path:
    resolved = snapshot.expanduser().resolve()
    candidates = (resolved / "schema" / "canonical", resolved / "canonical", resolved)
    for candidate in candidates:
        if all((candidate / filename).is_file() for filename in _CANONICAL_FILES):
            return candidate
    raise SchemaApiDiffError(
        f"{snapshot} must be a project root, schema directory, or canonical schema directory"
    )


def load_schema_snapshot(snapshot: Path) -> Schema:
    """Load and validate a project root or a directory containing canonical YAML files."""
    canonical = _canonical_directory(snapshot)
    try:
        with tempfile.TemporaryDirectory(prefix="cdxml-om-api-diff-") as temporary:
            root = Path(temporary)
            destination = root / "schema" / "canonical"
            destination.mkdir(parents=True)
            for filename in _CANONICAL_FILES:
                shutil.copyfile(canonical / filename, destination / filename)
            schema = load_schema(root)
    except (OSError, SchemaError) as exc:
        raise SchemaApiDiffError(f"could not load schema snapshot {snapshot}: {exc}") from exc
    issues = validate_schema(schema)
    if issues:
        details = "; ".join(str(issue) for issue in issues)
        raise SchemaApiDiffError(f"schema snapshot {snapshot} is invalid: {details}")
    return schema


def _object_summary(item: ObjectSpec) -> dict[str, object]:
    return {
        "id": item.id,
        "python_name": item.python_name,
        "xml_tag": item.xml_tag,
        "id_scope": item.id_scope,
        "content_model": _content_model_summary(item.content_model),
    }


def _content_model_summary(content_model: ContentModelSpec | None) -> dict[str, object] | None:
    """Return the recursive DTD content model in deterministic JSON-compatible form."""
    if content_model is None:
        return None
    return {
        "kind": content_model.kind,
        "occurrence": content_model.occurrence,
        "name": content_model.name,
        "children": [_content_model_summary(child) for child in content_model.children],
    }


def _resource_reference_summary(
    resource_reference: ResourceReferenceSpec | None,
) -> dict[str, object] | None:
    if resource_reference is None:
        return None
    return {
        "field_name": resource_reference.field_name,
        "target": resource_reference.target,
        "scope": resource_reference.scope,
        "selector": resource_reference.selector,
        "index_offset": resource_reference.index_offset,
    }


def _reference_summary(reference: ReferenceSpec | None) -> dict[str, object] | None:
    if reference is None:
        return None
    return {
        "target_type": reference.target_type,
        "many": reference.many,
        "null_sentinel": reference.null_sentinel,
    }


def _field_summary(item: PropertySpec) -> dict[str, object]:
    return {
        "id": item.id,
        "name": item.name,
        "xml_name": item.xml_name,
        "storage": item.storage,
        "datatype": item.datatype,
        "codec": item.codec,
        "required": item.required,
        "default": item.default,
        "cardinality": item.cardinality,
        "enum": item.enum,
        "reference": _reference_summary(item.reference),
        "resource_reference": _resource_reference_summary(item.resource_reference),
    }


def _enum_value_summary(item: EnumValueSpec) -> dict[str, object]:
    return {"name": item.name, "xml_value": item.xml_value, "cdx_value": item.cdx_value}


def _effective_field_type(
    prop: PropertySpec,
    *,
    datatype_by_id: dict[str, DatatypeSpec],
    enum_by_id: dict[str, EnumSpec],
    object_by_id: dict[str, ObjectSpec],
) -> dict[str, object]:
    """Describe the generated Python type and its schema-backed runtime codec."""
    reference = prop.reference
    if reference is not None:
        python_type = (
            "CDXMLElement"
            if reference.target_type == "*"
            else object_by_id[reference.target_type].python_name
        )
        if reference.many:
            item_type = (
                f"{python_type} | None" if reference.null_sentinel is not None else python_type
            )
            python_type = f"tuple[{item_type}, ...]"
        codec: str | None = None
        datatype: dict[str, object] | None = None
        enum_name: str | None = None
    elif prop.enum is not None:
        enum = enum_by_id[prop.enum]
        python_type = enum.python_name
        codec = None
        datatype = None
        enum_name = enum.python_name
    else:
        datatype_spec = datatype_by_id[prop.datatype]
        python_type = datatype_spec.python_type
        codec = prop.codec or datatype_spec.codec
        datatype = {
            "id": datatype_spec.id,
            "python_type": datatype_spec.python_type,
            "kind": datatype_spec.kind,
            "codec": datatype_spec.codec,
            "minimum": datatype_spec.minimum,
            "maximum": datatype_spec.maximum,
        }
        enum_name = None
    if not prop.required and prop.default is None and not (reference and reference.many):
        python_type = f"{python_type} | None"
    return {
        "python_type": python_type,
        "storage": prop.storage,
        "datatype": datatype,
        "codec": codec,
        "enum": enum_name,
        "reference": _reference_summary(reference),
    }


def compare_schemas(before: Schema, after: Schema) -> SchemaApiDiff:
    """Report public model, field, collection, reference, and enum changes by stable IDs."""
    changes: list[SchemaChange] = []
    if before.version != after.version:
        changes.append(
            SchemaChange(
                "schema-version-changed",
                "schema.version",
                False,
                before.version,
                after.version,
            )
        )

    old_objects = {item.id: item for item in before.objects}
    new_objects = {item.id: item for item in after.objects}
    for object_id in sorted(old_objects.keys() - new_objects.keys()):
        old_object = old_objects[object_id]
        changes.append(
            SchemaChange("class-removed", f"objects/{object_id}", True, _object_summary(old_object))
        )
    for object_id in sorted(new_objects.keys() - old_objects.keys()):
        new_object = new_objects[object_id]
        changes.append(
            SchemaChange(
                "class-added",
                f"objects/{object_id}",
                False,
                after=_object_summary(new_object),
            )
        )

    for object_id in sorted(old_objects.keys() & new_objects.keys()):
        old_object = old_objects[object_id]
        new_object = new_objects[object_id]
        path = f"objects/{object_id}"
        if old_object.python_name != new_object.python_name:
            changes.append(
                SchemaChange(
                    "class-renamed",
                    f"{path}/python_name",
                    True,
                    old_object.python_name,
                    new_object.python_name,
                )
            )
        if old_object.xml_tag != new_object.xml_tag:
            changes.append(
                SchemaChange(
                    "xml-tag-changed",
                    f"{path}/xml_tag",
                    True,
                    old_object.xml_tag,
                    new_object.xml_tag,
                )
            )
        if old_object.id_scope != new_object.id_scope:
            changes.append(
                SchemaChange(
                    "id-scope-changed",
                    f"{path}/id_scope",
                    True,
                    old_object.id_scope,
                    new_object.id_scope,
                )
            )
        old_content_model = _content_model_summary(old_object.content_model)
        new_content_model = _content_model_summary(new_object.content_model)
        if old_content_model != new_content_model:
            if old_content_model is None:
                kind = "content-model-added"
            elif new_content_model is None:
                kind = "content-model-removed"
            else:
                kind = "content-model-changed"
            changes.append(
                SchemaChange(
                    kind,
                    f"{path}/content_model",
                    True,
                    old_content_model,
                    new_content_model,
                )
            )
        old_children = {child.object_type: child for child in old_object.children}
        new_children = {child.object_type: child for child in new_object.children}
        for child_type in sorted(old_children.keys() - new_children.keys()):
            child = old_children[child_type]
            changes.append(
                SchemaChange(
                    "collection-removed",
                    f"{path}/collections/{child_type}",
                    True,
                    child.collection_name,
                )
            )
        for child_type in sorted(new_children.keys() - old_children.keys()):
            child = new_children[child_type]
            changes.append(
                SchemaChange(
                    "collection-added",
                    f"{path}/collections/{child_type}",
                    child.min_occurs > 0,
                    after=child.collection_name,
                )
            )
        for child_type in sorted(old_children.keys() & new_children.keys()):
            old_child = old_children[child_type]
            new_child = new_children[child_type]
            if old_child.collection_name != new_child.collection_name:
                changes.append(
                    SchemaChange(
                        "collection-renamed",
                        f"{path}/collections/{child_type}",
                        True,
                        old_child.collection_name,
                        new_child.collection_name,
                    )
                )
            old_cardinality = (old_child.min_occurs, old_child.max_occurs)
            new_cardinality = (new_child.min_occurs, new_child.max_occurs)
            if old_cardinality != new_cardinality:
                changes.append(
                    SchemaChange(
                        "collection-cardinality-changed",
                        f"{path}/collections/{child_type}/cardinality",
                        True,
                        old_cardinality,
                        new_cardinality,
                    )
                )

    old_properties = {item.id: item for item in before.properties}
    new_properties = {item.id: item for item in after.properties}
    datatype_by_id = {item.id: item for item in before.datatypes}
    enum_by_id = {item.id: item for item in before.enums}
    object_by_id = {item.id: item for item in before.objects}
    after_datatype_by_id = {item.id: item for item in after.datatypes}
    after_enum_by_id = {item.id: item for item in after.enums}
    after_object_by_id = {item.id: item for item in after.objects}
    for property_id in sorted(old_properties.keys() | new_properties.keys()):
        old_property = old_properties.get(property_id)
        new_property = new_properties.get(property_id)
        old_owners: set[str] = set(old_property.owners) if old_property is not None else set()
        new_owners: set[str] = set(new_property.owners) if new_property is not None else set()
        for owner_id in sorted(old_owners - new_owners):
            assert old_property is not None
            changes.append(
                SchemaChange(
                    "field-removed",
                    f"objects/{owner_id}/fields/{property_id}",
                    True,
                    _field_summary(old_property),
                )
            )
        for owner_id in sorted(new_owners - old_owners):
            assert new_property is not None
            changes.append(
                SchemaChange(
                    "field-added",
                    f"objects/{owner_id}/fields/{property_id}",
                    new_property.required and new_property.default is None,
                    after=_field_summary(new_property),
                )
            )
        if old_property is None or new_property is None:
            continue

        common_owners = sorted(old_owners & new_owners)
        for owner_id in common_owners:
            path = f"objects/{owner_id}/fields/{property_id}"
            if old_property.name != new_property.name:
                changes.append(
                    SchemaChange(
                        "field-renamed",
                        f"{path}/name",
                        True,
                        old_property.name,
                        new_property.name,
                    )
                )
            if old_property.xml_name != new_property.xml_name:
                changes.append(
                    SchemaChange(
                        "field-xml-name-changed",
                        f"{path}/xml_name",
                        True,
                        old_property.xml_name,
                        new_property.xml_name,
                    )
                )
            old_type = _effective_field_type(
                old_property,
                datatype_by_id=datatype_by_id,
                enum_by_id=enum_by_id,
                object_by_id=object_by_id,
            )
            new_type = _effective_field_type(
                new_property,
                datatype_by_id=after_datatype_by_id,
                enum_by_id=after_enum_by_id,
                object_by_id=after_object_by_id,
            )
            if old_type != new_type:
                changes.append(SchemaChange("field-type-changed", path, True, old_type, new_type))
            if old_property.required != new_property.required:
                changes.append(
                    SchemaChange(
                        "field-requiredness-changed",
                        f"{path}/required",
                        True,
                        old_property.required,
                        new_property.required,
                    )
                )
            if old_property.default != new_property.default:
                changes.append(
                    SchemaChange(
                        "field-default-changed",
                        f"{path}/default",
                        True,
                        old_property.default,
                        new_property.default,
                    )
                )
            old_resource = _resource_reference_summary(old_property.resource_reference)
            new_resource = _resource_reference_summary(new_property.resource_reference)
            resource_path = f"{path}/resource_reference"
            if old_resource is None and new_resource is not None:
                changes.append(
                    SchemaChange(
                        "resource-reference-added",
                        resource_path,
                        False,
                        after=new_resource,
                    )
                )
            elif old_resource is not None and new_resource is None:
                changes.append(
                    SchemaChange(
                        "resource-reference-removed",
                        resource_path,
                        True,
                        old_resource,
                    )
                )
            elif old_resource is not None and new_resource is not None:
                for attribute, change_kind in (
                    ("field_name", "resource-reference-renamed"),
                    ("target", "resource-reference-target-changed"),
                    ("scope", "resource-reference-scope-changed"),
                    ("selector", "resource-reference-selector-changed"),
                    ("index_offset", "resource-reference-index-offset-changed"),
                ):
                    old_value = old_resource[attribute]
                    new_value = new_resource[attribute]
                    if old_value != new_value:
                        changes.append(
                            SchemaChange(
                                change_kind,
                                f"{resource_path}/{attribute}",
                                True,
                                old_value,
                                new_value,
                            )
                        )

        if old_property.reference is None and new_property.reference is not None:
            changes.append(
                SchemaChange(
                    "reference-added",
                    f"properties/{property_id}/reference",
                    True,
                    after=_reference_summary(new_property.reference),
                )
            )
        elif old_property.reference is not None and new_property.reference is None:
            changes.append(
                SchemaChange(
                    "reference-removed",
                    f"properties/{property_id}/reference",
                    True,
                    _reference_summary(old_property.reference),
                )
            )
        elif old_property.reference is not None and new_property.reference is not None:
            if old_property.reference.target_type != new_property.reference.target_type:
                changes.append(
                    SchemaChange(
                        "reference-target-changed",
                        f"properties/{property_id}/reference/target_type",
                        True,
                        old_property.reference.target_type,
                        new_property.reference.target_type,
                    )
                )
            if old_property.reference.many != new_property.reference.many:
                changes.append(
                    SchemaChange(
                        "reference-many-changed",
                        f"properties/{property_id}/reference/many",
                        True,
                        old_property.reference.many,
                        new_property.reference.many,
                    )
                )
            if old_property.reference.null_sentinel != new_property.reference.null_sentinel:
                old_sentinel = old_property.reference.null_sentinel
                new_sentinel = new_property.reference.null_sentinel
                if old_sentinel is None:
                    change_kind = "reference-null-sentinel-added"
                elif new_sentinel is None:
                    change_kind = "reference-null-sentinel-removed"
                else:
                    change_kind = "reference-null-sentinel-changed"
                changes.append(
                    SchemaChange(
                        change_kind,
                        f"properties/{property_id}/reference/null_sentinel",
                        True,
                        old_sentinel,
                        new_sentinel,
                    )
                )

    old_enums = {item.id: item for item in before.enums}
    new_enums = {item.id: item for item in after.enums}
    for enum_id in sorted(old_enums.keys() - new_enums.keys()):
        old_enum = old_enums[enum_id]
        changes.append(
            SchemaChange(
                "enum-removed",
                f"enums/{enum_id}",
                True,
                {"id": old_enum.id, "python_name": old_enum.python_name},
            )
        )
    for enum_id in sorted(new_enums.keys() - old_enums.keys()):
        new_enum = new_enums[enum_id]
        changes.append(
            SchemaChange(
                "enum-added",
                f"enums/{enum_id}",
                False,
                after={"id": new_enum.id, "python_name": new_enum.python_name},
            )
        )
    for enum_id in sorted(old_enums.keys() & new_enums.keys()):
        old_enum = old_enums[enum_id]
        new_enum = new_enums[enum_id]
        path = f"enums/{enum_id}"
        if old_enum.python_name != new_enum.python_name:
            changes.append(
                SchemaChange(
                    "enum-renamed",
                    f"{path}/python_name",
                    True,
                    old_enum.python_name,
                    new_enum.python_name,
                )
            )
        if (old_enum.underlying_datatype, old_enum.representation) != (
            new_enum.underlying_datatype,
            new_enum.representation,
        ):
            changes.append(
                SchemaChange(
                    "enum-type-changed",
                    path,
                    True,
                    (old_enum.underlying_datatype, old_enum.representation),
                    (new_enum.underlying_datatype, new_enum.representation),
                )
            )
        old_values = {item.name: item for item in old_enum.values}
        new_values = {item.name: item for item in new_enum.values}
        for member_name in sorted(old_values.keys() - new_values.keys()):
            changes.append(
                SchemaChange(
                    "enum-member-removed",
                    f"{path}/members/{member_name}",
                    True,
                    _enum_value_summary(old_values[member_name]),
                )
            )
        for member_name in sorted(new_values.keys() - old_values.keys()):
            changes.append(
                SchemaChange(
                    "enum-member-added",
                    f"{path}/members/{member_name}",
                    False,
                    after=_enum_value_summary(new_values[member_name]),
                )
            )
        for member_name in sorted(old_values.keys() & new_values.keys()):
            old_value = old_values[member_name]
            new_value = new_values[member_name]
            if (old_value.xml_value, old_value.cdx_value) != (
                new_value.xml_value,
                new_value.cdx_value,
            ):
                changes.append(
                    SchemaChange(
                        "enum-member-value-changed",
                        f"{path}/members/{member_name}",
                        True,
                        _enum_value_summary(old_value),
                        _enum_value_summary(new_value),
                    )
                )

    return SchemaApiDiff(
        before.version,
        after.version,
        tuple(sorted(changes, key=lambda item: (item.path, item.kind))),
    )


def _pinned_dtd(root: Path) -> tuple[str, str]:
    lock_path = root / _LOCK_PATH
    try:
        payload_object: object = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SchemaApiDiffError(f"cannot read schema lock {lock_path}: {exc}") from exc
    if not isinstance(payload_object, dict):
        raise SchemaApiDiffError(f"schema lock {lock_path} must contain a JSON object")
    payload = cast(dict[str, object], payload_object)
    raw_source_hashes = payload.get("source_hashes")
    if not isinstance(raw_source_hashes, dict):
        raise SchemaApiDiffError(f"schema lock {lock_path} has no source_hashes mapping")
    source_hashes = cast(dict[str, object], raw_source_hashes)
    dtd_paths = sorted(path for path in source_hashes if path.endswith(".dtd"))
    if len(dtd_paths) != 1:
        raise SchemaApiDiffError(
            f"schema lock must pin exactly one DTD source, found {dtd_paths!r}"
        )
    dtd_path = dtd_paths[0]
    expected = source_hashes[dtd_path]
    if not isinstance(expected, str) or _SHA256_PATTERN.fullmatch(expected) is None:
        raise SchemaApiDiffError(f"schema lock has an invalid SHA-256 for {dtd_path}")
    return dtd_path, expected


def check_upstream_dtd(root: Path = PROJECT_ROOT, *, timeout: float = 30.0) -> str:
    """Fetch the configured upstream DTD and compare it with the schema-lock digest."""
    if not math.isfinite(timeout) or timeout <= 0:
        raise SchemaApiDiffError("upstream DTD timeout must be a finite positive number")
    dtd_path, expected = _pinned_dtd(root)
    source = SOURCES.get("revvity_dtd")
    if source is None:
        raise SchemaApiDiffError("the configured Revvity DTD source URL is missing")
    try:
        with urllib.request.urlopen(source.uri, timeout=timeout) as response:
            content = response.read()
    except (OSError, TimeoutError, urllib.error.URLError) as exc:
        raise SchemaApiDiffError(f"could not fetch upstream DTD {source.uri}: {exc}") from exc
    actual = hashlib.sha256(content).hexdigest()
    if actual != expected:
        raise SchemaApiDiffError(
            f"upstream DTD digest mismatch for {dtd_path}: expected {expected}, found {actual}"
        )
    return actual


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m tools.schema_api_diff")
    commands = parser.add_subparsers(dest="command", required=True)
    compare = commands.add_parser("compare", help="compare two canonical schema snapshots")
    compare.add_argument("before", type=Path)
    compare.add_argument("after", type=Path)
    compare.add_argument("--format", choices=("text", "json"), default="text")
    upstream = commands.add_parser(
        "check-upstream-dtd", help="explicitly fetch and hash-check the pinned upstream DTD"
    )
    upstream.add_argument("--root", type=Path, default=PROJECT_ROOT)
    upstream.add_argument("--timeout", type=float, default=30.0)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "compare":
            before = load_schema_snapshot(args.before)
            after = load_schema_snapshot(args.after)
            result = compare_schemas(before, after)
            print(result.to_json() if args.format == "json" else result.to_text(), end="")
            return 0
        digest = check_upstream_dtd(args.root, timeout=args.timeout)
        print(f"Upstream CDXML DTD matches pinned SHA-256: {digest}")
        return 0
    except SchemaApiDiffError as exc:
        print(f"schema API tooling failed: {exc}", file=sys.stderr)
        return 1


__all__ = [
    "SchemaApiDiff",
    "SchemaApiDiffError",
    "SchemaChange",
    "check_upstream_dtd",
    "compare_schemas",
    "load_schema_snapshot",
    "main",
]


if __name__ == "__main__":
    raise SystemExit(main())
