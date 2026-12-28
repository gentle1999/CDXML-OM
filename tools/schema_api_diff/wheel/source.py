"""Resolve the package's static exports directly in a wheel, without importing it."""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from email.parser import BytesHeaderParser
from importlib.util import resolve_name
from zipfile import ZipFile

from ..report import SchemaApiDiffError

PACKAGE = "cdxml_om"


@dataclass(frozen=True, slots=True)
class Import:
    module: str
    name: str


def _runtime_body(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    for statement in body:
        if isinstance(statement, ast.If) and ast.unparse(statement.test) in {
            "TYPE_CHECKING",
            "typing.TYPE_CHECKING",
        }:
            yield from _runtime_body(statement.orelse)
        else:
            yield statement


class Module:
    """Keep the declarations, re-exports and explicit star imports of one module."""

    def __init__(self, tree: ast.Module, package: str) -> None:
        self.names: dict[str, ast.stmt | Import] = {}
        self.stars: list[str] = []
        self.body = list(_runtime_body(tree.body))
        for statement in self.body:
            if isinstance(statement, ast.ImportFrom):
                source = resolve_name("." * statement.level + (statement.module or ""), package)
                for alias in statement.names:
                    if alias.name == "*":
                        self.stars.append(source)
                    else:
                        self.names[alias.asname or alias.name] = Import(source, alias.name)
            elif isinstance(statement, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                self.names[statement.name] = statement
            elif isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
                self.names[statement.target.id] = statement
            elif isinstance(statement, ast.Assign):
                for target in statement.targets:
                    if isinstance(target, ast.Name):
                        self.names[target.id] = statement


class WheelSource:
    """Parse only modules reached from the public declarations."""

    def __init__(self, archive: ZipFile) -> None:
        self._archive = archive
        self._modules: dict[str, Module] = {}
        self._files: dict[str, tuple[str, bool]] = {}
        for filename in archive.namelist():
            if not filename.startswith(f"{PACKAGE}/") or not filename.endswith((".py", ".pyi")):
                continue
            stem = filename.rsplit(".", 1)[0]
            package = stem.endswith("/__init__")
            module = stem.removesuffix("/__init__").replace("/", ".")
            existing = self._files.get(module)
            if existing is not None:
                previous, was_package = existing
                if package != was_package or filename == previous:
                    raise SchemaApiDiffError(f"ambiguous wheel module {module!r}")
                if previous.endswith(".pyi"):
                    continue
            self._files[module] = filename, package

    def has_module(self, name: str) -> bool:
        return name in self._files

    def module(self, name: str) -> Module:
        if name not in self._files:
            raise SchemaApiDiffError(f"wheel has no Python source for {name!r}")
        if name not in self._modules:
            filename, is_package = self._files[name]
            source = self._archive.read(filename)
            package = name if is_package else name.rpartition(".")[0]
            self._modules[name] = Module(ast.parse(source, filename=filename), package)
        return self._modules[name]

    def resolve(self, module: str, name: str) -> tuple[Module, ast.stmt]:
        seen: set[tuple[str, str]] = set()
        while (module, name) not in seen:
            seen.add((module, name))
            source = self.module(module)
            node = source.names.get(name)
            if isinstance(node, Import):
                module, name = node.module, node.name
            elif node is not None:
                return source, node
            elif name == "__all__":
                raise SchemaApiDiffError(f"{module} has no static __all__ declaration")
            else:
                matches = [target for target in source.stars if name in self.exports(target)]
                if len(matches) != 1:
                    raise SchemaApiDiffError(f"cannot resolve exported name {module}.{name}")
                module = matches[0]
        raise SchemaApiDiffError(f"cyclic re-export of {module}.{name}")

    def exports(self, name: str) -> tuple[str, ...]:
        _, declaration = self.resolve(name, "__all__")
        if isinstance(declaration, (ast.Assign, ast.AnnAssign)):
            value = declaration.value
            if isinstance(value, (ast.List, ast.Tuple)):
                names = tuple(
                    node.value
                    for node in value.elts
                    if isinstance(node, ast.Constant) and isinstance(node.value, str)
                )
                if len(names) == len(value.elts) == len(set(names)):
                    return names
        raise SchemaApiDiffError(f"{name} needs a static __all__ list or tuple of unique names")

    def version(self) -> str:
        metadata = [
            name
            for name in self._archive.namelist()
            if name.endswith(".dist-info/METADATA") and name.count("/") == 1
        ]
        if len(metadata) != 1:
            raise SchemaApiDiffError("expected one wheel METADATA file")
        header = BytesHeaderParser().parsebytes(self._archive.read(metadata[0]))
        if header.get("Name", "").lower().replace("_", "-") != "cdxml-om":
            raise SchemaApiDiffError("expected a cdxml-om distribution")
        version = header.get("Version", "").strip()
        if not version:
            raise SchemaApiDiffError("wheel METADATA has no distribution version")
        return version
