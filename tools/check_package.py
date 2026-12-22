"""Build and verify the distributable package without development dependencies."""

from __future__ import annotations

import argparse
import ast
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from email.parser import Parser
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

from packaging.utils import canonicalize_name

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_REQUIREMENT_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
_PURE_EXTRA_MARKER = re.compile(
    r"^extra\s*==\s*(['\"])([A-Za-z0-9][A-Za-z0-9._-]*)\1$", re.IGNORECASE
)
_CACHE_DIRECTORIES = {"__pycache__", ".hypothesis", ".mypy_cache", ".pytest_cache", ".ruff_cache"}
_WHEEL_METADATA_FILES = frozenset(
    {"METADATA", "WHEEL", "RECORD", "top_level.txt", "licenses/LICENSE"}
)
IMPORT_CHECK = """
from importlib.metadata import distribution, distributions
from importlib.util import find_spec
from pathlib import Path
import sys

import cdxml_om
from cdxml_om import (
    Bond,
    BondDisplay,
    BondOrder,
    CDXMLDocument,
    ElementList,
    Fragment,
    GenericList,
    BuiltinColor,
    MutationError,
    Node,
    ObjectDeletionError,
    Page,
    Point2D,
    Point3D,
    Represent,
    TagType,
    Text,
)
from cdxml_om._generated.schema_metadata import OBJECT_METADATA

assert Bond.__spec_id__ == "bond"
assert Fragment.__spec_id__ == "fragment"
assert Node.__spec_id__ == "node"
assert Page.__spec_id__ == "page"
assert BondOrder.SINGLE | BondOrder.DOUBLE == 3
assert BondDisplay.SOLID.value == 0
assert len(OBJECT_METADATA) == 53
for spec_id, metadata in OBJECT_METADATA.items():
    assert metadata.python_name in cdxml_om.__all__, metadata.python_name
    public_model = getattr(cdxml_om, metadata.python_name)
    assert public_model.__spec_id__ == spec_id

blocked = {
    "hypothesis",
    "ipykernel",
    "mypy",
    "nbclient",
    "nbformat",
    "packaging",
    "pyright",
    "pytest",
    "pytest-cov",
    "pyyaml",
    "rdkit",
    "ruff",
    "types-pyyaml",
}
installed = {
    item.metadata["Name"].lower().replace("_", "-").replace(".", "-")
    for item in distributions()
    if item.metadata.get("Name")
}
assert not blocked.intersection(installed), blocked.intersection(installed)
package_path = Path(cdxml_om.__file__).resolve()
assert Path(sys.prefix).resolve() in package_path.parents
assert package_path.parent == Path(distribution("cdxml-om").locate_file("cdxml_om")).resolve()
assert cdxml_om.__version__ == distribution("cdxml-om").version
assert find_spec("tools") is None
for module in (
    "hypothesis",
    "ipykernel",
    "mypy",
    "nbclient",
    "nbformat",
    "packaging",
    "pyright",
    "pytest",
    "ruff",
    "yaml",
    "rdkit",
):
    assert find_spec(module) is None, module

source = (
    '<CDXML><fonttable><font id="100" name="Test Font" '
    'charset="iso-8859-1"/></fonttable><page id="1"><fragment id="2">'
    '<n id="3" Element="6" ElementList="NOT 9 17" GenericList="NOT R X"/>'
    '<n id="4" Element="8"/><b id="5" B="3" E="4" Order="1"/>'
    '</fragment><curve id="6" CurvePoints="1 2 3 4" '
    'CurvePoints3D="1 2 3 4 5 6"/>'
    '<t id="9"><s font="100" color="0">label</s></t>'
    '<objecttag id="7" Name="measurement" TagType="Double" Value="1.25"/>'
    '<spectrum id="8">left<objecttag Name="metadata" TagType="String" '
    'Value="nested">nested label</objecttag>right</spectrum>'
    '</page></CDXML>'
)
document = CDXMLDocument.from_string(source)
fragment = document.pages[0].fragments[0]
node = document.get(Node, 3)
bond = document.get(Bond, 5)
assert node is not None and bond is not None
assert fragment.nodes[0] is node
assert bond.begin is node
assert isinstance(document.root, cdxml_om.CDXMLRoot)
assert document.root.pages[0] is document.pages[0]
font = document.font_table.fonts[0]
assert font.charset == "iso-8859-1"
run = document.pages[0].texts[0].runs[0]
assert run.font_resource is font
assert run.color_resource is BuiltinColor.BLACK
assert document.get_or_create_font("Test Font", charset="iso-8859-1") is font
assert document.get_or_create_color(1.0, 1.0, 1.0) is BuiltinColor.WHITE
assert document.color_table is None
created_font_resource = document.get_or_create_font("Smoke Font")
created_color_resource = document.get_or_create_color(0.25, 0.5, 0.75)
run.font_resource = created_font_resource
run.color_resource = created_color_resource
assert run.font_id == created_font_resource.id
assert run.font_resource is created_font_resource
assert run.color_resource is created_color_resource
assert len(document.fonts) == 2
assert len(document.colors) == 3
assert document.get(cdxml_om.Font, 100) is None
assert node.element_list == ElementList((9, 17), negated=True)
assert node.generic_list == GenericList(("R", "X"), negated=True)
curve = document.wrap(document.tree.xpath("//curve")[0])
assert isinstance(curve, cdxml_om.Curve)
assert curve.curve_points == (Point2D(1.0, 2.0), Point2D(3.0, 4.0))
assert curve.curve_points_3d == (Point3D(1.0, 2.0, 3.0), Point3D(4.0, 5.0, 6.0))
object_tag = document.wrap(document.tree.xpath("//objecttag[@Name='measurement']")[0])
assert isinstance(object_tag, cdxml_om.ObjectTag)
assert object_tag.tag_type == TagType.DOUBLE
assert object_tag.value == 1.25
spectrum = document.wrap(document.tree.xpath("//spectrum")[0])
assert isinstance(spectrum, cdxml_om.Spectrum)
assert spectrum.data == "leftright"
spectrum_child = spectrum.raw_element[0]
incoming = document.references_to(node)
assert len(incoming) == 1
assert incoming[0].source is bond
assert incoming[0].property_id == "bond.begin"
document.rename_id(node, 13)
assert document.get(Node, 3) is None
assert document.get(Node, 13) is node
assert bond.raw_reference_id("bond.begin") == 13
assert bond.begin is node
assert document.references_to(node)[0].target_id == 13
before_failed_rename = document.to_string()
node_references_before_failed_rename = document.references_to(node)
existing_node = document.get(Node, 4)
try:
    document.rename_id(node, 4)
except MutationError:
    pass
else:
    raise AssertionError("ID rename must reject a duplicate document ID")
assert document.to_string() == before_failed_rename
assert document.get(Node, 13) is node
assert document.get(Node, 4) is existing_node
node_references_after_failed_rename = document.references_to(node)
assert len(node_references_after_failed_rename) == len(node_references_before_failed_rename) == 1
assert (
    node_references_after_failed_rename[0].source
    is node_references_before_failed_rename[0].source
)
assert node_references_after_failed_rename[0].target_id == 13
assert bond.begin is node
node.charge = 1
node.element_list = ElementList((8, 26))
node.generic_list = GenericList(("R", "Y"))
curve.curve_points = (Point2D(7.0, 8.0), Point2D(9.0, 10.0))
curve.curve_points_3d = (Point3D(7.0, 8.0, 9.0),)
object_tag.value = 2.5
spectrum.data = "replacement"
assert spectrum.raw_element[0] is spectrum_child
created_node = fragment.nodes.create(element=8, position=(2.0, 3.0))
created_bond = fragment.bonds.create(begin=node, end=created_node, order=2)
assert bond.begin is node

before_failed_delete = document.to_string()
try:
    document.delete(created_node)
except ObjectDeletionError as error:
    assert error.target_id == created_node.id
    assert len(error.references) == 1
    assert error.references[0].source is created_bond
else:
    raise AssertionError("safe deletion must reject a referenced node")
assert document.to_string() == before_failed_delete

reparsed = CDXMLDocument.from_string(document.to_string())
reparsed_node = reparsed.get(Node, 13)
reparsed_created_node = reparsed.get(Node, created_node.id)
reparsed_created_bond = reparsed.get(Bond, created_bond.id)
assert reparsed_node is not None and reparsed_created_node is not None
assert reparsed_created_bond is not None
assert reparsed_node.charge == 1
assert reparsed_node.element_list == ElementList((8, 26))
assert reparsed_node.generic_list == GenericList(("R", "Y"))
reparsed_curve = reparsed.wrap(reparsed.tree.xpath("//curve")[0])
assert reparsed_curve.curve_points == (Point2D(7.0, 8.0), Point2D(9.0, 10.0))
assert reparsed_curve.curve_points_3d == (Point3D(7.0, 8.0, 9.0),)
reparsed_font = reparsed.font_table.fonts[0]
assert reparsed_font.charset == "iso-8859-1"
reparsed_object_tag = reparsed.wrap(
    reparsed.tree.xpath("//objecttag[@Name='measurement']")[0]
)
assert reparsed_object_tag.value == 2.5
reparsed_spectrum = reparsed.wrap(reparsed.tree.xpath("//spectrum")[0])
assert reparsed_spectrum.data == "replacement"
assert reparsed_spectrum.raw_element[0].text == "nested label"
assert reparsed_created_bond.begin is reparsed_node
assert reparsed_created_bond.end is reparsed_created_node
reparsed_run = reparsed.pages[0].texts[0].runs[0]
assert reparsed_run.font_resource is reparsed.fonts[1]
assert reparsed_run.font_id == reparsed_run.font_resource.id
assert reparsed_run.color_resource is reparsed.colors[2]

document.delete(created_bond)
document.delete(created_node)
assert document.get(Node, created_node.id) is None
assert document.get(Bond, created_bond.id) is None

ordered_document = CDXMLDocument.from_string('<CDXML><page id="1"/></CDXML>')
ordered_font_table = ordered_document.create_font_table()
ordered_font_table.fonts.create(name="Smoke Font")
ordered_color_table = ordered_document.create_color_table()
ordered_color_table.colors.create(r=0.1, g=0.2, b=0.3)
assert [child.tag for child in ordered_document.root.raw_element] == [
    "colortable",
    "fonttable",
    "page",
]
assert ordered_document.validate().is_valid
invalid_content_document = CDXMLDocument.from_string(
    '<CDXML><page id="1"><scheme id="2"><step id="3"><n id="4" Element="6"/>'
    "</step></scheme></page></CDXML>"
)
assert any(
    issue.code == "invalid-child-choice"
    and issue.category == "structure"
    and issue.element is not None
    and issue.element.xml_tag == "step"
    for issue in invalid_content_document.validate().issues
)

application_compatibility_document = CDXMLDocument.from_string(
    '<CDXML><colortable><color r="0" g="0" b="0"/></colortable>'
    '<fonttable><font id="3" name="Release Sans"/></fonttable>'
    '<page id="1"><fragment id="2">'
    '<n id="0" Element="6" p="0 0"/><n id="4" Element="8" p="10 0"/>'
    '<b id="10" B="0" E="4" Order="1" BondCircularOrdering="11 0 0 12"/>'
    '<b id="11" B="4" E="0" Order="1"/><b id="12" B="0" E="4" Order="1"/>'
    '<t id="20" LineHeight="auto" LabelLineHeight="auto" CaptionLineHeight="auto">'
    '<s font="3" color="0">release smoke</s></t>'
    '<graphic id="30" GraphicType="Symbol" SymbolType="Plus">'
    '<represent attribute="Charge" object="0"/></graphic>'
    '<graphic id="31" GraphicType="Symbol" SymbolType="Minus">'
    '<represent attribute="100" object="4"/></graphic>'
    '</fragment></page></CDXML>'
)
assert application_compatibility_document.validate().is_valid
zero_node = application_compatibility_document.get(Node, 0)
ordered_bond = application_compatibility_document.get(Bond, 10)
assert zero_node is not None and ordered_bond is not None
assert ordered_bond.begin is zero_node
assert application_compatibility_document.get(Node, 0) is zero_node
zero_slot_bonds = ordered_bond.bond_circular_ordering
assert len(zero_slot_bonds) == 4
assert zero_slot_bonds[0] is application_compatibility_document.get(Bond, 11)
assert zero_slot_bonds[1:3] == (None, None)
assert zero_slot_bonds[3] is application_compatibility_document.get(Bond, 12)
assert ordered_bond.raw_reference_ids("dtd.b.bond_circular_ordering") == (11, 0, 0, 12)
assert ordered_bond.raw_attributes["BondCircularOrdering"] == "11 0 0 12"

compatibility_text = application_compatibility_document.get(Text, 20)
assert compatibility_text is not None
assert compatibility_text.line_height == "auto"
assert compatibility_text.label_line_height == "auto"
assert compatibility_text.caption_line_height == "auto"
compatibility_text.line_height = "auto"
compatibility_text.label_line_height = "auto"
compatibility_text.caption_line_height = "auto"

charge_represent = application_compatibility_document.wrap(
    application_compatibility_document.tree.xpath("//represent[@attribute='Charge']")[0]
)
numeric_represent = application_compatibility_document.wrap(
    application_compatibility_document.tree.xpath("//represent[@attribute='100']")[0]
)
assert isinstance(charge_represent, Represent)
assert isinstance(numeric_represent, Represent)
assert charge_represent.attribute_id == "Charge"
assert numeric_represent.attribute_id == 100
charge_represent.attribute_id = "Charge"
numeric_represent.attribute_id = 101
reparsed_compatibility = CDXMLDocument.from_string(application_compatibility_document.to_string())
reparsed_bond = reparsed_compatibility.get(Bond, 10)
reparsed_text = reparsed_compatibility.get(Text, 20)
assert reparsed_bond is not None and reparsed_text is not None
assert reparsed_bond.raw_reference_ids("dtd.b.bond_circular_ordering") == (11, 0, 0, 12)
assert reparsed_bond.bond_circular_ordering[1:3] == (None, None)
assert reparsed_compatibility.get(Node, 0) is not None
assert reparsed_text.line_height == "auto"
assert reparsed_text.label_line_height == "auto"
assert reparsed_text.caption_line_height == "auto"
reparsed_charge = reparsed_compatibility.wrap(
    reparsed_compatibility.tree.xpath("//represent[@object='0']")[0]
)
reparsed_numeric = reparsed_compatibility.wrap(
    reparsed_compatibility.tree.xpath("//represent[@object='4']")[0]
)
assert isinstance(reparsed_charge, Represent)
assert isinstance(reparsed_numeric, Represent)
assert reparsed_charge.attribute_id == "Charge"
assert reparsed_numeric.attribute_id == 101
"""


