import ast
import json
import os
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from typing import get_type_hints
from unittest.mock import patch

import pytest
from tests.paths import ROOT
from tools.schema_compiler.codec_specs import DATATYPE_CODECS, RUNTIME_TYPES, SUPPORTED_CODECS
from tools.schema_compiler.codegen.formatting import format_modules
from tools.schema_compiler.codegen.layout import model_modules
from tools.schema_compiler.codegen.metadata import render_metadata
from tools.schema_compiler.codegen.records import citations
from tools.schema_compiler.codegen.syntax import literal, module_component
from tools.schema_compiler.errors import GenerationError
from tools.schema_compiler.generate import (
    GENERATOR_VERSION,
    NOTICE,
    compare_outputs,
    compile_outputs,
    write_outputs,
)
from tools.schema_compiler.index import SchemaIndex
from tools.schema_compiler.ir import ChildSpec, Schema, SourceRef
from tools.schema_compiler.loader import load_schema
from tools.schema_compiler.validate import validate_schema

import cdxml_om
from cdxml_om import BondOrder, creation
from cdxml_om._generated import enums
from cdxml_om._generated._metadata import (
    DATATYPE_METADATA,
    ENUM_METADATA,
    OBJECT_METADATA,
    PROPERTY_METADATA,
)
from cdxml_om._generated._metadata.types import ProvenanceMetadata
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID, OBJECT_BY_XML_TAG, SCHEMA_HASH


def test_public_model_and_enum_exports_match_the_schema() -> None:
    names = set(cdxml_om.__all__)
    assert len(names) == len(cdxml_om.__all__)
    for spec_id, obj in OBJECT_METADATA.items():
        assert obj.python_name in names
        model = getattr(cdxml_om, obj.python_name)
        assert OBJECT_BY_SPEC_ID[spec_id] is OBJECT_BY_XML_TAG[obj.xml_tag] is model
        assert cdxml_om.MODEL_REGISTRY[obj.xml_tag] is model
    for enum in ENUM_METADATA.values():
        assert enum.python_name in names
        assert getattr(cdxml_om, enum.python_name) is getattr(enums, enum.python_name)
    assert dict(cdxml_om.MODEL_REGISTRY) == {
        **OBJECT_BY_XML_TAG,
        "ColoredMolecularArea": cdxml_om.ColoredMolecularArea,
    }


def test_compiler_and_runtime_support_the_same_codecs() -> None:
    from cdxml_om.core import geometry, values
    from cdxml_om.core.codecs import _CODECS, supports_property_codec
    from cdxml_om.core.codecs.geometry import GeometryCodec

    assert _CODECS.keys() == SUPPORTED_CODECS
    assert RUNTIME_TYPES["geometry"] == tuple(sorted(geometry.__all__))
    assert RUNTIME_TYPES["values"] == tuple(sorted(values.__all__))
    assert all(supports_property_codec(key) for key in PROPERTY_METADATA)
    for name, codec in _CODECS.items():
        if isinstance(codec, GeometryCodec):
            components = ", ".join("float" for _ in codec.components)
            assert DATATYPE_CODECS[name].extra_inputs == (f"tuple[{components}]", "list[float]")
            assert DATATYPE_CODECS[name].python_type == codec.value_type.__name__


def test_generated_files_are_current_and_have_notices() -> None:
    schema = load_schema(ROOT)
    assert validate_schema(schema) == ()
    outputs = compile_outputs(schema, ROOT)
    assert compare_outputs(outputs, ROOT) == ()
    for path, contents in outputs.items():
        if path.startswith("src/cdxml_om/_generated/"):
            assert contents.startswith("# AUTO-GENERATED. DO NOT EDIT DIRECTLY.")


