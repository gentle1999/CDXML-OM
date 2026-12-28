import shutil
from dataclasses import replace
from functools import cache
from pathlib import Path

import pytest
from tests.paths import ROOT
from tools.schema_compiler.errors import SchemaError, SchemaIssue
from tools.schema_compiler.ir import ContentModelSpec, ReferenceSpec, Schema, SchemaException
from tools.schema_compiler.loader import load_schema
from tools.schema_compiler.validate import validate_schema


@cache
def _canonical() -> Schema:
    # Validation variants use immutable records and dataclasses.replace.
    return load_schema(ROOT)


def codes(issues: tuple[SchemaIssue, ...]) -> set[str]:
    return {issue.code for issue in issues}


def test_canonical_schema_is_valid() -> None:
    assert validate_schema(_canonical()) == ()


@pytest.mark.parametrize(
    ("field", "collision"),
    [("spectrum.data", "samples"), ("dtd.objecttag.value", "numeric_value")],
)
def test_value_views_cannot_shadow_their_backing_fields(field: str, collision: str) -> None:
    schema = _canonical()
    properties = tuple(
        replace(prop, name=collision) if prop.id == field else prop for prop in schema.properties
    )
    assert "PROPERTY_PYTHON_NAME_COLLISION" in codes(
        validate_schema(replace(schema, properties=properties))
    )


@pytest.mark.parametrize(
    ("declaration", "message"),
    [
        ("owner: node", "an 'owners' list"),
        ("reference_many: true", "requires a reference declaration"),
    ],
)
def test_conflicting_property_arguments_identify_the_yaml_record(
    tmp_path: Path, declaration: str, message: str
) -> None:
    canonical = tmp_path / "schema" / "canonical"
    shutil.copytree(ROOT / "schema" / "canonical", canonical)
    path = canonical / "properties.yaml"
    source = path.read_text(encoding="utf-8")
    path.write_text(source.replace("- id: common.id", f"- id: common.id\n  {declaration}", 1))
    with pytest.raises(SchemaError) as error:
        load_schema(tmp_path)
    (issue,) = error.value.issues
    assert (issue.code, issue.location) == ("SCHEMA_FIELD", "properties.yaml:properties[0]")
    assert message in issue.message


@pytest.mark.parametrize(
    ("key", "changes", "expected"),
    [
        ("node.position", {"codec": "piont_2d"}, "UNSUPPORTED_CODEC"),
        ("node.position", {"codec": "point_3d"}, "INCOMPATIBLE_CODEC"),
        ("bond.begin", {"reference": ReferenceSpec(target_type="font")}, "REFERENCE_ID_SCOPE"),
        ("bond.end", {"reference": ReferenceSpec(target_type="color")}, "REFERENCE_ID_SCOPE"),
        ("bond.begin", {"codec": "object_id_list"}, "REFERENCE_SCALAR_CODEC"),
        ("common.id", {"xml_name": "ObjectID"}, "INVALID_ID_BINDING"),
        ("common.id", {"xml_aliases": ("ObjectID",)}, "INVALID_ID_BINDING"),
        ("font.id", {"storage": "text"}, "INVALID_ID_BINDING"),
        ("common.id", {"default": 2}, "INVALID_ID_BINDING"),
        ("color.r", {"default": 1.01}, "INVALID_DEFAULT"),
        ("color.b", {"default": -0.1}, "INVALID_DEFAULT"),
        ("color.g", {"default": float("nan")}, "INVALID_DEFAULT"),
        ("color.g", {"default": float("-inf")}, "INVALID_DEFAULT"),
    ],
)
def test_runtime_bindings_are_checked_before_generation(key, changes, expected) -> None:
    schema = _canonical()
    props = tuple(
        replace(prop, **changes) if prop.id == key else prop for prop in schema.properties
    )
    assert expected in codes(validate_schema(replace(schema, properties=props)))


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"codec": "piont_2d"}, "UNSUPPORTED_CODEC"),
        ({"python_type": "Point3D"}, "CODEC_TYPE_MISMATCH"),
        ({"kind": "integer"}, "CODEC_TYPE_MISMATCH"),
        ({"codec": "enum"}, "INCOMPATIBLE_CODEC"),
    ],
)
def test_datatype_contract_includes_decoded_type_and_kind(changes, expected) -> None:
    schema = _canonical()
    types = tuple(
        replace(item, **changes) if item.id == "point_2d" else item for item in schema.datatypes
    )
    assert expected in codes(validate_schema(replace(schema, datatypes=types)))


