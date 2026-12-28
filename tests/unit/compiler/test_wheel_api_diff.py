"""The offline wheel comparison uses public declarations without loading code."""

from __future__ import annotations

import json
from pathlib import Path
from zipfile import ZipFile

import pytest
from tools.schema_api_diff import SchemaApiDiffError, compare_wheels, main

_ROOT = """from .models import Node, Document, Flags
__all__ = ["Node", "Document", "Flags"]
raise AssertionError("wheel code must not run")
"""
_MODELS = """class Node:
    id: Field[int] = Field(property_id="node.id")
class Document:
    @property
    def pages(self) -> Collection[Node]:
        return self._pages
    def get(self, key: int) -> Node: ...
class Flags(IntEnum):
    FIRST = 1
"""
_CREATION = """from .inputs import *
from .inputs import __all__ as __all__
"""
_INPUTS = """class NodeValues(TypedDict, total=False):
    label: str
__all__ = ["NodeValues"]
"""
_FIELDS = """class _Base:
    def __init__(self, key: str) -> None: ...
class Field(_Base):
    def __init__(self, key: str) -> None: ...
__all__ = ["Field"]
"""


def _wheel(path: Path, *, version: str = "1.0", **overrides: str) -> Path:
    modules = {
        "__init__": _ROOT,
        "models": _MODELS,
        "creation": _CREATION,
        "inputs": _INPUTS,
        "core/fields": _FIELDS,
        "_generated/creation": "class Creation:\n    def create(self) -> Node: ...\n",
        **overrides,
    }
    with ZipFile(path, "w") as archive:
        archive.writestr(
            f"cdxml_om-{version}.dist-info/METADATA", f"Name: cdxml-om\nVersion: {version}\n"
        )
        for name, code in modules.items():
            archive.writestr(f"cdxml_om/{name}.py", code)
    return path


def test_private_relocations_inheritance_and_bodies_do_not_change_signatures(tmp_path: Path):
    old = _wheel(tmp_path / "old.whl")
    new = _wheel(
        tmp_path / "new.whl",
        version="2.0",
        models="from .nested.classes import Document, Flags, Node",
        **{
            "nested/classes": _MODELS.replace("return self._pages", "raise RuntimeError"),
            "core/fields": _FIELDS.replace(
                "class Field(_Base):\n    def __init__(self, key: str) -> None: ...",
                "class Field(_Base): pass",
            ),
        },
    )
    diff = compare_wheels(old, new)
    assert (diff.before_version, diff.after_version, diff.changes) == ("1.0", "2.0", ())
    assert "No public API changes." in diff.to_text()


def test_wheel_diff_includes_models_views_enums_overloads_and_inputs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old = _wheel(tmp_path / "old.whl")
    new = _wheel(
        tmp_path / "new.whl",
        models=_MODELS.replace("Field", "ReadOnlyField")
        .replace("Collection[Node]", "View[Node]")
        .replace("key: int", "key: str")
        .replace("FIRST = 1", "FIRST = 2"),
        inputs=_INPUTS.replace("label: str", "label: Required[str]\n    position: Point2D"),
        **{"_generated/creation": "class Creation:\n    def create(self, x: int) -> Node: ..."},
    )
    args = ["compare-wheels", str(old), str(new), "--format", "json"]
    assert main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["format"] == "cdxml-om-wheel-api-diff"
    changes = {item["path"]: item for item in report["changes"]}
    assert set(changes) == {
        "cdxml_om.Node.id",
        "cdxml_om.Document.pages",
        "cdxml_om.Document.get",
        "cdxml_om.Flags.FIRST",
        "cdxml_om.creation.NodeValues.label",
        "cdxml_om.creation.NodeValues.position",
        "cdxml_om.core.fields.ElementCollection.create.typing",
    }
    assert changes["cdxml_om.Node.id"]["kind"] == "descriptor-changed"
    assert changes["cdxml_om.creation.NodeValues.label"]["breaking"]
    assert not changes["cdxml_om.creation.NodeValues.position"]["breaking"]
    assert main([*args, "--fail-on-breaking"]) == 2
    assert report == json.loads(capsys.readouterr().out)


def test_wheel_exports_removed_methods_and_required_additions(tmp_path: Path) -> None:
    old = _wheel(tmp_path / "old.whl")
    new = _wheel(
        tmp_path / "new.whl",
        __init__=_ROOT.replace(', "Flags"', ""),
        models=_MODELS.replace("    def get(self, key: int) -> Node: ...", ""),
        inputs=_INPUTS.replace("label: str", "label: str\n    x: Required[int]"),
    )
    changes = {item.path: item for item in compare_wheels(old, new).changes}
    assert changes["cdxml_om.Flags"].kind == "class-removed"
    assert changes["cdxml_om.Document.get"].kind == "signature-removed"
    assert changes["cdxml_om.creation.NodeValues.x"].breaking


@pytest.mark.parametrize(
    "source",
    [
        "from . import Node\n__all__ = ['Node']",
        "__all__ = get_exports()",
        "__all__ = ['missing']",
        "def broken(: ...",
    ],
)
def test_invalid_wheel_does_not_report_a_clean_comparison(tmp_path: Path, source: str) -> None:
    path = _wheel(tmp_path / "broken.whl", __init__=source)
    with pytest.raises(SchemaApiDiffError, match="broken.whl"):
        compare_wheels(path, path)


def test_reject_invalid_archive(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "invalid.whl"
    path.write_bytes(b"invalid")
    assert main(["compare-wheels", str(path), str(path)]) == 1
    assert "invalid.whl" in capsys.readouterr().err
