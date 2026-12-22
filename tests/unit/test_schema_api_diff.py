"""Schema snapshot diff and explicit upstream source check behavior."""

from __future__ import annotations

import hashlib
import json
import urllib.request
from dataclasses import replace
from io import BytesIO
from pathlib import Path

import pytest
from tools.schema_api_diff import (
    SchemaApiDiffError,
    check_upstream_dtd,
    compare_schemas,
    load_schema_snapshot,
    main,
)
from tools.schema_compiler.ir import (
    ChildSpec,
    ContentModelSpec,
    ObjectSpec,
    PropertySpec,
    ReferenceSpec,
    Schema,
)
from tools.schema_compiler.sources import SOURCES

ROOT = Path(__file__).resolve().parents[2]


def _schema() -> Schema:
    return load_schema_snapshot(ROOT / "schema" / "canonical")


def _kinds(before: Schema, after: Schema) -> set[str]:
    return {change.kind for change in compare_schemas(before, after).changes}


def test_snapshot_loader_accepts_project_and_canonical_roots() -> None:
    project = load_schema_snapshot(ROOT)
    canonical = load_schema_snapshot(ROOT / "schema" / "canonical")

    assert project == canonical


def test_snapshot_loader_rejects_incomplete_input_directory(tmp_path: Path) -> None:
    with pytest.raises(SchemaApiDiffError, match="project root, schema directory"):
        load_schema_snapshot(tmp_path)


def test_reports_class_changes_and_collection_renames() -> None:
    before = _schema()
    rename_target = before.objects[0]
    removed_target = next(item for item in before.objects if item.id != rename_target.id)
    collection_target = next(item for item in before.objects if item.children)
    renamed_child = collection_target.children[0]
    new_objects: list[ObjectSpec] = []
    for item in before.objects:
        if item.id == removed_target.id:
            continue
        if item.id == rename_target.id:
            item = replace(item, python_name=f"Renamed{item.python_name}")
        if item.id == collection_target.id:
            renamed = replace(renamed_child, collection_name="renamed_collection")
            children = (renamed,) + item.children[1:]
            item = replace(item, children=children)
        new_objects.append(item)
    new_objects.append(
        replace(rename_target, id="api_diff_added", python_name="AddedModel", children=())
    )
    after = replace(before, objects=tuple(new_objects))

    kinds = _kinds(before, after)

    assert {"class-added", "class-removed", "class-renamed", "collection-renamed"} <= kinds


def test_reports_id_scope_change() -> None:
    before = _schema()
    target = before.objects[0]
    after = replace(
        before,
        objects=tuple(
            replace(item, id_scope="local") if item.id == target.id else item
            for item in before.objects
        ),
    )

    changes = compare_schemas(before, after).changes

    assert any(
        change.kind == "id-scope-changed" and change.path == f"objects/{target.id}/id_scope"
        for change in changes
    )


def test_required_collection_addition_is_classified_as_breaking() -> None:
    before = _schema()
    target = before.objects[0]
    existing_child_types = {child.object_type for child in target.children}
    child_type = next(
        item.id
        for item in before.objects
        if item.id != target.id and item.id not in existing_child_types
    )
    after = replace(
        before,
        objects=tuple(
            replace(
                item,
                children=item.children
                + (ChildSpec(child_type, "required_children", min_occurs=1),),
            )
            if item.id == target.id
            else item
            for item in before.objects
        ),
    )

    added = next(
        change
        for change in compare_schemas(before, after).changes
        if change.kind == "collection-added"
    )

    assert added.breaking is True


def test_required_field_addition_is_classified_as_breaking() -> None:
    before = _schema()
    prop = next(item for item in before.properties if item.reference is None and item.enum is None)
    added_property = replace(
        prop,
        id="required_api_diff_field",
        name="required_api_diff_field",
        xml_name="RequiredApiDiffField",
        required=True,
        default=None,
    )
    after = replace(before, properties=before.properties + (added_property,))

    added = next(
        change
        for change in compare_schemas(before, after).changes
        if change.kind == "field-added" and change.path.endswith("/fields/required_api_diff_field")
    )

    assert added.breaking is True


