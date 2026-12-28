"""Compare object types, child collections and enumeration members by stable ID."""

from __future__ import annotations

from tools.schema_compiler.index import SchemaIndex
from tools.schema_compiler.ir import ContentModelSpec, EnumValueSpec, ObjectSpec

from ..report import Changes


def _object_summary(item: ObjectSpec) -> dict[str, object]:
    return {
        "id": item.id,
        "python_name": item.python_name,
        "xml_tag": item.xml_tag,
        "chemdraw_tag": item.chemdraw_tag,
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


def _enum_value_summary(item: EnumValueSpec) -> dict[str, object]:
    return {"name": item.name, "xml_value": item.xml_value, "cdx_value": item.cdx_value}


def _collections(path: str, old: ObjectSpec, new: ObjectSpec, out: Changes) -> None:
    left = {child.object_type: child for child in old.children}
    right = {child.object_type: child for child in new.children}
    for key in left.keys() | right.keys():
        before, after = left.get(key), right.get(key)
        collection = f"{path}/collections/{key}"
        if before is None or after is None:
            out.transition(
                "collection",
                collection,
                before.collection_name if before else None,
                after.collection_name if after else None,
                added_breaks=after is not None and after.min_occurs > 0,
            )
            continue
        out.record("collection-renamed", collection, before.collection_name, after.collection_name)
        out.record(
            "collection-cardinality-changed",
            f"{collection}/cardinality",
            (before.min_occurs, before.max_occurs),
            (after.min_occurs, after.max_occurs),
        )


def compare_objects(old: SchemaIndex, new: SchemaIndex, out: Changes) -> None:
    for key in old.objects.keys() | new.objects.keys():
        before, after = old.objects.get(key), new.objects.get(key)
        path = f"objects/{key}"
        if before is None or after is None:
            out.transition(
                "class",
                path,
                _object_summary(before) if before else None,
                _object_summary(after) if after else None,
            )
            continue
        out.record("class-renamed", f"{path}/python_name", before.python_name, after.python_name)
        out.record("xml-tag-changed", f"{path}/xml_tag", before.xml_tag, after.xml_tag)
        # Adding a spelling changes the XML emitted on creation.
        out.record(
            "chemdraw-tag-changed", f"{path}/chemdraw_tag", before.chemdraw_tag, after.chemdraw_tag
        )
        out.record("id-scope-changed", f"{path}/id_scope", before.id_scope, after.id_scope)
        out.transition(
            "content-model",
            f"{path}/content_model",
            _content_model_summary(before.content_model),
            _content_model_summary(after.content_model),
            added_breaks=True,
        )
        _collections(path, before, after, out)


def compare_enums(old: SchemaIndex, new: SchemaIndex, out: Changes) -> None:
    for key in old.enums.keys() | new.enums.keys():
        before, after = old.enums.get(key), new.enums.get(key)
        path = f"enums/{key}"
        if before is None or after is None:
            out.transition(
                "enum",
                path,
                {"id": key, "python_name": before.python_name} if before else None,
                {"id": key, "python_name": after.python_name} if after else None,
            )
            continue
        out.record("enum-renamed", f"{path}/python_name", before.python_name, after.python_name)
        out.record(
            "enum-type-changed",
            path,
            (before.underlying_datatype, before.representation),
            (after.underlying_datatype, after.representation),
        )
        left = {value.name: _enum_value_summary(value) for value in before.values}
        right = {value.name: _enum_value_summary(value) for value in after.values}
        for member in left.keys() | right.keys():
            target = f"{path}/members/{member}"
            if member in left and member in right:
                out.record("enum-member-value-changed", target, left[member], right[member])
            else:
                out.transition("enum-member", target, left.get(member), right.get(member))
