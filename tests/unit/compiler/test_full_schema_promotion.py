from __future__ import annotations

import os
import shutil
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest
from tests.paths import ROOT
from tools.schema_compiler.loader import load_schema
from tools.schema_importer.errors import ImporterError
from tools.schema_importer.promotion.catalog import PropertyCatalog, merge_property_owners
from tools.schema_importer.promotion.enums import build_enums
from tools.schema_importer.promotion.inventory import canonical_rows, load_inventory
from tools.schema_importer.promotion.objects import build_objects
from tools.schema_importer.promotion.properties import promote_attributes
from tools.schema_importer.promotion.sdk import object_sdk_identifiers


def test_new_dtd_references_have_their_final_lexical_codec_on_first_promotion() -> None:
    source = load_inventory()
    enums = build_enums(source)
    properties = [
        prop
        for prop in canonical_rows("properties")
        if prop["id"] not in {"dtd.n.attachments", "dtd.crossingbond.bond_id"}
    ]
    catalog = PropertyCatalog(properties, canonical_rows("objects"))
    assert catalog.existing(("n", "Attachments")) is None
    assert catalog.existing(("crossingbond", "BondID")) is None
    promote_attributes(source, enums, catalog)
    many = catalog.bindings["n", "Attachments"]
    assert (many["reference"], many["cardinality"], many["codec"]) == (
        "node",
        "many",
        "object_id_list",
    )
    single = catalog.bindings["crossingbond", "BondID"]
    assert (single["reference"], single["cardinality"]) == ("bond", "one")
    assert "codec" not in single
    repeated = PropertyCatalog(deepcopy(catalog.rows), build_objects(source, catalog))
    promote_attributes(source, enums, repeated)
    assert repeated.bindings["n", "Attachments"] == many
    assert repeated.bindings["crossingbond", "BondID"] == single


def test_promote_drawing_fields_without_merging_published_ids() -> None:
    source = load_inventory()
    enums = build_enums(source)
    rows = canonical_rows("properties")
    by_id = {prop["id"]: prop for prop in rows}
    for name in ("dtd.CDXML.alpha", "dtd.arrow.arrow_shaft_spacing", "dtd.n.atom_id"):
        by_id[name]["datatype"] = "string"
    rows.remove(by_id["dtd.embeddedobject.png"])
    catalog = PropertyCatalog(rows, canonical_rows("objects"))
    promote_attributes(source, enums, catalog)
    assert catalog.bindings["arrow", "ArrowShaftSpacing"]["datatype"] == "float"
    assert catalog.bindings["n", "AtomID"]["datatype"] == "integer"
    assert catalog.bindings["embeddedobject", "PNG"]["datatype"] == "hex_bytes"
    assert catalog.bindings["s", "alpha"]["id"] == "text_run.alpha"
    assert catalog.bindings["page", "alpha"]["id"] == "dtd.CDXML.alpha"
    assert catalog.bindings["page", "alpha"]["datatype"] == "float"


@pytest.mark.parametrize(
    "change",
    [
        {"xml_aliases": ["Alternate"]},
        {"reference_null_sentinel": 0},
        {"resource_reference": {"selector": "local_id", "target": "font"}},
    ],
)
def test_property_sharing_preserves_distinct_binding_semantics(change: dict[str, object]) -> None:
    catalog = PropertyCatalog([], [])
    common = {"name": "item", "xml_name": "Item", "datatype": "integer"}
    catalog.add(("a", "Item"), {**common, "owners": ["a"], "id": "a.item"})
    catalog.add(("b", "Item"), {**common, "owners": ["b"], "id": "b.item"})
    catalog.add(("c", "Item"), {**common, **change, "owners": ["c"], "id": "c.item"})
    assert len(catalog.rows) == 2
    assert catalog.bindings["a", "Item"] is catalog.bindings["b", "Item"]
    assert catalog.bindings["a", "Item"]["owners"] == ["a", "b"]
    assert catalog.bindings["c", "Item"]["owners"] == ["c"]


