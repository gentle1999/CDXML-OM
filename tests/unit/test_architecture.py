"""Enforce the import boundaries of runtime code, generation and evidence tools."""

from __future__ import annotations

import ast
import sys
from graphlib import TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path

from tests.paths import ROOT


class _Imports(ast.NodeVisitor):
    """Collect static imports, including local imports, excluding type-only blocks."""

    def __init__(self, package: str, modules: set[str]) -> None:
        self.package = package
        self.modules = modules
        self.names: set[str] = set()

    def visit_If(self, node: ast.If) -> None:
        if ast.unparse(node.test) in {"TYPE_CHECKING", "typing.TYPE_CHECKING"}:
            for statement in node.orelse:
                self.visit(statement)
        else:
            self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        self.names.update(alias.name for alias in node.names)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        base = resolve_name("." * node.level + (node.module or ""), self.package)
        for alias in node.names:
            child = f"{base}.{alias.name}"
            self.names.add(child if child in self.modules else base)


def _imports(folder: Path) -> dict[str, set[str]]:
    files = {}
    for path in folder.rglob("*.py"):
        parts = path.relative_to(folder.parent).with_suffix("").parts
        if parts[-1] == "__init__":
            parts = parts[:-1]
        files[".".join(parts)] = path
    modules = set(files)
    result = {}
    for name, path in files.items():
        package = name if path.stem == "__init__" else name.rpartition(".")[0]
        visitor = _Imports(package, modules)
        visitor.visit(ast.parse(path.read_text(encoding="utf-8"), str(path)))
        result[name] = visitor.names
    return result


def _check_cycles(graph: dict[str, set[str]]) -> None:
    sorter = TopologicalSorter({key: names & graph.keys() for key, names in graph.items()})
    assert len(list(sorter.static_order())) == len(graph)


# The handwritten declarations must load before any generated classes. The two
# consumers of the schema (validation and editing) do not import one another.
_PRIMITIVES = {
    "core",
    "content_model",
    "elements",
    "errors",
    "fields",
    "geometry",
    "handles",
    "markers",
    "models",
    "resources",
    "revisions",
    "transactions",
    "values",
    "views",
}
_ALLOWED = {
    "primitives": set(),
    "_generated": {"primitives"},
    "codecs": {"primitives", "_generated"},
    "schema": {"primitives", "_generated", "codecs"},
    "ids": {"primitives", "_generated", "codecs", "schema"},
    "registry": {"primitives", "_generated", "codecs", "schema", "ids"},
    "editing": {
        "primitives",
        "_generated",
        "codecs",
        "schema",
        "ids",
        "registry",
        "geometry",
        "layout",
    },
    "io": {"primitives"},
    "validation": {"primitives", "_generated", "codecs", "schema"},
    "creation": {"_generated"},
    "canvas": {"primitives", "_generated", "document", "geometry", "ids"},
    "geometry": {"primitives", "_generated"},
    "layout": {"primitives", "_generated", "geometry"},
    "svg": {"primitives", "_generated", "_version", "geometry"},
    "svg_cli": {"primitives", "document", "svg"},
    "document": {
        "primitives",
        "_version",
        "ids",
        "_generated",
        "schema",
        "registry",
        "editing",
        "io",
        "validation",
        "svg",
    },
    "_version": set(),
}


def _layer(name: str) -> str:
    if name == "cdxml_om.svg.__main__":
        return "svg_cli"
    if name == "cdxml_om":
        return "public"
    first, *parts = name.removeprefix("cdxml_om.").split(".")
    if first != "core":
        return first
    area = parts[0] if parts else "core"
    return "primitives" if area in _PRIMITIVES else area


# Each subpackage exposes a narrow interface to its siblings. Only the
# document's logical session combines the scheduler with the solver.
_LAYOUT_IMPORTS = {
    "": {"engine", "followers", "plan", "scene"},
    "logical": {"engine", "scene", "schedule"},
    "plan": set(),
    "scene": {"plan"},
    "schedule": {"scene"},
    "followers": {"plan"},
    "engine": {"followers", "plan", "scene"},
}


def _check_layout(graph: dict[str, set[str]]) -> None:
    prefix = "cdxml_om.layout"
    violations = []
    for name, dependencies in graph.items():
        if _layer(name) != "layout":
            continue
        area = name.removeprefix(prefix).lstrip(".").partition(".")[0]
        assert area in _LAYOUT_IMPORTS, f"unassigned layout module {name}"
        for dependency in dependencies:
            if dependency == prefix:
                violations.append((name, dependency))
            elif dependency.startswith(prefix + "."):
                peer = dependency.removeprefix(prefix + ".")
                if peer.partition(".")[0] != area and peer not in _LAYOUT_IMPORTS[area]:
                    violations.append((name, dependency))
    assert not violations, sorted(violations)