def test_reports_field_name_type_addition_removal_and_reference_changes() -> None:
    before = _schema()
    reference_field = next(item for item in before.properties if item.reference is not None)
    reference = reference_field.reference
    assert reference is not None
    scalar_field = next(
        item for item in before.properties if item.reference is None and item.enum is None
    )
    removed_field = next(
        item for item in before.properties if item.id not in {reference_field.id, scalar_field.id}
    )
    alternate_type = next(item.id for item in before.datatypes if item.id != scalar_field.datatype)
    target_type = next(item.id for item in before.objects if item.id != reference.target_type)

    properties: list[PropertySpec] = []
    for item in before.properties:
        if item.id == removed_field.id:
            continue
        if item.id == scalar_field.id:
            item = replace(
                item,
                name=f"renamed_{item.name}",
                datatype=alternate_type,
            )
        if item.id == reference_field.id:
            assert item.reference is not None
            item = replace(
                item,
                reference=replace(
                    item.reference,
                    target_type=target_type,
                    many=not item.reference.many,
                ),
            )
        properties.append(item)
    properties.append(
        replace(
            scalar_field,
            id="api_diff_added_field",
            name="added_field",
            xml_name="AddedField",
        )
    )
    after = replace(before, properties=tuple(properties))

    kinds = _kinds(before, after)

    assert {
        "field-added",
        "field-removed",
        "field-renamed",
        "field-type-changed",
        "reference-target-changed",
        "reference-many-changed",
    } <= kinds


def test_effective_field_type_tracks_datatype_definition_with_stable_id() -> None:
    before = _schema()
    prop = next(item for item in before.properties if item.reference is None and item.enum is None)
    datatype = next(item for item in before.datatypes if item.id == prop.datatype)
    changed_datatype = replace(
        datatype,
        python_type="ChangedPythonType",
        kind="changed_kind",
        codec="changed_codec",
    )
    after = replace(
        before,
        datatypes=tuple(
            changed_datatype if item.id == datatype.id else item for item in before.datatypes
        ),
    )

    changes = compare_schemas(before, after).changes

    field_changes = [
        change
        for change in changes
        if change.kind == "field-type-changed" and change.path.endswith(f"/fields/{prop.id}")
    ]
    assert field_changes
    assert field_changes[0].breaking is True
    assert field_changes[0].before != field_changes[0].after


def test_adding_reference_to_scalar_field_is_reported_as_breaking() -> None:
    before = _schema()
    prop = next(item for item in before.properties if item.reference is None and item.enum is None)
    target = before.objects[0]
    after = replace(
        before,
        properties=tuple(
            replace(item, reference=ReferenceSpec(target_type=target.id))
            if item.id == prop.id
            else item
            for item in before.properties
        ),
    )

    changes = compare_schemas(before, after).changes

    reference_added = next(change for change in changes if change.kind == "reference-added")
    assert reference_added.breaking is True
    assert any(
        change.kind == "field-type-changed" and change.path.endswith(f"/fields/{prop.id}")
        for change in changes
    )


@pytest.mark.parametrize(
    ("old_sentinel", "new_sentinel", "change_kind"),
    [
        (None, 0, "reference-null-sentinel-added"),
        (0, None, "reference-null-sentinel-removed"),
        (0, 7, "reference-null-sentinel-changed"),
    ],
)
def test_reference_null_sentinel_changes_are_reported_as_breaking(
    old_sentinel: int | None,
    new_sentinel: int | None,
    change_kind: str,
) -> None:
    schema = _schema()
    target = next(
        item for item in schema.properties if item.reference is not None and item.reference.many
    )
    reference = target.reference
    assert reference is not None
    before = replace(
        schema,
        properties=tuple(
            replace(item, reference=replace(reference, null_sentinel=old_sentinel))
            if item.id == target.id
            else item
            for item in schema.properties
        ),
    )
    after = replace(
        before,
        properties=tuple(
            replace(item, reference=replace(reference, null_sentinel=new_sentinel))
            if item.id == target.id
            else item
            for item in before.properties
        ),
    )

    changes = compare_schemas(before, after).changes
    sentinel_change = next(change for change in changes if change.kind == change_kind)
    field_type_change = next(
        change
        for change in changes
        if change.kind == "field-type-changed"
        and change.path == f"objects/{target.owners[0]}/fields/{target.id}"
    )

    assert sentinel_change.path == f"properties/{target.id}/reference/null_sentinel"
    assert sentinel_change.before == old_sentinel
    assert sentinel_change.after == new_sentinel
    assert sentinel_change.breaking is True
    assert field_type_change.breaking is True
    assert field_type_change.before != field_type_change.after