class PackageCheckError(RuntimeError):
    """Raised when a built distribution does not meet package guarantees."""


def _version_from_text(text: str, *, source: str) -> str:
    try:
        module = ast.parse(text, filename=source)
    except SyntaxError as exc:
        raise PackageCheckError(f"could not parse version source {source}: {exc}") from exc

    matches: list[str] = []
    for statement in module.body:
        target: ast.expr | None = None
        value: ast.expr | None = None
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            target = statement.targets[0]
            value = statement.value
        elif isinstance(statement, ast.AnnAssign):
            target = statement.target
            value = statement.value
        if isinstance(target, ast.Name) and target.id == "__version__":
            if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
                raise PackageCheckError(f"{source} must assign __version__ a literal string")
            matches.append(value.value)
    if len(matches) != 1:
        raise PackageCheckError(
            f"expected one literal __version__ assignment in {source}, found {len(matches)}"
        )
    return matches[0]


def read_source_version(path: Path = PROJECT_ROOT / "src/cdxml_om/_version.py") -> str:
    """Read the canonical version without importing the package runtime."""
    return _version_from_text(path.read_text(encoding="utf-8"), source=str(path))


def required_sdist_files(root: Path = PROJECT_ROOT) -> frozenset[str]:
    """Return the allowlisted files needed to build the runtime package from an sdist."""
    required = {
        "LICENSE",
        "README.md",
        "pyproject.toml",
    }
    package_directory = root / "src/cdxml_om"
    required.update(
        path.relative_to(root).as_posix()
        for path in package_directory.rglob("*")
        if path.is_file()
        and not _CACHE_DIRECTORIES.intersection(path.relative_to(root).parts)
        and path.suffix not in {".pyc", ".pyo"}
    )
    return frozenset(required)


