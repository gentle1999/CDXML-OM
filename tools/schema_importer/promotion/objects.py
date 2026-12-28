"""Rebuild object membership, child rules and model metadata from verified inputs."""

from __future__ import annotations

from collections import defaultdict
from typing import cast

from tools.schema_importer.errors import ImporterError
from tools.schema_importer.promotion.catalog import PropertyCatalog
from tools.schema_importer.promotion.inventory import Inventory
from tools.schema_importer.promotion.records import (
    OVERRIDES_PATH,
    Pair,
    Row,
    owners_of,
    pair_key,
    snake,
)
from tools.schema_importer.promotion.sdk import object_sdk_identifiers

_COLLECTIONS = {
    "page": "pages",
    "group": "groups",
    "fragment": "fragments",
    "t": "texts",
    "s": "runs",
    "n": "nodes",
    "b": "bonds",
    "font": "fonts",
    "color": "colors",
    "scheme": "schemes",
    "step": "steps",
}

_REQUIRED_CHILDREN = {
    ("CDXML", "page"),
    ("colortable", "color"),
    ("fonttable", "font"),
    ("scheme", "step"),
    ("bracketedgroup", "bracketattachment"),
}


def _collection(child: str, overrides: Row) -> str:
    override = overrides.get(child)
    if isinstance(override, str) and override:
        return override
    stem = _COLLECTIONS.get(child, snake(child))
    return stem if stem.endswith("s") else stem + "s"


def _children(tag: str, element: Row, source: Inventory, anomalies: set[Pair]) -> list[Row]:
    children: list[Row] = []
    raw_children = element.get("dtd_children", [])
    if not isinstance(raw_children, list):
        return children
    overrides = cast(Row, source.overrides.get("collections", {}))
    for child_tag in cast(list[object], raw_children):
        if not isinstance(child_tag, str):
            raise ImporterError("FULL_SCHEMA_CHILD", f"non-text child tag {child_tag!r}", tag)
        if child_tag not in source.tag_to_id:
            if (tag, child_tag) in anomalies:
                continue
            raise ImporterError(
                "FULL_SCHEMA_UNDECLARED_CHILD",
                f"DTD parent {tag!r} references undeclared child {child_tag!r} "
                "without an explicit anomaly override",
                str(OVERRIDES_PATH),
            )
        children.append(
            {
                "object_type": source.tag_to_id[child_tag],
                "collection_name": _collection(child_tag, overrides),
                "min_occurs": int((tag, child_tag) in _REQUIRED_CHILDREN),
                "max_occurs": 1
                if tag == "CDXML" and child_tag in {"colortable", "fonttable", "templategrid"}
                else None,
            }
        )
    return children


def _object_spec(element: Row, source: Inventory, props: list[str], anomalies: set[Pair]) -> Row:
    tag = cast(str, element["xml_name"])
    override = source.models[tag]
    object_id = cast(str, override["id"])
    sdk_mapping = element.get("sdk_mapping")
    sdk = cast(Row, sdk_mapping) if isinstance(sdk_mapping, dict) else {}
    element_cdx_id, element_cdx_constant = object_sdk_identifiers(tag, sdk)
    tag_to_id = source.tag_to_id
    parents_raw = element.get("dtd_parent_xml_names", [])
    allowed_parents: list[str] = []
    if isinstance(parents_raw, list):
        for parent_tag in cast(list[object], parents_raw):
            if isinstance(parent_tag, str) and parent_tag in tag_to_id:
                allowed_parents.append(tag_to_id[parent_tag])
    category = cast(str, override["category"])
    id_scope = cast(str, override["id_scope"])
    if id_scope == "document" and not source.has_document_id(tag):
        id_scope = "none"
    if id_scope == "none" and tag in {"fonttable", "colortable"}:
        allowed_parents = [tag_to_id["CDXML"]]
    spec: Row = {
        "id": object_id,
        "python_name": cast(str, override["python_name"]),
        "xml_tag": tag,
        "cdx_id": element_cdx_id,
        "cdx_constant": element_cdx_constant,
        "category": category,
        "id_scope": id_scope,
        "allowed_parents": allowed_parents,
        "children": _children(tag, element, source, anomalies),
        "properties": props,
        "status": "known",
        "provenance": [
            {
                "source": "revvity_dtd",
                "locator": f"<!ELEMENT {tag}> and declared attributes/children",
            }
        ],
    }
    _bind_provenance(spec, tag, override)
    return spec


def _bind_provenance(spec: Row, tag: str, override: Row) -> None:
    spec_provenance = cast(list[dict[str, str]], spec["provenance"])
    if "chemdraw_tag" in override:
        match override["chemdraw_tag"]:
            case {"name": str(spelling), "source": str(source), "locator": str(locator)}:
                spec["chemdraw_tag"] = spelling
                spec_provenance.append({"source": source, "locator": locator})
            case _:
                raise ImporterError(
                    "FULL_SCHEMA_CHEMDRAW_TAG",
                    f"ChemDraw tag for {tag!r} requires a name, source and locator",
                    str(OVERRIDES_PATH),
                )
    if tag == "font":
        spec_provenance.append(
            {"source": "sdk_font", "locator": "Font properties and table-local identifier"}
        )
    if tag == "color":
        spec_provenance.append(
            {
                "source": "sdk_color",
                "locator": "Color RGB components are fractional values from 0 through 1",
            }
        )
    if tag == "CDXML":
        spec_provenance.append(
            {"source": "sdk_objects", "locator": "Document object (kCDXObj_Document)"}
        )


def build_objects(source: Inventory, catalog: PropertyCatalog) -> list[Row]:
    anomaly_pairs = {
        (
            cast(str, cast(Row, item).get("parent_xml_tag")),
            cast(str, cast(Row, item).get("child_xml_tag")),
        )
        for item in cast(list[object], source.overrides.get("source_anomalies", []))
        if isinstance(item, dict)
    }
    # DTD declaration order, then text content, then SDK-only or shared properties.
    text: dict[str, list[str]] = defaultdict(list)
    extra: dict[str, list[str]] = defaultdict(list)
    for prop in catalog.rows:
        index = text if prop.get("storage") == "text" else extra
        for owner in owners_of(prop):
            index[owner].append(cast(str, prop["id"]))
    objects: list[Row] = []
    for element in source.elements:
        tag = cast(str, element["xml_name"])
        object_id = source.tag_to_id[tag]
        declared = [
            cast(str, catalog.bindings[pair_key(pair)]["id"])
            for pair in source.by_owner.get(tag, [])
        ]
        props = list(dict.fromkeys([*declared, *text[object_id], *extra[object_id]]))
        objects.append(_object_spec(element, source, props, anomaly_pairs))
    return objects