@pytest.mark.parametrize(
    "datatype, changes",
    [
        ("object_id", {"maximum": None}),
        ("local_id", {"maximum": 1.5}),
        ("object_id", {"minimum": None}),
        ("local_id", {"minimum": -1}),
        ("local_id", {"maximum": 0}),
        ("integer", {"minimum": 1.5}),
        ("float", {"minimum": float("nan")}),
        ("float", {"maximum": float("inf")}),
    ],
)
def test_numeric_ranges_must_be_usable_by_codecs_and_allocators(datatype, changes) -> None:
    schema = _canonical()
    types = tuple(
        replace(item, **changes) if item.id == datatype else item for item in schema.datatypes
    )
    assert "INVALID_DATATYPE_RANGE" in codes(validate_schema(replace(schema, datatypes=types)))


def test_child_types_have_one_collection_on_each_allowed_parent() -> None:
    schema = _canonical()
    parent = next(obj for obj in schema.objects if obj.id == "fragment")
    child = parent.children[0]
    for children, expected in (
        (parent.children[1:], "PARENT_CHILD_MISMATCH"),
        ((*parent.children, replace(child, collection_name="duplicates")), "DUPLICATE_CHILD_TYPE"),
    ):
        objects = tuple(
            replace(obj, children=children) if obj == parent else obj for obj in schema.objects
        )
        assert expected in codes(validate_schema(replace(schema, objects=objects)))


@pytest.mark.parametrize(
    ("tag", "spelling", "error"),
    [
        ("fragment", "fragment", "OBJECT_XML_TAG_COLLISION"),
        ("fragment", "n", "OBJECT_XML_TAG_COLLISION"),
        ("fragment", "ColoredMolecularArea", "OBJECT_XML_TAG_COLLISION"),
        ("fragment", "vendor:fragment", "INVALID_XML_NAME"),
        ("CDXML", "CdXml", "INVALID_ROOT_TAG"),
    ],
)
def test_chemdraw_tag_must_be_an_unambiguous_non_root_name(
    tag: str, spelling: str, error: str
) -> None:
    schema = _canonical()
    objects = tuple(
        replace(obj, chemdraw_tag=spelling) if obj.xml_tag == tag else obj for obj in schema.objects
    )
    assert error in codes(validate_schema(replace(schema, objects=objects)))


def test_duplicate_object_numeric_ids_are_rejected() -> None:
    schema = _canonical()
    duplicate = replace(schema.objects[1], cdx_id=schema.objects[0].cdx_id)
    invalid = replace(schema, objects=(schema.objects[0], duplicate, *schema.objects[2:]))

    assert "DUPLICATE_OBJECT_CDX_ID" in codes(validate_schema(invalid))


def test_duplicate_and_out_of_namespace_property_numeric_ids_are_rejected() -> None:
    schema = _canonical()
    property_indexes = {prop.id: index for index, prop in enumerate(schema.properties)}
    begin_index = property_indexes["bond.begin"]
    end_index = property_indexes["bond.end"]
    properties = list(schema.properties)
    properties[end_index] = replace(properties[end_index], cdx_id=properties[begin_index].cdx_id)
    duplicate_schema = replace(schema, properties=tuple(properties))
    properties[end_index] = replace(schema.properties[end_index], cdx_id=0x8000)
    namespace_schema = replace(schema, properties=tuple(properties))

    assert "DUPLICATE_PROPERTY_CDX_ID" in codes(validate_schema(duplicate_schema))
    assert "INVALID_PROPERTY_NAMESPACE" in codes(validate_schema(namespace_schema))


