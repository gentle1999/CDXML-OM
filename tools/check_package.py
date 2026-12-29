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
import tomllib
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
INSTALLED_CHECK = PROJECT_ROOT / "tests/package/installed.py"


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
    """Include exactly the runtime files plus the three build inputs."""
    return frozenset({"LICENSE", "README.md", "pyproject.toml"}).union(
        f"src/{name}" for name in required_wheel_package_files(root)
    )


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


def supported_python_versions() -> list[str]:
    metadata = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    versions = [
        match[1]
        for classifier in metadata["project"]["classifiers"]
        if (match := re.fullmatch(r"Programming Language :: Python :: (\d+\.\d+)", classifier))
    ]
    if not versions:
        raise PackageCheckError("no Python minor versions declared in project classifiers")
    return versions


def verify_package(dist_dir: Path | None = None, *, all_python_versions: bool = False) -> None:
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

        interpreters = supported_python_versions() if all_python_versions else [sys.executable]
        for index, interpreter in enumerate(interpreters):
            for label, package_path in (("wheel", wheel_path), ("sdist", sdists[0])):
                venv_path = temporary_path / f"{index}-{label}-runtime-venv"
                _run([uv, "venv", "--python", interpreter, str(venv_path)], cwd=temporary_path)
                python = _venv_python(venv_path)
                _run(
                    [uv, "pip", "install", "--python", str(python), str(package_path)],
                    cwd=temporary_path,
                )
                _run([str(python), "-I", str(INSTALLED_CHECK)], cwd=temporary_path)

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
            "typed creation records, atomic batches and typed mutation/reparse"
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
    parser.add_argument(
        "--all-python-versions",
        action="store_true",
        help="install both packages on every Python minor version declared in pyproject.toml",
    )
    args = parser.parse_args(argv)
    try:
        verify_package(args.dist_dir, all_python_versions=args.all_python_versions)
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
