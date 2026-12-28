"""Extract signatures, descriptors and TypedDict contracts, excluding function bodies."""

from __future__ import annotations

import ast
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from ..report import SchemaApiDiffError
from .source import PACKAGE, Module, WheelSource

_VISIBLE_DUNDERS = {
    "__init__",
    "__iter__",
    "__len__",
    "__getitem__",
    "__get__",
    "__set__",
    "__contains__",
}
_FIELDS = f"{PACKAGE}.core.fields"
_RECORDS = f"{PACKAGE}._generated.creation"


@dataclass(frozen=True, slots=True)
class Member:
    kind: str
    declaration: str | tuple[str, ...]
    required: bool = False


def _signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    decorators = "".join(f"@{ast.unparse(item)} " for item in node.decorator_list)
    kind = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    result = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    return f"{decorators}{kind} {node.name}({ast.unparse(node.args)}){result}"


def _functions(body: list[ast.stmt]) -> Iterator[tuple[str, Member]]:
    groups: dict[str, list[str]] = defaultdict(list)
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("_") and node.name not in _VISIBLE_DUNDERS:
                continue
            groups[node.name].append(_signature(node))
    for name, signatures in groups.items():
        yield name, Member("signature", tuple(signatures))


def _methods(owner: Module, node: ast.ClassDef) -> dict[str, Member]:
    """Include local base methods used by descriptors and collection mixins."""
    methods = dict(_functions(node.body))
    for base in node.bases:
        target = base.value if isinstance(base, ast.Subscript) else base
        if not isinstance(target, ast.Name):
            continue
        declaration = owner.names.get(target.id)
        if isinstance(declaration, ast.ClassDef):
            for name, signature in _methods(owner, declaration).items():
                methods.setdefault(name, signature)
    return methods


def _class(path: str, owner: Module, node: ast.ClassDef) -> Iterator[tuple[str, Member]]:
    bases = [ast.unparse(base) for base in node.bases]
    keywords = [ast.unparse(key) for key in node.keywords]
    decorators = "".join(f"@{ast.unparse(item)} " for item in node.decorator_list)
    header = f"{decorators}class {node.name}({', '.join(bases + keywords)})"
    record = "TypedDict" in bases
    total = "total=False" not in keywords
    dataclass_fields: list[str] = []
    for item in node.body:
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            name = item.target.id
            if name.startswith("_"):
                continue
            if record:
                annotation = ast.unparse(item.annotation)
                required = annotation.startswith("Required[") or (
                    total and not annotation.startswith("NotRequired[")
                )
                yield f"{path}.{name}", Member("creation-key", annotation, required)
            else:
                if "@dataclass" in decorators:
                    dataclass_fields.append(name)
                kind = "descriptor" if isinstance(item.value, ast.Call) else "attribute"
                yield f"{path}.{name}", Member(kind, ast.unparse(item))
        elif isinstance(item, ast.Assign):
            for target in item.targets:
                if isinstance(target, ast.Name) and not target.id.startswith("_"):
                    yield f"{path}.{target.id}", Member("value", ast.unparse(item.value))
    if dataclass_fields:
        header += f" fields({', '.join(dataclass_fields)})"
    yield path, Member("record" if record else "class", header)
    for name, signature in _methods(owner, node).items():
        yield f"{path}.{name}", signature


def _export(source: WheelSource, module: str, name: str) -> Iterator[tuple[str, Member]]:
    path = f"{module}.{name}"
    owner, node = source.resolve(module, name)
    if isinstance(node, ast.ClassDef):
        yield from _class(path, owner, node)
    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        yield path, dict(_functions(owner.body))[node.name]
    elif isinstance(node, (ast.Assign, ast.AnnAssign)):
        # The version value belongs to the report header.
        yield path, Member("binding", "str" if name == "__version__" else ast.unparse(node))
    else:
        raise SchemaApiDiffError(f"unsupported declaration for {path}")


def _creation_overloads(source: WheelSource) -> Iterator[tuple[str, Member]]:
    """The generated receiver overloads are visible only to type checkers."""
    if source.has_module(_RECORDS) and "Creation" in source.module(_RECORDS).names:
        _, cls = source.resolve(_RECORDS, "Creation")
        if isinstance(cls, ast.ClassDef):
            for method, member in _functions(cls.body):
                yield f"{_FIELDS}.ElementCollection.{method}.typing", member


def surface(source: WheelSource) -> dict[str, Member]:
    """Use public import paths so private module moves alone do not produce changes."""
    members: dict[str, Member] = {}
    for module in (PACKAGE, f"{PACKAGE}.creation", _FIELDS):
        if module == PACKAGE or source.has_module(module):
            for name in source.exports(module):
                members.update(_export(source, module, name))
    members.update(_creation_overloads(source))
    return members