def test_unresolved_datatype_enum_reference_and_child_are_rejected() -> None:
    schema = _canonical()
    bad_property = replace(schema.properties[0], datatype="missing_type", enum="missing_enum")
    bad_bond_ref = replace(
        schema.properties[-3], reference=ReferenceSpec(target_type="missing_object")
    )
    bond = replace(
        schema.objects[-1],
        children=(replace(schema.objects[1].children[0], object_type="missing_child"),),
    )
    invalid = replace(
        schema,
        properties=(bad_property, *schema.properties[1:-3], bad_bond_ref, *schema.properties[-2:]),
        objects=(*schema.objects[:-1], bond),
    )

    result = codes(validate_schema(invalid))
    assert {
        "UNRESOLVED_DATATYPE",
        "UNRESOLVED_ENUM",
        "UNRESOLVED_REFERENCE_TARGET",
        "UNRESOLVED_CHILD",
    } <= result


def test_xml_property_name_collision_is_rejected() -> None:
    schema = _canonical()
    collision = replace(schema.properties[1], xml_name=schema.properties[0].xml_name)
    invalid = replace(schema, properties=(schema.properties[0], collision, *schema.properties[2:]))

    assert "PROPERTY_XML_NAME_COLLISION" in codes(validate_schema(invalid))


def test_invalid_schema_status_is_rejected() -> None:
    schema = _canonical()
    invalid = replace(
        schema, objects=(replace(schema.objects[0], status="mystery"), *schema.objects[1:])
    )

    assert "INVALID_STATUS" in codes(validate_schema(invalid))


def test_object_id_scope_is_explicit_and_validated() -> None:
    schema = _canonical()
    invalid = replace(
        schema,
        objects=(replace(schema.objects[0], id_scope="global-ish"), *schema.objects[1:]),
    )

    assert "INVALID_ID_SCOPE" in codes(validate_schema(invalid))


def test_id_datatype_must_match_its_registry_scope() -> None:
    schema = _canonical()
    common_id_index = next(
        index for index, prop in enumerate(schema.properties) if prop.id == "common.id"
    )
    common_id = replace(schema.properties[common_id_index], datatype="local_id")
    properties = list(schema.properties)
    properties[common_id_index] = common_id

    assert "DOCUMENT_ID_DATATYPE" in codes(
        validate_schema(replace(schema, properties=tuple(properties)))
    )


def test_many_valued_object_references_require_list_codec() -> None:
    schema = _canonical()
    many_index = next(
        index
        for index, prop in enumerate(schema.properties)
        if prop.reference is not None and prop.reference.many
    )
    properties = list(schema.properties)
    properties[many_index] = replace(properties[many_index], codec="object_id")

    issues = validate_schema(replace(schema, properties=tuple(properties)))

    assert "REFERENCE_LIST_CODEC" in codes(issues)


def test_reference_null_sentinels_require_many_object_id_references() -> None:
    schema = _canonical()
    indexes = {prop.id: index for index, prop in enumerate(schema.properties)}
    bond_ordering_index = indexes["dtd.b.bond_circular_ordering"]
    bond_begin_index = indexes["bond.begin"]

    properties = list(schema.properties)
    ordering = properties[bond_ordering_index]
    assert ordering.reference is not None
    assert ordering.reference.null_sentinel == 0
    properties[bond_ordering_index] = replace(
        ordering,
        reference=replace(ordering.reference, null_sentinel=-1),
    )
    out_of_range = replace(schema, properties=tuple(properties))

    properties = list(schema.properties)
    begin = properties[bond_begin_index]
    assert begin.reference is not None
    properties[bond_begin_index] = replace(
        begin,
        reference=replace(begin.reference, null_sentinel=0),
    )
    scalar_sentinel = replace(schema, properties=tuple(properties))

    properties = list(schema.properties)
    properties[bond_ordering_index] = replace(
        ordering,
        reference=replace(ordering.reference, null_sentinel=True),  # type: ignore[arg-type]
    )
    noninteger_sentinel = replace(schema, properties=tuple(properties))

    assert "REFERENCE_NULL_SENTINEL_RANGE" in codes(validate_schema(out_of_range))
    assert "REFERENCE_NULL_SENTINEL_CARDINALITY" in codes(validate_schema(scalar_sentinel))
    assert "REFERENCE_NULL_SENTINEL_TYPE" in codes(validate_schema(noninteger_sentinel))