def test_symbolic_xml_is_decoded_but_only_members_and_integers_are_written() -> None:
    from cdxml_om import CodecError
    from cdxml_om.core import values
    from cdxml_om.core.codecs import decode_property_value, encode_property_value

    for name, spec in DATATYPE_CODECS.items():
        if spec.symbols is None:
            continue
        assert not spec.extra_inputs
        enum = getattr(values, spec.symbols)
        expected = (enum.AUTO,) if name == "line_height" else tuple(enum)
        fields = [key for key, meta in PROPERTY_METADATA.items() if meta.codec == name]
        assert fields
        for prop in fields:
            for member in expected:
                assert decode_property_value(prop, member.value) is member
                assert encode_property_value(prop, member) == member.value
                with pytest.raises(CodecError, match=enum.__name__):
                    encode_property_value(prop, member.value)
            assert encode_property_value(prop, 1) == "1"
            assert decode_property_value(prop, "001") == 1


def test_generation_is_deterministic() -> None:
    schema = load_schema(ROOT)

    assert compile_outputs(schema, ROOT) == compile_outputs(schema, ROOT)


def test_models_and_creation_records_have_resolvable_matching_modules() -> None:
    schema = load_schema(ROOT)
    families = model_modules(SchemaIndex(schema))
    assert {obj.id for group in families for obj in group.objects} == OBJECT_BY_SPEC_ID.keys()
    for group in families:
        for obj in group.objects:
            model = OBJECT_BY_SPEC_ID[obj.id]
            assert model.__module__ == f"cdxml_om._generated.models.{group.name}"
            names = get_type_hints(model)
            assert all(child.collection_name in names for child in obj.children)
            if obj.allowed_parents:
                record = getattr(creation, f"{obj.python_name}Values")
                assert record.__module__ == f"cdxml_om._generated.creation.{group.name}"
                assert get_type_hints(record, include_extras=True).keys() <= names.keys()


def test_new_cross_family_cycles_are_coalesced_without_losing_types() -> None:
    schema = load_schema(ROOT)
    objects = tuple(
        replace(obj, children=(*obj.children, ChildSpec("page", "pages")))
        if obj.id == "font"
        else obj
        for obj in schema.objects
    )
    layout = model_modules(SchemaIndex(replace(schema, objects=objects)))
    grouped = {obj.id: module.name for module in layout for obj in module.objects}
    assert grouped["font"] == grouped["page"]
    assert set(grouped) == {obj.id for obj in objects}


def test_compile_batches_ruff_without_writing_the_project(tmp_path: Path) -> None:
    shutil.copy2(ROOT / "pyproject.toml", tmp_path)
    schema = load_schema(ROOT)
    with patch("subprocess.run", wraps=subprocess.run) as run:
        outputs = compile_outputs(schema, tmp_path)

    assert "src/cdxml_om/_generated/models/__init__.py" in outputs
    assert run.call_count == 2
    assert not (tmp_path / "src").exists()
    assert not (tmp_path / "schema").exists()


def test_ruff_reports_the_invalid_module_and_keeps_project_files(tmp_path: Path) -> None:
    shutil.copy2(ROOT / "pyproject.toml", tmp_path)
    existing = tmp_path / "broken.py"
    existing.write_text("original = True\n", encoding="utf-8")
    with pytest.raises(GenerationError, match="broken.py"):
        format_modules({"broken.py": "if :\n"}, tmp_path)
    assert existing.read_text(encoding="utf-8") == "original = True\n"


def test_formatter_rejects_paths_outside_the_staged_package(tmp_path: Path) -> None:
    for path in ("../escape.py", str(tmp_path / "other.py"), "not_python.json"):
        with pytest.raises(GenerationError, match="invalid generated module path"):
            format_modules({path: ""}, tmp_path)
    assert not (tmp_path / "other.py").exists()


def test_small_schema_imports_only_the_required_value_types() -> None:
    index = SchemaIndex(load_schema(ROOT))
    prop = index.properties["dtd.n.element_list"]
    node = replace(
        index.objects["node"],
        id_scope="none",
        allowed_parents=(),
        children=(),
        properties=(prop.id,),
        content_model=None,
    )
    schema = Schema(
        version=1,
        objects=(node,),
        properties=(prop,),
        datatypes=(index.datatypes[prop.datatype],),
        enums=(),
    )
    assert validate_schema(schema) == ()
    outputs = compile_outputs(schema, ROOT)

    models = outputs["src/cdxml_om/_generated/models/structure.py"]
    assert "from cdxml_om.core.values import ElementList\n" in models
    assert "from ..enums import" not in models
    assert "from enum import" not in outputs["src/cdxml_om/_generated/enums.py"]
    assert "ContentModel" not in outputs["src/cdxml_om/_generated/_metadata/objects/node.py"]