def _assert_promoted_reference_metadata(project: Path) -> None:
    schema = load_schema(project)
    properties = {prop.id: prop for prop in schema.properties}
    area = next(obj for obj in schema.objects if obj.id == "colored_molecular_area")
    assert area.xml_tag == "coloredmoleculararea"
    assert area.chemdraw_tag == "ColoredMolecularArea"
    assert any(ref.source == "chemdraw25_feng_s27" for ref in area.provenance)

    many_references = [
        prop for prop in schema.properties if prop.reference is not None and prop.reference.many
    ]
    assert many_references
    assert all(prop.codec == "object_id_list" for prop in many_references)
    assert properties["bond.begin"].reference is not None
    assert properties["bond.begin"].reference.target_type == "node"
    assert properties["bond.end"].reference is not None
    assert properties["bond.end"].reference.target_type == "node"
    for field in ("bond.display", "dtd.b.display2"):
        assert properties[field].enum == "bond_display"
        assert properties[field].datatype == "integer"
    display = next(item for item in schema.enums if item.id == "bond_display")
    assert any(v.xml_value == "DottedHydrogen" and v.cdx_value == 19 for v in display.values)
    assert properties["dtd.crossingbond.bond_id"].reference is not None
    assert properties["dtd.crossingbond.bond_id"].reference.target_type == "bond"
    assert properties["dtd.crossingbond.inner_atom_id"].reference is not None
    assert properties["dtd.crossingbond.inner_atom_id"].reference.target_type == "node"


def test_repeated_full_schema_promotion_is_deterministic(tmp_path: Path) -> None:
    project = tmp_path / "project"
    shutil.copytree(
        ROOT / "tools",
        project / "tools",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    shutil.copytree(ROOT / "schema", project / "schema")

    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    command = [sys.executable, "-m", "tools.schema_importer.promote_full_schema"]

    first = subprocess.run(
        command,
        cwd=project,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
    )
    assert first.returncode == 0, first.stderr
    _assert_promoted_reference_metadata(project)
    canonical_files = (
        project / "schema" / "canonical" / "objects.yaml",
        project / "schema" / "canonical" / "properties.yaml",
        project / "schema" / "canonical" / "enums.yaml",
    )
    first_outputs = tuple(path.read_bytes() for path in canonical_files)

    second = subprocess.run(
        command,
        cwd=project,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
    )
    assert second.returncode == 0, second.stderr
    _assert_promoted_reference_metadata(project)
    assert tuple(path.read_bytes() for path in canonical_files) == first_outputs


@pytest.mark.parametrize(
    "prop",
    [
        {},
        {"owner": "node"},
        {"owners": []},
        {"owners": [""]},
        {"owners": "node"},
        {"owners": ["node", 17]},
        {"owner": 17},
        {"owners": ["node"], "owner": 17},
    ],
)
def test_invalid_property_owner_shape_is_rejected_without_mutation(
    prop: dict[str, object],
) -> None:
    original = deepcopy(prop)

    with pytest.raises(ImporterError) as error:
        merge_property_owners(prop, ["fragment"])

    assert error.value.code == "FULL_SCHEMA_PROPERTY_OWNER"
    assert prop == original


def test_single_property_owner_is_merged_into_sorted_owner_list() -> None:
    prop: dict[str, object] = {"owners": ["node"]}

    merge_property_owners(prop, ["fragment"])

    assert prop == {"owners": ["fragment", "node"]}


def test_existing_owner_list_is_deduplicated_without_mutating_input_list() -> None:
    owners = ["node", "fragment", "node"]
    prop: dict[str, object] = {"owners": owners}

    merge_property_owners(prop, ["fragment"])

    assert prop == {"owners": ["fragment", "node"]}
    assert prop["owners"] is not owners
    assert owners == ["node", "fragment", "node"]


@pytest.mark.parametrize(
    "sdk",
    [
        {"namespace": "object", "cdx_id": True, "cdx_constant": "kFoo"},
        {"namespace": "object", "cdx_id": "32769", "cdx_constant": "kFoo"},
        {"namespace": "object", "cdx_id": 32769, "cdx_constant": 17},
    ],
)
def test_invalid_object_sdk_identifiers_are_rejected(sdk: dict[str, object]) -> None:
    with pytest.raises(ImporterError) as error:
        object_sdk_identifiers("fragment", sdk)

    assert error.value.code == "FULL_SCHEMA_OBJECT_MAPPING"


def test_object_sdk_identifiers_keep_verified_integer_and_constant() -> None:
    assert object_sdk_identifiers(
        "fragment",
        {"namespace": "object", "cdx_id": 0x8001, "cdx_constant": "kCDXObj_Fragment"},
    ) == (0x8001, "kCDXObj_Fragment")