def test_loader_rejects_reference_null_sentinel_without_reference(tmp_path: Path) -> None:
    import yaml

    shutil.copytree(ROOT / "schema" / "canonical", tmp_path / "schema" / "canonical")
    path = tmp_path / "schema" / "canonical" / "properties.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    ordering = next(
        item for item in raw["properties"] if item["id"] == "dtd.b.bond_circular_ordering"
    )
    ordering.pop("reference")
    ordering["reference_null_sentinel"] = 0
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    with pytest.raises(SchemaError, match="requires a reference declaration"):
        load_schema(tmp_path)


def test_unresolved_object_property_is_rejected_before_generation() -> None:
    schema = _canonical()
    invalid = replace(
        schema, objects=(replace(schema.objects[0], properties=("missing",)), *schema.objects[1:])
    )

    assert "UNRESOLVED_PROPERTY" in codes(validate_schema(invalid))


@pytest.mark.parametrize(
    "reserved_name",
    [
        "Field",
        "Final",
        "Mapping",
        "MappingProxyType",
        "MODEL_REGISTRY",
        "OBJECT_BY_SPEC_ID",
        "SCHEMA_HASH",
        "Scalar",
        "SpectrumSamples",
        "bytes",
        "PropertyMetadata",
    ],
)
def test_generated_model_import_and_global_names_are_reserved(reserved_name: str) -> None:
    schema = _canonical()
    reserved_model = replace(schema.objects[0], python_name=reserved_name)
    model_schema = replace(schema, objects=(reserved_model, *schema.objects[1:]))

    assert "RESERVED_GENERATED_TYPE_NAME" in codes(validate_schema(model_schema))


@pytest.mark.parametrize(
    "reserved_name",
    [
        "Field",
        "IntEnum",
        "IntFlag",
        "StrEnum",
        "Final",
        "Mapping",
        "MappingProxyType",
        "MODEL_REGISTRY",
        "OBJECT_BY_XML_TAG",
        "SCHEMA_HASH",
        "Scalar",
        "EnumMetadata",
    ],
)
def test_generated_enum_import_and_global_names_are_reserved(reserved_name: str) -> None:
    schema = _canonical()
    reserved_enum = replace(schema.enums[0], python_name=reserved_name)
    enum_schema = replace(schema, enums=(reserved_enum, *schema.enums[1:]))

    assert "RESERVED_GENERATED_TYPE_NAME" in codes(validate_schema(enum_schema))


@pytest.mark.parametrize("name", ["raw_element", "is_explicit", "id_text", "geometry"])
def test_generated_property_and_collection_import_names_are_reserved(name: str) -> None:
    schema = _canonical()
    reserved_property = replace(schema.properties[1], name=name)
    property_schema = replace(
        schema, properties=(schema.properties[0], reserved_property, *schema.properties[2:])
    )
    descriptor_property = replace(schema.properties[1], name="Field")
    descriptor_schema = replace(
        schema, properties=(schema.properties[0], descriptor_property, *schema.properties[2:])
    )

    assert "RESERVED_MODEL_NAME" in codes(validate_schema(property_schema))
    assert "RESERVED_MODEL_NAME" in codes(validate_schema(descriptor_schema))


def test_unresolved_parent_is_rejected() -> None:
    schema = _canonical()
    invalid = replace(
        schema,
        objects=(
            replace(schema.objects[0], allowed_parents=("missing_parent",)),
            *schema.objects[1:],
        ),
    )

    assert "UNRESOLVED_PARENT" in codes(validate_schema(invalid))


def test_recursive_content_model_shape_is_validated() -> None:
    schema = _canonical()
    malformed = ContentModelSpec(
        kind="element",
        occurrence="many",
        name=None,
        children=(ContentModelSpec(kind="empty"),),
    )
    invalid = replace(
        schema,
        objects=(replace(schema.objects[0], content_model=malformed), *schema.objects[1:]),
    )

    assert {
        "INVALID_CONTENT_MODEL_OCCURRENCE",
        "INVALID_CONTENT_MODEL_ELEMENT",
        "INVALID_CONTENT_MODEL_SHAPE",
    } <= codes(validate_schema(invalid))


