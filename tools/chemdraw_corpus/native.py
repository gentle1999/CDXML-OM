"""Capture original application artwork with ChemDraw's own macOS scripting API."""

from __future__ import annotations

import math
import struct
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from cdxml_om import BoundingBox

from .pixels import GRID, Difference, compare
from .records import REPOSITORY_ROOT, SHA256, CorpusError, encoded_json, mapping, read_json

REFERENCES = REPOSITORY_ROOT / "tests/roundtrip/chemdraw_samples_native.json"

_SCRIPT = Path(__file__).with_name("export.applescript")
_APPLICATION = Path("/Applications/ChemDraw.app")


@dataclass(frozen=True)
class NativeImage:
    version: str
    source_sha256: str
    sha256: str
    width: int
    height: int


def _image(path: Path, version: str, digest: str) -> NativeImage:
    data = path.read_bytes()
    if (
        len(data) < 45
        or not data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
        or not data.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82")
    ):
        raise CorpusError(f"{path}: expected a complete ChemDraw PNG export")
    width, height = struct.unpack(">II", data[16:24])
    if not width or not height or not version:
        raise CorpusError(f"{path}: missing ChemDraw version or empty PNG")
    return NativeImage(version, digest, sha256(data).hexdigest(), width, height)


def _export(name: str, data: bytes, stage: Path) -> NativeImage:
    with TemporaryDirectory(dir=stage, prefix="om-") as directory:
        work = Path(directory)
        copy = work / (work.name + ".cdxml")
        png = work / "export.png"
        copy.write_bytes(data)
        try:
            proc = subprocess.run(
                ["osascript", str(_SCRIPT), str(copy), str(png)],
                text=True,
                capture_output=True,
                timeout=130,
                check=True,
            )
        except subprocess.CalledProcessError as error:
            raise CorpusError(f"{name}: ChemDraw export failed: {error.stderr}") from error
        except subprocess.TimeoutExpired as error:
            raise CorpusError(f"{name}: ChemDraw export timed out") from error
        item = _image(png, proc.stdout.strip(), sha256(data).hexdigest())
        png.replace(stage / Path(name).with_suffix(".png"))
        return item


def capture(
    source: Path,
    dest: Path,
    hashes: dict[str, str],
    *,
    originals: dict[str, Reference] | None = None,
) -> dict[str, NativeImage]:
    """Stage a whole batch so a failed export leaves the previous captures usable."""
    if sys.platform != "darwin" or not _APPLICATION.is_dir():
        raise CorpusError("native capture requires ChemDraw in /Applications on macOS")
    if dest.is_symlink() or dest.resolve() == source.resolve():
        raise CorpusError("use a separate output directory for native PNGs")
    dest.mkdir(exist_ok=True, parents=True)
    result: dict[str, NativeImage] = {}
    with TemporaryDirectory(dir=dest.resolve(), prefix="capture-") as directory:
        stage = Path(directory)
        for name, digest in hashes.items():
            if Path(name).name != name or not name.endswith(".cdxml"):
                raise CorpusError(f"invalid sample filename: {name}")
            data = (source / name).read_bytes()
            if sha256(data).hexdigest() != digest:
                raise CorpusError(f"{name}: sample SHA-256 changed before native export")
            item = _export(name, data, stage)
            if originals is not None and item != originals[name].image:
                raise CorpusError(f"{name}: original ChemDraw export differs from pinned reference")
            result[name] = item
            print(f"{name}: ChemDraw {item.version}, {item.width} × {item.height} px", flush=True)
        manifest = {name: asdict(record) for name, record in result.items()}
        path = stage / "manifest.json"
        path.write_bytes(encoded_json(manifest))
        for name in result:
            png = stage / Path(name).with_suffix(".png")
            png.replace(dest / png.name)
        path.replace(dest / path.name)
    return result


@dataclass(frozen=True)
class Limits:
    changed_pixels: int
    mean_absolute_error: float
    tile_changes: list[int]


@dataclass(frozen=True)
class Reference:
    image: NativeImage
    origin: tuple[int, int]
    limits: Limits

    @property
    def frame(self) -> BoundingBox:
        # ChemDraw rounds the two ends of its export to the pixel grid. Its
        # crop can differ from the CDXML root BoundingBox after opening on Mac.
        # Origins are fixed once in native 300 dpi pixels. Never fit the
        # reference, rescale individual components or re-register a new SVG.
        x, y = self.origin
        scale = 72 / 300
        return BoundingBox(
            x * scale, y * scale, (x + self.image.width) * scale, (y + self.image.height) * scale
        )