def test_runtime_imports_follow_the_dependency_graph() -> None:
    graph = _imports(ROOT / "src/cdxml_om")
    violations = []
    for name, dependencies in graph.items():
        layer = _layer(name)
        allowed = set(_ALLOWED) if layer == "public" else _ALLOWED[layer]
        for dependency in dependencies:
            package = dependency.split(".")[0]
            if layer in {"canvas", "document"} and dependency.startswith("cdxml_om.core.ids"):
                violations.append((name, dependency))
            if layer in {"canvas", "layout", "geometry"} and package == "lxml":
                violations.append((name, dependency))
            if package not in sys.stdlib_module_names and package not in {"cdxml_om", "lxml"}:
                violations.append((name, dependency))
            if package == "cdxml_om" and (
                dependency not in graph or _layer(dependency) not in allowed | {layer}
            ):
                violations.append((name, dependency))
    assert not violations, sorted(violations)
    # Catch cycles within packages, including cycles through generated re-exports.
    _check_cycles(graph)
    _check_layout(graph)


def test_numbering_and_savepoints_do_not_import_xml_or_their_consumers() -> None:
    graph = _imports(ROOT / "src/cdxml_om")
    pure = {
        "cdxml_om.core.elements": set(),
        "cdxml_om.core.geometry": set(),
        "cdxml_om.core.handles": set(),
        "cdxml_om.core.ids.allocator": {
            "cdxml_om._generated._metadata",
            "cdxml_om.core.errors",
            "cdxml_om.core.handles",
        },
    }
    for name, allowed in pure.items():
        imports = {dep for dep in graph[name] if dep.split(".")[0] not in sys.stdlib_module_names}
        assert imports <= allowed, (name, imports - allowed)


def test_all_id_allocators_and_batches_belong_to_the_document_registry() -> None:
    root = ROOT / "src/cdxml_om"
    owners = {
        "IdRegistry": "core/registry/objects.py",
        "IdManager": "core/ids/registry.py",
        "IdBatch": "core/ids/registry.py",
    }
    callers = {name: set() for name in owners}
    for path in root.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        if not any(name in source for name in owners):
            continue
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Call):
                name = ast.unparse(node.func).rsplit(".", 1)[-1]
                if name in owners:
                    callers[name].add(path.relative_to(root).as_posix())
    assert callers == {name: {owner} for name, owner in owners.items()}


def test_canvas_definitions_have_no_document_or_rendering_dependencies() -> None:
    # The facade and the adapters join the two worlds. All logical definitions
    # must remain reusable without a native document, XML tree or SVG writer.
    graph = _imports(ROOT / "src/cdxml_om")
    root = "cdxml_om.canvas"
    definitions = {
        name
        for name in graph
        if name.startswith(root + ".") and not name.startswith(root + ".adapters")
    }
    assert root + ".drawing" in definitions
    # Shared primitives are stdlib-only, checked separately. Each domain
    # definition has access to its own vocabulary and no document machinery.
    allowed = definitions | {"cdxml_om.core.handles"}
    for name in definitions:
        for dependency in graph[name]:
            if name == root + ".coordinates" and dependency == "cdxml_om.core.geometry":
                continue
            if name == root + ".chemistry" and dependency == "cdxml_om.core.elements":
                continue
            if dependency.startswith("cdxml_om") or dependency.startswith("lxml"):
                assert dependency in allowed, (name, dependency)


def test_layout_exposes_the_public_measurement_and_editing_api() -> None:
    from cdxml_om import layout

    exports = {
        "FrameOrigin",
        "Layout",
        "Reflow",
        "TagOrigin",
        "measure_fragment",
        "measure_text",
        "on_field",
        "on_membership",
    }
    assert exports <= set(layout.__all__)
    assert all(callable(getattr(layout, name)) for name in exports)


def test_schema_tools_keep_the_compiler_independent_of_evidence_and_runtime() -> None:
    graph = _imports(ROOT / "tools")
    # These tools must work before generating or installing the runtime.
    dependencies = {
        "schema_compiler": set(),
        "schema_importer": {"schema_compiler"},
        "schema_api_diff": {"schema_compiler"},
        "spec_evidence": {"schema_importer"},
    }
    violations = []
    for name, imports in graph.items():
        tool = name.removeprefix("tools.").partition(".")[0]
        if tool not in dependencies:
            continue
        allowed = dependencies[tool] | {tool}
        if name == "tools.schema_compiler.__main__":
            # Only the CLI dispatches coverage commands, loaded on demand.
            allowed.add("schema_coverage")
        for dependency in imports:
            if dependency.startswith("tools."):
                if dependency.split(".")[1] not in allowed:
                    violations.append((name, dependency))
            elif dependency.split(".")[0] == "cdxml_om":
                violations.append((name, dependency))
    assert not violations, sorted(violations)
    _check_cycles(graph)