def test_any_content_model_allows_explicit_typed_child_collections() -> None:
    schema = _canonical()
    color_table_index = next(
        index for index, obj in enumerate(schema.objects) if obj.id == "color_table"
    )
    objects = list(schema.objects)
    objects[color_table_index] = replace(
        objects[color_table_index],
        content_model=ContentModelSpec(kind="any"),
    )

    issues = validate_schema(replace(schema, objects=tuple(objects)))

    assert not any(
        issue.code == "CHILD_MISSING_FROM_CONTENT_MODEL" and issue.location == "object:color_table"
        for issue in issues
    )


def test_content_model_loader_enforces_a_recursion_limit(tmp_path: Path) -> None:
    import yaml

    shutil.copytree(ROOT / "schema" / "canonical", tmp_path / "schema" / "canonical")
    path = tmp_path / "schema" / "canonical" / "objects.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    nested: dict[str, object] = {"kind": "empty", "occurrence": "once"}
    for _ in range(66):
        nested = {"kind": "seq", "occurrence": "once", "children": [nested]}
    raw["objects"][0]["content_model"] = nested
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    with pytest.raises(SchemaError, match="CONTENT_MODEL_DEPTH"):
        load_schema(tmp_path)


def test_content_model_loader_enforces_a_node_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import yaml
    from tools.schema_compiler.loader import objects

    shutil.copytree(ROOT / "schema" / "canonical", tmp_path / "schema" / "canonical")
    path = tmp_path / "schema" / "canonical" / "objects.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw["objects"][0]["content_model"] = {
        "kind": "seq",
        "occurrence": "once",
        "children": [{"kind": "empty", "occurrence": "once"} for _ in range(4)],
    }
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    monkeypatch.setattr(objects, "_MAX_CONTENT_MODEL_NODES", 4)

    with pytest.raises(SchemaError, match="CONTENT_MODEL_SIZE"):
        load_schema(tmp_path)


def test_content_model_loader_rejects_unknown_node_fields(tmp_path: Path) -> None:
    import yaml

    shutil.copytree(ROOT / "schema" / "canonical", tmp_path / "schema" / "canonical")
    path = tmp_path / "schema" / "canonical" / "objects.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw["objects"][0]["content_model"]["unexpected"] = "not supported"
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    with pytest.raises(SchemaError, match="CONTENT_MODEL_FIELD"):
        load_schema(tmp_path)


@pytest.mark.parametrize(
    ("relative_path", "original", "replacement"),
    [
        ("schema/canonical/properties.yaml", "cdx_id: 1026", "cdx_id: '1026'"),
        ("schema/canonical/properties.yaml", "required: true", "required: 'true'"),
        ("schema/canonical/objects.yaml", "min_occurs: 0", "min_occurs: '0'"),
    ],
)
def test_loader_rejects_malformed_numeric_and_boolean_fields(
    tmp_path: Path, relative_path: str, original: str, replacement: str
) -> None:
    shutil.copytree(ROOT / "schema" / "canonical", tmp_path / "schema" / "canonical")
    path = tmp_path / relative_path
    contents = path.read_text(encoding="utf-8")
    assert original in contents
    path.write_text(contents.replace(original, replacement, 1), encoding="utf-8")

    with pytest.raises(SchemaError):
        load_schema(tmp_path)


def test_loader_rejects_duplicate_yaml_mapping_keys(tmp_path: Path) -> None:
    shutil.copytree(ROOT / "schema" / "canonical", tmp_path / "schema" / "canonical")
    path = tmp_path / "schema" / "canonical" / "properties.yaml"
    contents = path.read_text(encoding="utf-8")
    matching_line = next(
        (line for line in contents.splitlines() if line.strip() == "xml_name: Element"),
        None,
    )
    assert matching_line is not None
    indentation = matching_line[: len(matching_line) - len(matching_line.lstrip())]
    original = f"{indentation}xml_name: Element\n"
    duplicate = f"{original}{indentation}xml_name: Alias\n"
    path.write_text(
        contents.replace(original, duplicate, 1),
        encoding="utf-8",
    )

    with pytest.raises(SchemaError, match="duplicate key"):
        load_schema(tmp_path)