@dataclass(frozen=True)
class Comparison:
    original: NativeImage
    created: NativeImage
    rebuilt: NativeImage
    origin: tuple[int, int]
    difference: Difference
    limits: Limits
    regressions: list[str]


def references(hashes: dict[str, str], *, path: Path = REFERENCES) -> dict[str, Reference]:
    rows = mapping(read_json(path), "native references")
    if rows.keys() != hashes.keys():
        raise CorpusError("native reference inventory differs from the sample inventory")
    result: dict[str, Reference] = {}
    for name, row in rows.items():
        try:
            item = NativeImage(**row["image"])
            limits = Limits(**row["limits"])
            x, y = row["origin"]
            valid = (
                item.source_sha256 == hashes[name]
                and SHA256.fullmatch(item.sha256)
                and type(item.version) is str
                and item.version.strip()
                and all(type(v) is int for v in (x, y, item.width, item.height))
                and min(item.width, item.height) > 0
                and type(limits.changed_pixels) is int
                and 0 <= limits.changed_pixels <= item.width * item.height
                and math.isfinite(limits.mean_absolute_error)
                and 0 <= limits.mean_absolute_error <= 255
                and len(limits.tile_changes) == GRID * GRID
                and all(type(v) is int and v >= 0 for v in limits.tile_changes)
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise CorpusError(f"{name}: invalid native reference metadata") from exc
        if not valid:
            raise CorpusError(f"{name}: invalid native reference metadata")
        result[name] = Reference(item, (x, y), limits)
    return result


def verify_capture(
    directory: Path, expected: dict[str, Reference], projects: dict[str, str] | None = None
) -> dict[str, NativeImage]:
    """Bind every PNG to its exact CDXML and the pinned application version."""
    manifest = directory / "manifest.json"
    if not manifest.is_file():
        raise CorpusError(
            f"ChemDraw PNGs are required in {directory}. Use --export-native on macOS, "
            "--native-dir for existing exports or --structure-only to skip native comparison."
        )
    rows = mapping(read_json(manifest), "native export manifest")
    if rows.keys() != expected.keys() or projects is not None and projects.keys() != rows.keys():
        raise CorpusError("missing or unexpected ChemDraw captures in manifest")
    images: dict[str, NativeImage] = {}
    for name, ref in expected.items():
        path = directory / Path(name).with_suffix(".png")
        if not path.is_file():
            raise CorpusError(f"{path}: missing native ChemDraw PNG")
        digest = ref.image.source_sha256 if projects is None else projects[name]
        actual = _image(path, ref.image.version, digest)
        if rows[name] != asdict(actual) or (projects is None and actual != ref.image):
            raise CorpusError(f"{path}: native ChemDraw version, dimensions or SHA-256 changed")
        images[name] = actual
    return images


def measure(
    path: Path,
    ref: Reference,
    svg: str,
    created: NativeImage,
    rebuilt: NativeImage,
    *,
    save_mask: Callable[[bytes], None] | None = None,
) -> Comparison:
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != ref.image.sha256:
        raise CorpusError(f"{path}: native PNG changed during comparison")
    delta = compare(raw, svg, ref.image.width, ref.image.height, save_mask)
    failures: list[str] = []
    # Reopened CDXML has no error budget. Compare the two separate actual
    # application exports with the original, never with each other or our SVG.
    if created.sha256 != ref.image.sha256:
        failures.append("created_png")
    if rebuilt.sha256 != ref.image.sha256:
        failures.append("rebuilt_png")
    if delta.changed_pixels > ref.limits.changed_pixels:
        failures.append("changed_pixels")
    if delta.mean_absolute_error > ref.limits.mean_absolute_error:
        failures.append("mean_absolute_error")
    for i, (actual, limit) in enumerate(
        zip(delta.tile_changes, ref.limits.tile_changes, strict=True)
    ):
        if actual > limit:
            failures.append(f"tile[{i // GRID},{i % GRID}]")
    return Comparison(ref.image, created, rebuilt, ref.origin, delta, ref.limits, failures)