def test_normalized_module_collisions_and_conflicting_uris_are_rejected() -> None:
    schema = load_schema(ROOT)
    enums = (
        replace(schema.enums[0], python_name="MarkID"),
        replace(schema.enums[1], python_name="MarkId"),
    )
    with pytest.raises(GenerationError, match="enum specs .* normalize to module 'mark_id'"):
        render_metadata(SchemaIndex(replace(schema, enums=enums)))

    objects = (
        replace(schema.objects[0], id="mark-id"),
        replace(schema.objects[1], id="mark_id"),
    )
    with pytest.raises(GenerationError, match="object specs .* normalize to module 'mark_id'"):
        render_metadata(SchemaIndex(replace(schema, objects=objects)))

    first = schema.datatypes[0].provenance[0]
    refs = (first, replace(first, uri="urn:example:conflicting"))
    datatype = replace(schema.datatypes[0], provenance=refs)
    with pytest.raises(GenerationError, match="conflicting URIs"):
        render_metadata(SchemaIndex(replace(schema, datatypes=(datatype, *schema.datatypes[1:]))))


def test_build_skips_unchanged_files_including_the_lock(tmp_path: Path) -> None:
    module = "src/cdxml_om/_generated/models/__init__.py"
    lock = "schema/schema.lock.json"
    outputs = {module: NOTICE + "value = 1\n", lock: "{}\n"}
    write_outputs(outputs, tmp_path)
    for relative in outputs:
        os.utime(tmp_path / relative, (100, 100))
    write_outputs(outputs, tmp_path)
    assert all((tmp_path / relative).stat().st_mtime == 100 for relative in outputs)

    write_outputs({**outputs, module: NOTICE + "value = 2\n"}, tmp_path)
    assert (tmp_path / module).read_text(encoding="utf-8") == NOTICE + "value = 2\n"
    assert (tmp_path / lock).stat().st_mtime == 100


def test_unexpected_handwritten_file_blocks_build_before_any_changes(tmp_path: Path) -> None:
    generated = tmp_path / "src/cdxml_om/_generated"
    generated.mkdir(parents=True)
    (generated / "a_stale.py").write_text(NOTICE, encoding="utf-8")
    (generated / "private.py").write_text("# handwritten\n", encoding="utf-8")
    outputs = {
        "src/cdxml_om/_generated/models/__init__.py": NOTICE,
        "schema/schema.lock.json": "{}\n",
    }

    with pytest.raises(RuntimeError, match="private.py"):
        write_outputs(outputs, tmp_path)

    assert (generated / "a_stale.py").read_text(encoding="utf-8") == NOTICE
    assert (generated / "private.py").read_text(encoding="utf-8") == "# handwritten\n"
    assert all(not (tmp_path / relative).exists() for relative in outputs)


def test_nested_content_models_generate_shallow_typed_constants() -> None:
    outputs = compile_outputs(load_schema(ROOT), ROOT)
    page_source = outputs["src/cdxml_om/_generated/_metadata/objects/page.py"]
    module = ast.parse(page_source)
    constant_values = {
        id(statement.value)
        for statement in module.body
        if isinstance(statement, ast.AnnAssign)
        and isinstance(statement.target, ast.Name)
        and statement.target.id.startswith("_CONTENT_MODEL_")
        and isinstance(statement.value, ast.Call)
        and isinstance(statement.value.func, ast.Name)
        and statement.value.func.id == "ContentModel"
    }
    content_model_calls = [
        node
        for node in ast.walk(module)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "ContentModel"
    ]

    assert len(constant_values) > 50
    assert len(content_model_calls) == len(constant_values)
    assert all(id(call) in constant_values for call in content_model_calls)
    metadata_entry = next(
        statement.value
        for statement in module.body
        if isinstance(statement, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "OBJECT_METADATA_ENTRY"
            for target in statement.targets
        )
    )
    assert isinstance(metadata_entry, ast.Call)
    root_model = next(
        keyword.value for keyword in metadata_entry.keywords if keyword.arg == "content_model"
    )
    assert isinstance(root_model, ast.Name)