def test_collision_exceptions_must_be_scoped_to_each_definition() -> None:
    schema = _canonical()
    objects_by_id = {item.id: item for item in schema.objects}
    page = objects_by_id["page"]
    fragment = objects_by_id["fragment"]
    invalid_objects = tuple(
        replace(item, xml_tag=page.xml_tag) if item.id == fragment.id else item
        for item in schema.objects
    )
    invalid = replace(schema, objects=invalid_objects)

    assert "OBJECT_XML_TAG_COLLISION" in codes(validate_schema(invalid))

    exceptions = (
        SchemaException(
            id="legacy-page-tag",
            rule="object_xml_tag_collision",
            target="object:page",
            rationale="Explicit fixture for scoped historical exception validation.",
            provenance=page.provenance,
        ),
        SchemaException(
            id="legacy-fragment-tag",
            rule="object_xml_tag_collision",
            target="object:fragment",
            rationale="Explicit fixture for scoped historical exception validation.",
            provenance=fragment.provenance,
        ),
    )
    preserved = tuple(item for item in schema.exceptions if item.rule != "object_xml_tag_collision")
    with_exceptions = replace(invalid, exceptions=(*preserved, *exceptions))
    assert "OBJECT_XML_TAG_COLLISION" not in codes(validate_schema(with_exceptions))
    assert "UNUSED_EXCEPTION" not in codes(validate_schema(with_exceptions))


@pytest.mark.parametrize("name", ["_writable_element", "__slots__", "__weakref__", "self"])
def test_generated_members_cannot_shadow_runtime_or_creation_parameters(name: str) -> None:
    schema = _canonical()
    properties = tuple(
        replace(prop, name=name) if prop.id == "common.visible" else prop
        for prop in schema.properties
    )
    issues = validate_schema(replace(schema, properties=properties))
    assert any(
        issue.code == "RESERVED_MODEL_NAME" and issue.location == "property:common.visible"
        for issue in issues
    )


def test_collection_and_resource_descriptors_cannot_shadow_private_members() -> None:
    schema = _canonical()
    obj = next(item for item in schema.objects if item.id == "page")
    prop = next(item for item in schema.properties if item.id == "text_run.color")
    assert prop.resource_reference is not None
    children = (replace(obj.children[0], collection_name="_writable_element"), *obj.children[1:])
    link = replace(prop.resource_reference, field_name="_writable_element")
    variant = replace(
        schema,
        objects=tuple(
            replace(item, children=children) if item is obj else item for item in schema.objects
        ),
        properties=tuple(
            replace(item, resource_reference=link) if item is prop else item
            for item in schema.properties
        ),
    )
    assert {"RESERVED_MODEL_NAME", "RESERVED_RESOURCE_FIELD_NAME"} <= codes(
        validate_schema(variant)
    )


@pytest.mark.parametrize(
    "change",
    [{"index_offset": 6}, {"scope": "font_table"}, {"selector": "local_id"}],
)
def test_resource_indexes_require_consistent_targets(change: dict[str, object]) -> None:
    schema = _canonical()
    prop = next(p for p in schema.properties if p.id == "dtd.CDXML.label_color")
    assert prop.resource_reference is not None
    link = replace(prop.resource_reference, **change)
    variant = replace(
        schema,
        properties=tuple(
            replace(item, resource_reference=link) if item is prop else item
            for item in schema.properties
        ),
    )
    issues = validate_schema(variant)
    assert any(
        issue.code == "RESOURCE_TARGET_CONFLICT"
        and issue.location == "property:dtd.CDXML.label_color.resource_reference"
        for issue in issues
    )


@pytest.mark.parametrize(
    ("name", "error"),
    [
        ("ReadOnlyField", "RESERVED_GENERATED_TYPE_NAME"),
        ("Creation", "RESERVED_GENERATED_TYPE_NAME"),
        ("NodeValues", "CREATION_RECORD_NAME_COLLISION"),
    ],
)
def test_generated_input_type_names_cannot_collide(name: str, error: str) -> None:
    schema = _canonical()
    enum = replace(schema.enums[0], python_name=name)
    assert error in codes(validate_schema(replace(schema, enums=(enum, *schema.enums[1:]))))