def test_resource_relationship_addition_is_reported_as_additive_and_removal_breaking() -> None:
    before = _schema()
    target = next(
        item
        for item in before.properties
        if item.reference is None and item.resource_reference is None and item.enum is None
    )
    resource_template = next(
        item.resource_reference for item in before.properties if item.resource_reference is not None
    )
    assert resource_template is not None
    with_resource = replace(
        before,
        properties=tuple(
            replace(item, resource_reference=resource_template) if item.id == target.id else item
            for item in before.properties
        ),
    )

    addition = next(
        change
        for change in compare_schemas(before, with_resource).changes
        if change.kind == "resource-reference-added"
        and change.path.endswith(f"/fields/{target.id}/resource_reference")
    )
    assert addition.breaking is False
    assert addition.after == {
        "field_name": resource_template.field_name,
        "target": resource_template.target,
        "scope": resource_template.scope,
        "selector": resource_template.selector,
        "index_offset": resource_template.index_offset,
    }

    removal_schema = replace(
        before,
        properties=tuple(
            replace(item, resource_reference=None) if item.resource_reference is not None else item
            for item in before.properties
        ),
    )
    removal = next(
        change
        for change in compare_schemas(before, removal_schema).changes
        if change.kind == "resource-reference-removed"
    )
    assert removal.breaking is True
    assert removal.before is not None


def test_resource_relationship_field_and_resolution_changes_are_breaking() -> None:
    before = _schema()
    target = next(item for item in before.properties if item.resource_reference is not None)
    original = target.resource_reference
    assert original is not None
    revised = replace(
        original,
        field_name="renamed_resource",
        target="other_resource",
        scope="other_table",
        selector="other_selector",
        index_offset=original.index_offset + 1,
    )
    after = replace(
        before,
        properties=tuple(
            replace(item, resource_reference=revised) if item.id == target.id else item
            for item in before.properties
        ),
    )

    changes = [
        change
        for change in compare_schemas(before, after).changes
        if change.path.startswith(
            f"objects/{target.owners[0]}/fields/{target.id}/resource_reference"
        )
    ]

    assert {change.kind for change in changes} >= {
        "resource-reference-renamed",
        "resource-reference-target-changed",
        "resource-reference-scope-changed",
        "resource-reference-selector-changed",
        "resource-reference-index-offset-changed",
    }
    assert all(change.breaking for change in changes)


def test_recursive_content_model_change_is_reported_as_potentially_breaking() -> None:
    before = _schema()
    target = before.objects[0]
    assert target.content_model is not None
    revised_model = ContentModelSpec(
        kind="seq",
        children=(
            ContentModelSpec(kind="element", occurrence="plus", name="page"),
            ContentModelSpec(
                kind="or",
                occurrence="opt",
                children=(
                    ContentModelSpec(kind="element", name="templategrid"),
                    ContentModelSpec(kind="element", name="group"),
                ),
            ),
        ),
    )
    after = replace(
        before,
        objects=tuple(
            replace(item, content_model=revised_model) if item.id == target.id else item
            for item in before.objects
        ),
    )

    change = next(
        change
        for change in compare_schemas(before, after).changes
        if change.kind == "content-model-changed"
    )

    assert change.path == f"objects/{target.id}/content_model"
    assert change.breaking is True
    assert change.before != change.after
    assert change.after == {
        "kind": "seq",
        "occurrence": "once",
        "name": None,
        "children": [
            {
                "kind": "element",
                "occurrence": "plus",
                "name": "page",
                "children": [],
            },
            {
                "kind": "or",
                "occurrence": "opt",
                "name": None,
                "children": [
                    {
                        "kind": "element",
                        "occurrence": "once",
                        "name": "templategrid",
                        "children": [],
                    },
                    {
                        "kind": "element",
                        "occurrence": "once",
                        "name": "group",
                        "children": [],
                    },
                ],
            },
        ],
    }


