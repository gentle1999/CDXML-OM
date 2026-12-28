"""Build object declarations and their size-bounded DTD content models."""

from __future__ import annotations

from tools.schema_compiler.ir import (
    MAX_CONTENT_MODEL_DEPTH,
    ChildSpec,
    ContentModelSpec,
    ObjectSpec,
    SchemaException,
)

from .records import Record
from .yaml_input import issue

_MAX_CONTENT_MODEL_NODES = 8192


def _content_model(root: Record | None) -> ContentModelSpec | None:
    if root is None:
        return None
    count = 0

    def visit(row: Record, depth: int) -> ContentModelSpec:
        nonlocal count
        if depth > MAX_CONTENT_MODEL_DEPTH:
            raise issue(
                "CONTENT_MODEL_DEPTH",
                f"content model exceeds the {MAX_CONTENT_MODEL_DEPTH}-level limit",
                row.location,
            )
        count += 1
        if count > _MAX_CONTENT_MODEL_NODES:
            raise issue(
                "CONTENT_MODEL_SIZE",
                f"content model exceeds the {_MAX_CONTENT_MODEL_NODES}-node limit",
                row.location,
            )
        extra = set(row.data) - {"kind", "occurrence", "name", "children"}
        if extra:
            raise issue(
                "CONTENT_MODEL_FIELD", f"unexpected fields: {sorted(extra)!r}", row.location
            )
        name = row.data.get("name")
        if name is not None and not isinstance(name, str):
            raise issue("CONTENT_MODEL_FIELD", "'name' must be text or null", row.location)
        return ContentModelSpec(
            kind=row.text("kind"),
            occurrence=row.text("occurrence", "once"),
            name=name,
            children=tuple(visit(child, depth + 1) for child in row.rows("children")),
        )

    return visit(root, 0)


def object_spec(row: Record) -> ObjectSpec:
    children = tuple(
        ChildSpec(
            object_type=child.text("object_type"),
            collection_name=child.text("collection_name"),
            min_occurs=child.integer("min_occurs", 0),
            max_occurs=child.optional_integer("max_occurs"),
        )
        for child in row.rows("children")
    )
    return ObjectSpec(
        id=row.text("id"),
        python_name=row.text("python_name"),
        xml_tag=row.text("xml_tag"),
        chemdraw_tag=row.text("chemdraw_tag") if "chemdraw_tag" in row.data else None,
        cdx_id=row.optional_integer("cdx_id"),
        cdx_constant=row.optional_text("cdx_constant"),
        category=row.text("category"),
        id_scope=row.text("id_scope"),
        allowed_parents=row.strings("allowed_parents"),
        children=children,
        properties=row.strings("properties"),
        status=row.text("status"),
        provenance=row.provenance(),
        content_model=_content_model(row.nested("content_model")),
    )


def exception_spec(row: Record) -> SchemaException:
    return SchemaException(
        id=row.text("id"),
        rule=row.text("rule"),
        target=row.text("target"),
        rationale=row.text("rationale"),
        provenance=row.provenance(),
    )