def test_metadata_modules_are_named_by_schema_specs() -> None:
    schema = load_schema(ROOT)
    outputs = compile_outputs(schema, ROOT)
    generated_root = "src/cdxml_om/_generated/_metadata/"

    object_modules = {
        path.removeprefix(f"{generated_root}objects/")
        for path in outputs
        if path.startswith(f"{generated_root}objects/")
        and path != f"{generated_root}objects/__init__.py"
    }
    enum_modules = {
        path.removeprefix(f"{generated_root}enums/")
        for path in outputs
        if path.startswith(f"{generated_root}enums/")
        and path != f"{generated_root}enums/__init__.py"
    }
    property_modules = {
        path.removeprefix(f"{generated_root}properties/")
        for path in outputs
        if path.startswith(f"{generated_root}properties/")
        and path != f"{generated_root}properties/__init__.py"
    }
    expected_property_groups = {
        "shared" if len(prop.owners) > 1 else prop.owners[0] for prop in schema.properties
    }

    assert object_modules == {f"{obj.id}.py" for obj in schema.objects}
    assert enum_modules == {f"{module_component(enum.python_name)}.py" for enum in schema.enums}
    assert property_modules == {f"{group}.py" for group in expected_property_groups}
    assert not any("part_" in path for path in outputs)
    assert "src/cdxml_om/_generated/schema_metadata.py" not in outputs
    assert len(outputs[f"{generated_root}__init__.py"].splitlines()) < 15
    assert f"{generated_root}provenance.py" in outputs
    assert not any(path.startswith(f"{generated_root}provenance/") for path in outputs)
    bond = outputs[f"{generated_root}properties/bond.py"]
    assert "from ..provenance import cite" in bond
    assert 'cite("revvity_dtd", "b Display enumeration; default Solid")' in bond


def test_nested_stale_generated_files_are_reported(tmp_path: Path) -> None:
    schema = load_schema(ROOT)
    outputs = compile_outputs(schema, ROOT)
    stale_relative = Path("src/cdxml_om/_generated/_metadata/objects/stale.py")
    stale = tmp_path / stale_relative
    stale.parent.mkdir(parents=True)
    stale.write_text("# AUTO-GENERATED. DO NOT EDIT DIRECTLY.\nstale = True\n", encoding="utf-8")

    differences = compare_outputs(outputs, tmp_path)

    assert f"unexpected generated file: {stale_relative.as_posix()}" in differences


def test_citations_preserve_schema_order_and_share_identical_records() -> None:
    schema = load_schema(ROOT)
    seen: dict[tuple[str, str], ProvenanceMetadata] = {}

    def check(refs: tuple[SourceRef, ...], records: tuple[ProvenanceMetadata, ...]) -> None:
        expected = list(dict.fromkeys((ref.uri, ref.locator) for ref in refs))
        assert [(record.uri, record.locator) for record in records] == expected
        for record in records:
            assert seen.setdefault((record.uri, record.locator), record) is record

    for datatype in schema.datatypes:
        check(datatype.provenance, DATATYPE_METADATA[datatype.id].provenance)
    for enum in schema.enums:
        check(enum.provenance, ENUM_METADATA[enum.id].provenance)
    for obj in schema.objects:
        check(obj.provenance, OBJECT_METADATA[obj.id].provenance)
    for prop in schema.properties:
        metadata = PROPERTY_METADATA[prop.id]
        check(prop.provenance, metadata.provenance)
        if prop.resource_reference is not None:
            assert metadata.resource_reference is not None
            check(prop.resource_reference.provenance, metadata.resource_reference.provenance)