def test_content_model_addition_and_removal_are_potentially_breaking() -> None:
    before = _schema()
    target = before.objects[0]
    assert target.content_model is not None
    without_model = replace(
        before,
        objects=tuple(
            replace(item, content_model=None) if item.id == target.id else item
            for item in before.objects
        ),
    )

    added = next(
        change
        for change in compare_schemas(without_model, before).changes
        if change.kind == "content-model-added"
    )
    removed = next(
        change
        for change in compare_schemas(before, without_model).changes
        if change.kind == "content-model-removed"
    )

    assert added.breaking is True
    assert added.after is not None
    assert removed.breaking is True
    assert removed.before is not None


def test_reports_enum_member_removals() -> None:
    before = _schema()
    enum = next(item for item in before.enums if len(item.values) > 1)
    after = replace(
        before,
        enums=tuple(
            replace(item, values=item.values[:-1]) if item.id == enum.id else item
            for item in before.enums
        ),
    )

    changes = compare_schemas(before, after).changes

    removed = [change for change in changes if change.kind == "enum-member-removed"]
    assert len(removed) == 1
    assert removed[0].breaking is True
    assert removed[0].before is not None


def test_json_and_text_reports_are_stable_for_identical_snapshots() -> None:
    schema = _schema()
    diff = compare_schemas(schema, schema)

    assert diff.to_json() == diff.to_json()
    report = json.loads(diff.to_json())
    assert report["format"] == "cdxml-om-schema-api-diff"
    assert report["summary"] == {"total": 0, "breaking": 0, "additive": 0}
    assert "No public API changes." in diff.to_text()


def test_cli_compares_canonical_snapshots_as_json(capsys: pytest.CaptureFixture[str]) -> None:
    canonical = ROOT / "schema" / "canonical"

    assert main(["compare", str(canonical), str(canonical), "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["summary"]["total"] == 0


def test_schema_comparison_never_fetches_upstream_sources(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    canonical = ROOT / "schema" / "canonical"

    def reject_urlopen(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("schema comparison must remain offline")

    monkeypatch.setattr(urllib.request, "urlopen", reject_urlopen)
    assert main(["compare", str(canonical), str(canonical)]) == 0
    assert "No public API changes." in capsys.readouterr().out


def _write_lock(root: Path, expected_hash: str) -> None:
    lock = root / "schema" / "schema.lock.json"
    lock.parent.mkdir(parents=True)
    lock.write_text(
        json.dumps({"source_hashes": {"schema/sources/revvity-CDXML.dtd": expected_hash}}),
        encoding="utf-8",
    )


def test_upstream_dtd_check_fetches_only_when_explicit_and_uses_lock_digest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = b"pinned DTD bytes"
    digest = hashlib.sha256(content).hexdigest()
    _write_lock(tmp_path, digest)
    calls: list[tuple[str, float]] = []

    def fake_urlopen(url: str, *, timeout: float) -> BytesIO:
        calls.append((url, timeout))
        return BytesIO(content)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert check_upstream_dtd(tmp_path, timeout=4.0) == digest
    assert calls == [(SOURCES["revvity_dtd"].uri, 4.0)]


def test_upstream_dtd_check_reports_digest_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_lock(tmp_path, hashlib.sha256(b"expected").hexdigest())

    def fake_urlopen(_url: str, *, timeout: float) -> BytesIO:
        del timeout
        return BytesIO(b"different")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    with pytest.raises(SchemaApiDiffError, match="digest mismatch"):
        check_upstream_dtd(tmp_path)


@pytest.mark.parametrize("timeout", [0.0, -1.0, float("inf"), float("nan")])
def test_upstream_dtd_check_rejects_invalid_timeouts(timeout: float) -> None:
    with pytest.raises(SchemaApiDiffError, match="finite positive"):
        check_upstream_dtd(timeout=timeout)
