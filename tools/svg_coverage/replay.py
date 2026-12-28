"""Replay the archived edit operations on live objects, with no saved C geometry."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from cdxml_om import Arrow, CDXMLDocument
from cdxml_om.svg import render_page
from tools.chemdraw_corpus import REPOSITORY_ROOT, controlled_edit, load_corpus
from tools.chemdraw_corpus.records import mapping, read_json, string
from tools.svg_compare import artwork_bytes
from tools.svg_compare.report import png_size

from .samples import EXPERIMENTS, Sample, references, samples

_INPUTS = EXPERIMENTS / "02/inputs"


def _mode(operation: str) -> str:
    for prefix, mode in (
        ("Move the first node ", "node-x"),
        ("Move embedded object ", "image-x"),
        ("Change the first run ", "font"),
        ("Append ! ", "text"),
        ("Set ", "color"),
    ):
        if operation.startswith(prefix):
            return mode
    raise ValueError(f"unknown controlled operation {operation!r}")


@dataclass(frozen=True, slots=True)
class Trial:
    name: str
    source: Path
    original: Path
    target: Sample
    operation: str
    candidate_hash: str

    @property
    def mode(self) -> str:
        return _mode(self.operation)

    def edit(self, *, manual: bool = False) -> CDXMLDocument:
        """Use the library default for the test, and opt out only for the control."""
        document = CDXMLDocument.from_file(self.source)
        if manual:
            document.auto_layout = False
        actual = controlled_edit(document, self.mode)
        expected = self.operation
        if (
            actual != expected
            and self.source != self.original
            and expected.startswith("Set arrow ")
        ):
            # ChemDraw may assign the previous ID to a compatibility graphic.
            old = CDXMLDocument.from_file(self.original).find(Arrow)[0]
            new = document.find(Arrow)[0]
            if (old.head_3d, old.tail_3d) == (new.head_3d, new.tail_3d):
                expected = expected.replace(f"arrow {old.id} ", f"arrow {new.id} ")
        if actual != expected:
            raise ValueError(f"{self.name}: expected {expected!r}, applied {actual!r}")
        if manual and self.source == self.original:
            if sha256(document.to_string().encode()).hexdigest() != self.candidate_hash:
                raise ValueError(f"{self.name}: single-field edit differs from archived input")
        return document


def trials() -> list[Trial]:
    """Bind the original corpus entries and reopened B files to the same operations."""
    reference = references(samples())
    fixtures = {fixture.fixture_id: fixture for fixture in load_corpus().fixtures}
    result: list[Trial] = []
    for key, saved in sorted(reference.items()):
        if not key.startswith("B"):
            continue
        target = reference["C" + key[1:]]
        sidecar = _INPUTS / f"pair-{key[1:]}.candidates.json"
        spec = mapping(read_json(sidecar), key)
        fixture = fixtures.get(string(spec.get("fixture_id"), key))
        if fixture is None or (spec.get("source_file"), spec.get("source_sha256")) != (
            fixture.file,
            fixture.sha256,
        ):
            raise ValueError(f"{key}: unverified edit source")
        original = REPOSITORY_ROOT / fixture.file
        candidate = mapping(spec["candidates"][1], key)
        digest = sha256((_INPUTS / f"{target.name}.cdxml").read_bytes()).hexdigest()
        if (
            candidate.get("file") != f"{target.name}.cdxml"
            or candidate.get("sha256") != digest
            or candidate.get("scenario") != "controlled-edit-save-reopen"
        ):
            raise ValueError(f"{key}: invalid edit candidate")
        operation = string(candidate["operation"], key)
        for stage, source in (("original", original), ("saved", saved.source)):
            result.append(
                Trial(f"{stage}/{target.name}", source, original, target, operation, digest)
            )
    return result


@dataclass(frozen=True, slots=True)
class Replay:
    trial: Trial
    size: tuple[int, int]
    svg: str
    control: str
    xml: str

    def hashes(self) -> dict[str, str]:
        return {
            "source": sha256(self.trial.source.read_bytes()).hexdigest(),
            "png": sha256(self.trial.target.pair().reference.read_bytes()).hexdigest(),
            "edited": sha256(self.xml.encode()).hexdigest(),
            "svg": sha256(artwork_bytes(self.svg)).hexdigest(),
            "control_svg": sha256(artwork_bytes(self.control)).hexdigest(),
        }


def replay(trial: Trial) -> Replay:
    document = trial.edit()
    xml = document.to_string()
    size = png_size(trial.target.pair().reference)
    svg = document.to_svg(strict=True, raster_size=size)
    if document.to_string() != xml:
        raise ValueError(f"{trial.name}: rendering mutated the OM")
    reopened = CDXMLDocument.from_string(xml)
    if render_page(reopened.pages[0], strict=True, raster_size=size).svg != svg:
        raise ValueError(f"{trial.name}: SVG changed after CDXML round trip")
    control = trial.edit(manual=True).to_svg(strict=True, raster_size=size)
    return Replay(trial, size, svg, control, xml)