def test_cite_shares_by_uri_and_locator_even_with_source_aliases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cdxml_om._generated._metadata import provenance

    uris = {"first": "urn:example:a", "alias": "urn:example:a", "other": "urn:example:b"}
    monkeypatch.setattr(provenance, "SOURCE_URIS", uris)
    record = provenance.cite("first", "table[1]")
    assert record == ProvenanceMetadata("urn:example:a", "table[1]")
    assert provenance.cite("alias", "table[1]") is record
    assert provenance.cite("first", "table[2]") != record
    assert provenance.cite("other", "table[1]") != record
    with pytest.raises(KeyError):
        provenance.cite("unknown", "table[1]")


def test_generated_citations_keep_first_source_spelling_and_order() -> None:
    refs = (
        SourceRef("first", "table[2]", "urn:example:a"),
        SourceRef("other", "table[2]", "urn:example:b"),
        SourceRef("alias", "table[2]", "urn:example:a"),
        SourceRef("first", "table[1]", "urn:example:a"),
    )
    expression = ast.parse(citations(refs), mode="eval").body
    assert isinstance(expression, ast.Tuple)
    assert [
        tuple(ast.literal_eval(arg) for arg in call.args)
        for call in expression.elts
        if isinstance(call, ast.Call)
    ] == [
        ("first", "table[2]"),
        ("other", "table[2]"),
        ("first", "table[1]"),
    ]


def test_long_source_locations_keep_names_searchable_and_round_trip() -> None:
    locator = (
        "tests/fixtures/chemdraw/experiments/03/controls/saved/H02.cdxml: "
        "bond 10, Display2='DottedHydrogen'"
    )
    assert "DottedHydrogen" in literal(locator)
    for value in (locator, '𝛼 "quoted"\n\t', "a" * 130, locator + "  𝛼\\β"):
        assert ast.literal_eval(literal(value)) == value