def required_wheel_package_files(root: Path = PROJECT_ROOT) -> frozenset[str]:
    """Return runtime package files that may appear at the wheel's import root."""
    package_directory = root / "src/cdxml_om"
    return frozenset(
        path.relative_to(root / "src").as_posix()
        for path in package_directory.rglob("*")
        if path.is_file()
        and not _CACHE_DIRECTORIES.intersection(path.relative_to(root).parts)
        and path.suffix not in {".pyc", ".pyo"}
    )


def verify_mandatory_requirements(
    requirements: list[str], *, optional_extras: frozenset[str] = frozenset({"dev"})
) -> None:
    """Require lxml to be the only mandatory wheel dependency.

    Requirements guarded only by a declared optional extra are optional. Other
    environment markers are treated as mandatory conservatively.
    """
    mandatory_names: list[str] = []
    for requirement in requirements:
        base, separator, marker = requirement.partition(";")
        optional_marker = _PURE_EXTRA_MARKER.fullmatch(marker.strip()) if separator else None
        if optional_marker is not None and optional_marker.group(2) in optional_extras:
            continue
        name_match = _REQUIREMENT_NAME.match(base)
        if name_match is None:
            raise PackageCheckError(f"could not parse dependency requirement {requirement!r}")
        normalized_name = re.sub(r"[-_.]+", "-", name_match.group(1)).lower()
        mandatory_names.append(normalized_name)

    if mandatory_names != ["lxml"]:
        raise PackageCheckError(
            f"expected only lxml as a mandatory requirement, found {mandatory_names!r}"
        )


