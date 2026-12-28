"""Check recursive DTD shapes and agreement with child collection declarations."""

from __future__ import annotations

from tools.schema_compiler.ir import MAX_CONTENT_MODEL_DEPTH, ContentModelSpec, ObjectSpec

from .context import ValidationContext
from .names import XML_NAME

CONTENT_MODEL_KINDS = frozenset({"element", "seq", "or", "pcdata", "empty", "any"})
CONTENT_MODEL_OCCURRENCES = frozenset({"once", "opt", "mult", "plus"})


def _visit(
    ctx: ValidationContext,
    node: object,
    location: str,
    *,
    depth: int = 0,
) -> tuple[set[str], bool]:
    if depth > MAX_CONTENT_MODEL_DEPTH:
        ctx.add(
            "CONTENT_MODEL_DEPTH",
            f"content model exceeds the {MAX_CONTENT_MODEL_DEPTH}-level limit",
            location,
        )
        return set(), False
    if not isinstance(node, ContentModelSpec):
        ctx.add("INVALID_CONTENT_MODEL_NODE", "expected a ContentModelSpec node", location)
        return set(), False
    valid = True
    if node.kind not in CONTENT_MODEL_KINDS:
        ctx.add("INVALID_CONTENT_MODEL_KIND", f"unsupported kind {node.kind!r}", location)
        valid = False
    if node.occurrence not in CONTENT_MODEL_OCCURRENCES:
        ctx.add(
            "INVALID_CONTENT_MODEL_OCCURRENCE",
            f"unsupported occurrence {node.occurrence!r}",
            location,
        )
        valid = False

    names: set[str] = set()
    child_valid = True
    for index, child in enumerate(node.children):
        child_names, current_valid = _visit(
            ctx,
            child,
            f"{location}.children[{index}]",
            depth=depth + 1,
        )
        names.update(child_names)
        child_valid = child_valid and current_valid
    valid = valid and child_valid

    if node.kind == "element":
        if not isinstance(node.name, str) or not XML_NAME.fullmatch(node.name):
            ctx.add(
                "INVALID_CONTENT_MODEL_ELEMENT",
                "element nodes require a valid XML name",
                location,
            )
            valid = False
        else:
            names.add(node.name)
        if node.children:
            ctx.add(
                "INVALID_CONTENT_MODEL_SHAPE",
                "element nodes cannot have children",
                location,
            )
            valid = False
    elif node.kind in {"seq", "or"}:
        if node.name is not None or len(node.children) < 2:
            ctx.add(
                "INVALID_CONTENT_MODEL_SHAPE",
                f"{node.kind} nodes require at least two unnamed children",
                location,
            )
            valid = False
    elif node.kind in {"pcdata", "empty", "any"}:
        if node.name is not None or node.children:
            ctx.add(
                "INVALID_CONTENT_MODEL_SHAPE",
                f"{node.kind} nodes cannot have a name or children",
                location,
            )
            valid = False
    elif node.name is not None:
        ctx.add(
            "INVALID_CONTENT_MODEL_SHAPE",
            f"{node.kind} nodes cannot have a name",
            location,
        )
        valid = False
    return names, valid


def _contains_any(node: ContentModelSpec) -> bool:
    return node.kind == "any" or any(_contains_any(child) for child in node.children)


def validate_content_model(ctx: ValidationContext, obj: ObjectSpec, location: str) -> None:
    if obj.content_model is None:
        return
    names, valid = _visit(ctx, obj.content_model, f"{location}.content_model")
    if not valid or _contains_any(obj.content_model):
        return
    for child in obj.children:
        target = ctx.index.objects.get(child.object_type)
        if target is not None and target.xml_tag not in names:
            ctx.add(
                "CHILD_MISSING_FROM_CONTENT_MODEL",
                f"typed child {target.xml_tag!r} is absent from the DTD content model",
                location,
            )