def test_write_outputs_removes_only_stale_generated_python(tmp_path: Path) -> None:
    schema = load_schema(ROOT)
    outputs = compile_outputs(schema, ROOT)
    generated = tmp_path / "src" / "cdxml_om" / "_generated"
    metadata = generated / "_metadata"
    stale_files = (
        metadata / "objects" / "stale.py",
        metadata / "provenance" / "__init__.py",
        metadata / "provenance" / "revvity_dtd.py",
    )
    for stale in stale_files:
        stale.parent.mkdir(parents=True, exist_ok=True)
        stale.write_text(
            "# AUTO-GENERATED. DO NOT EDIT DIRECTLY.\nstale = True\n",
            encoding="utf-8",
        )
    write_outputs(outputs, tmp_path)
    assert all(not stale.exists() for stale in stale_files)
    assert (metadata / "provenance.py").is_file()

    private_file = generated / "private.py"
    private_file.write_text("# Keep this user file.\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="refusing to remove non-generated Python file"):
        write_outputs(outputs, tmp_path)
    assert private_file.read_text(encoding="utf-8") == "# Keep this user file.\n"
    private_file.unlink()


def test_schema_lock_has_required_hashes() -> None:
    lock = json.loads((ROOT / "schema/schema.lock.json").read_text(encoding="utf-8"))

    assert lock["schema_version"] == 2
    assert len(lock["schema_hash"]) == 64
    assert lock["generator_version"] == GENERATOR_VERSION
    assert lock["schema_hash"] == SCHEMA_HASH
    assert lock["input_hashes"]
    assert isinstance(lock["source_hashes"], dict)
    assert (
        lock["source_hashes"]["schema/sources/revvity-CDXML.dtd"]
        == "5311978e514ffe154108540c3634c314dc66031a4f3c877a681fc6dca8e128c2"
    )


def test_generated_metadata_is_valid_and_shared_properties_have_one_definition() -> None:
    common_id = PROPERTY_METADATA["common.id"]

    assert OBJECT_METADATA["page"].properties["common.id"] is common_id
    assert OBJECT_METADATA["fragment"].properties["common.id"] is common_id
    assert OBJECT_METADATA["node"].properties["common.id"] is common_id
    assert OBJECT_METADATA["bond"].properties["common.id"] is common_id
    assert PROPERTY_METADATA["bond.order"].codec == "bond_order"
    assert PROPERTY_METADATA["bond.order"].default == "1"
    assert PROPERTY_METADATA["bond.begin"].reference_target == "node"
    assert PROPERTY_METADATA["bond.end"].reference_target == "node"
    assert PROPERTY_METADATA["dtd.crossingbond.bond_id"].reference_target == "bond"
    assert PROPERTY_METADATA["dtd.crossingbond.inner_atom_id"].reference_target == "node"
    assert PROPERTY_METADATA["dtd.n.bond_ordering"].reference_target == "bond"
    assert PROPERTY_METADATA["dtd.n.bond_ordering"].reference_null_sentinel == 0
    assert PROPERTY_METADATA["dtd.b.bond_circular_ordering"].reference_target == "bond"
    assert PROPERTY_METADATA["dtd.b.bond_circular_ordering"].reference_null_sentinel == 0
    assert PROPERTY_METADATA["dtd.represent.attribute_id"].codec == "represent_attribute"
    assert PROPERTY_METADATA["dtd.t.line_height"].codec == "line_height"
    assert DATATYPE_METADATA["object_id"].maximum == 2**32 - 1
    assert all(
        prop.codec == "object_id_list" for prop in PROPERTY_METADATA.values() if prop.reference_many
    )
    assert ENUM_METADATA["bond_order"].representation == "intflag"
    assert BondOrder.SINGLE | BondOrder.DOUBLE == 3
    assert {value.xml_value: value.cdx_value for value in ENUM_METADATA["bond_order"].values} == {
        "1": 1,
        "2": 2,
        "3": 4,
        "4": 8,
        "5": 16,
        "6": 32,
        "0.5": 64,
        "1.5": 128,
        "2.5": 256,
        "3.5": 512,
        "4.5": 1024,
        "5.5": 2048,
        "dative": 4096,
        "ionic": 8192,
        "hydrogen": 16384,
        "threecenter": 32768,
    }


def test_build_bootstraps_when_generated_runtime_files_are_missing(tmp_path: Path) -> None:
    project = tmp_path / "project"
    (project / "tools").mkdir(parents=True)
    shutil.copy2(ROOT / "tools" / "__init__.py", project / "tools" / "__init__.py")
    shutil.copytree(ROOT / "tools" / "schema_compiler", project / "tools" / "schema_compiler")
    shutil.copytree(ROOT / "schema" / "canonical", project / "schema" / "canonical")
    shutil.copytree(ROOT / "schema" / "sources", project / "schema" / "sources")
    shutil.copy2(ROOT / "pyproject.toml", project / "pyproject.toml")

    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    result = subprocess.run(
        [sys.executable, "-m", "tools.schema_compiler", "build"],
        cwd=project,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    generated = Path("src/cdxml_om/_generated")
    expected = {path.relative_to(ROOT) for path in (ROOT / generated).rglob("*.py")}
    assert {path.relative_to(project) for path in (project / generated).rglob("*.py")} == expected
    for relative in expected | {Path("schema/schema.lock.json")}:
        assert (project / relative).read_text(encoding="utf-8") == (ROOT / relative).read_text(
            encoding="utf-8"
        )


def test_input_records_cover_each_parent_scoped_model_and_all_creation_keys() -> None:
    schema = load_schema(ROOT)
    index = SchemaIndex(schema)
    models = [obj for obj in schema.objects if obj.allowed_parents]
    assert set(creation.__all__) == {f"{obj.python_name}Values" for obj in models}
    for obj in models:
        values = getattr(creation, f"{obj.python_name}Values")
        properties = [index.properties[key] for key in obj.properties]
        assert values.__required_keys__ == {
            prop.name
            for prop in properties
            if prop.required and prop.default is None and prop.name != "id"
        }
        assert set(values.__annotations__) == {prop.name for prop in properties}