def verify_wheel(
    wheel_path: Path,
    *,
    expected_version: str | None = None,
    source_root: Path = PROJECT_ROOT,
) -> str:
    """Check wheel contents, version, typing marker, and runtime dependencies."""
    with ZipFile(wheel_path) as wheel:
        members = {name.rstrip("/") for name in wheel.namelist() if not name.endswith("/")}
        unsafe_members = sorted(
            name
            for name in members
            if PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts
        )
        if unsafe_members:
            raise PackageCheckError(f"wheel contains unsafe archive paths: {unsafe_members!r}")
        if "cdxml_om/py.typed" not in members:
            raise PackageCheckError("wheel is missing cdxml_om/py.typed")

        metadata_paths = [name for name in members if name.endswith(".dist-info/METADATA")]
        if len(metadata_paths) != 1:
            raise PackageCheckError(f"expected one wheel METADATA file, found {metadata_paths!r}")
        metadata_path = metadata_paths[0]
        metadata_text = wheel.read(metadata_path).decode("utf-8")

    metadata = Parser().parsestr(metadata_text)
    package_name = metadata.get("Name")
    if package_name is None or canonicalize_name(package_name) != "cdxml-om":
        raise PackageCheckError(
            f"wheel distribution name must be 'cdxml-om', found {package_name!r}"
        )
    verify_mandatory_requirements(
        metadata.get_all("Requires-Dist", []),
        optional_extras=frozenset(metadata.get_all("Provides-Extra", [])),
    )
    version = metadata.get("Version")
    if not version:
        raise PackageCheckError("wheel METADATA is missing Version")
    if expected_version is not None and version != expected_version:
        raise PackageCheckError(
            f"wheel version {version!r} does not match source version {expected_version!r}"
        )

    dist_info = metadata_path.rsplit("/", 1)[0]
    expected_dist_info = f"cdxml_om-{version}.dist-info"
    if dist_info != expected_dist_info:
        raise PackageCheckError(
            f"wheel metadata directory {dist_info!r} does not match {expected_dist_info!r}"
        )
    runtime_files = required_wheel_package_files(source_root)
    unexpected = sorted(
        name
        for name in members
        if not (
            name in runtime_files
            or (
                name.startswith(f"{dist_info}/")
                and name.removeprefix(f"{dist_info}/") in _WHEEL_METADATA_FILES
            )
        )
    )
    missing = sorted(runtime_files - members)
    if unexpected or missing:
        details: list[str] = []
        if unexpected:
            details.append(f"unexpected wheel files: {unexpected!r}")
        if missing:
            details.append(f"wheel is missing runtime files: {missing!r}")
        raise PackageCheckError("; ".join(details))
    return version


def verify_sdist(
    sdist_path: Path,
    *,
    expected_version: str | None = None,
    source_root: Path = PROJECT_ROOT,
) -> str:
    """Check the source-package allowlist and ensure metadata/source share one version."""
    with tarfile.open(sdist_path, mode="r:gz") as sdist:
        all_members = sdist.getmembers()
        unsafe_members = sorted(
            member.name
            for member in all_members
            if PurePosixPath(member.name).is_absolute() or ".." in PurePosixPath(member.name).parts
        )
        if unsafe_members:
            raise PackageCheckError(f"sdist contains unsafe archive paths: {unsafe_members!r}")
        non_regular = sorted(
            member.name for member in all_members if not member.isdir() and not member.isfile()
        )
        if non_regular:
            raise PackageCheckError(f"sdist contains non-regular files: {non_regular!r}")
        members = {member.name: member for member in all_members if member.isfile()}
        files = [PurePosixPath(name) for name in members]
    roots = {path.parts[0] for path in files if path.parts}
    if len(roots) != 1:
        raise PackageCheckError(f"expected one sdist root directory, found {sorted(roots)!r}")
    root = next(iter(roots))
    included = {
        PurePosixPath(*path.parts[1:]).as_posix()
        for path in files
        if path.parts and path.parts[0] == root
    }
    required = required_sdist_files(source_root)
    missing = sorted(required - included)
    if missing:
        raise PackageCheckError(f"sdist is missing essential project files: {missing!r}")
    unexpected = sorted(included - required - {"PKG-INFO", ".gitignore"})
    if unexpected:
        raise PackageCheckError(
            f"sdist contains files outside the runtime allowlist: {unexpected!r}"
        )

    metadata_path = f"{root}/PKG-INFO"
    version_source_path = f"{root}/src/cdxml_om/_version.py"
    if metadata_path not in members:
        raise PackageCheckError("sdist is missing PKG-INFO")
    if version_source_path not in members:
        raise PackageCheckError("sdist is missing the canonical package version source")

    with tarfile.open(sdist_path, mode="r:gz") as sdist:
        metadata_member = sdist.extractfile(metadata_path)
        version_member = sdist.extractfile(version_source_path)
        if metadata_member is None or version_member is None:
            raise PackageCheckError("sdist version files could not be read")
        metadata = Parser().parsestr(metadata_member.read().decode("utf-8"))
        source_version = _version_from_text(
            version_member.read().decode("utf-8"), source=version_source_path
        )

    package_name = metadata.get("Name")
    if package_name is None or canonicalize_name(package_name) != "cdxml-om":
        raise PackageCheckError(
            f"sdist distribution name must be 'cdxml-om', found {package_name!r}"
        )
    metadata_version = metadata.get("Version")
    if not metadata_version:
        raise PackageCheckError("sdist PKG-INFO is missing Version")
    if metadata_version != source_version:
        raise PackageCheckError(
            f"sdist PKG-INFO version {metadata_version!r} does not match its source version "
            f"{source_version!r}"
        )
    if expected_version is not None and metadata_version != expected_version:
        raise PackageCheckError(
            f"sdist version {metadata_version!r} does not match source version {expected_version!r}"
        )
    return metadata_version


def _run(command: list[str], *, cwd: Path) -> None:
    subprocess.run(command, cwd=cwd, check=True)


def _venv_python(venv_path: Path) -> Path:
    if sys.platform == "win32":
        return venv_path / "Scripts" / "python.exe"
    return venv_path / "bin" / "python"


def verify_package(dist_dir: Path | None = None) -> None:
    uv = shutil.which("uv")
    if uv is None:
        raise PackageCheckError("uv must be installed and available on PATH")

    with tempfile.TemporaryDirectory(prefix="cdxml-om-package-check-") as temporary:
        temporary_path = Path(temporary)
        if dist_dir is None:
            build_path = temporary_path / "dist"
            build_path.mkdir()
            _run([uv, "build", "--out-dir", str(build_path)], cwd=PROJECT_ROOT)
        else:
            build_path = dist_dir.resolve()
            if not build_path.is_dir():
                raise PackageCheckError(f"distribution directory does not exist: {dist_dir}")

        wheels = sorted(build_path.glob("*.whl"))
        sdists = sorted(build_path.glob("*.tar.gz"))
        if len(wheels) != 1 or len(sdists) != 1:
            raise PackageCheckError(
                f"expected one wheel and one sdist, found {wheels!r} and {sdists!r}"
            )
        wheel_path = wheels[0]
        source_version = read_source_version()
        try:
            wheel_version = verify_wheel(wheel_path, expected_version=source_version)
            sdist_version = verify_sdist(sdists[0], expected_version=source_version)
        except (BadZipFile, EOFError, tarfile.TarError, UnicodeDecodeError) as exc:
            raise PackageCheckError(f"distribution archive could not be read: {exc}") from exc
        if wheel_version != sdist_version:
            raise PackageCheckError(
                f"wheel version {wheel_version!r} does not match sdist version {sdist_version!r}"
            )

        for label, package_path in (("wheel", wheel_path), ("sdist", sdists[0])):
            venv_path = temporary_path / f"{label}-runtime-venv"
            _run(
                [uv, "venv", "--python", sys.executable, str(venv_path)],
                cwd=temporary_path,
            )
            python = _venv_python(venv_path)
            _run(
                [uv, "pip", "install", "--python", str(python), str(package_path)],
                cwd=temporary_path,
            )
            _run([str(python), "-I", "-c", IMPORT_CHECK], cwd=temporary_path)

        print(
            f"Verified version {source_version} in wheel and sdist: "
            f"{wheels[0].name}, {sdists[0].name}"
        )
        with ZipFile(wheel_path) as wheel_archive:
            wheel_files = [
                name for name in wheel_archive.namelist() if name and not name.endswith("/")
            ]
        with tarfile.open(sdists[0], mode="r:gz") as sdist_archive:
            sdist_files = [member for member in sdist_archive.getmembers() if member.isfile()]
        wheel_runtime_count = sum(name.startswith("cdxml_om/") for name in wheel_files)
        sdist_runtime_count = sum(
            PurePosixPath(member.name).parts[1:3] == ("src", "cdxml_om") for member in sdist_files
        )
        print(
            "Distribution archive audit: "
            f"wheel={len(wheel_files)} files ({wheel_runtime_count} runtime), "
            f"{wheel_path.stat().st_size:,} compressed bytes; "
            f"sdist={len(sdist_files)} files ({sdist_runtime_count} runtime), "
            f"{sdists[0].stat().st_size:,} compressed bytes"
        )
        print(
            "Verified sdist contents, py.typed, lxml-only mandatory metadata, "
            "all 53 public model exports, isolated wheel and sdist installs, irregular/contextual "
            "runtime imports, indexed identity/reference lookup, atomic ID rename, reference-safe "
            "deletion, resource resolution/mutation, legal content-model insertion and validation, "
            "and typed mutation/reparse"
        )
        if dist_dir is not None:
            print(f"Verified prebuilt distributions in {build_path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dist-dir",
        type=Path,
        help="verify and smoke-test existing distributions without rebuilding",
    )
    args = parser.parse_args(argv)
    try:
        verify_package(args.dist_dir)
    except PackageCheckError as exc:
        print(f"Package verification failed: {exc}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as exc:
        print(
            f"Package verification command failed with exit code {exc.returncode}",
            file=sys.stderr,
        )
        return exc.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
