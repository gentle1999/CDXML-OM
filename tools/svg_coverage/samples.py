"""Join drawing cases to existing evidence without changing the acquisition manifest."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from tools.chemdraw_corpus import REPOSITORY_ROOT, load_corpus
from tools.svg_compare.report import Pair, png_size

FIXTURES = REPOSITORY_ROOT / "tests/fixtures"
EXPERIMENTS = FIXTURES / "chemdraw/experiments"
REFERENCES = FIXTURES / "svg/reference"
FENG = FIXTURES / "literature/feng-2026"
BASELINE = FIXTURES / "svg/measurements.json"
FENG_CREDIT = (
    "Bin Feng, Guorong Li, Yafei Gao, Nobuyuki Yamamoto, Maren Pink, Qian Peng, "
    "Jeremy M. Smith (2026). Hydrogen Isotope Exchange in Pyridine Catalyzed by an Iron(II) "
    "Imido Complex: Counterion‐Directed Regioselectivity. https://doi.org/10.1002/anie.4646822 "
    "© 2026 The Authors. CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ · "
    "CDX name metadata removed. CDX from supporting information saved as CDXML in "
    "ChemDraw 25.5.0.5789. PNG from a single-page preview copy. SVG redrawn by CDXML-OM."
)


@dataclass(frozen=True)
class Sample:
    name: str
    source: Path
    reference: Path | None = None
    # Opaque cell and plate backgrounds would otherwise hide the marks inside.
    on_white: bool = False

    @property
    def raster_size(self) -> tuple[int, int] | None:
        return png_size(self.reference) if self.reference else None

    def pair(self) -> Pair:
        if self.reference is None:
            raise ValueError(f"{self.name} has no native reference")
        credit = (
            f"Figure {self.name.removeprefix('Fig')}. {FENG_CREDIT}"
            if self.source.parent == FENG
            else "CDXML-OM contributors · MIT · ChemDraw 25.5.0.5789 on Windows x64"
        )
        return Pair(self.source, self.reference, credit, name=self.name, on_white=self.on_white)


def samples() -> dict[str, tuple[Sample, ...]]:
    """Index by the *observed* feature. B and C always refer to reopened exports."""
    groups: dict[str, tuple[Sample, ...]] = {}
    for fixture in load_corpus().fixtures:
        path = REPOSITORY_ROOT / fixture.file
        topic = path.stem
        if path.is_relative_to(FIXTURES / "chemdraw/manual"):
            groups[topic] = (Sample(topic, path, REFERENCES / f"{topic}.png"),)
        elif path.is_relative_to(FIXTURES / "chemdraw/automated"):
            # The corpus validator checks both evidence IDs, paths and file hashes.
            codes = sorted(e.split("-")[-1].upper() for e in fixture.verification_evidence_ids)
            if len(codes) != 2 or codes != [prefix + codes[0][1:] for prefix in "BC"]:
                raise ValueError(f"{topic}: expected a B/C pair")
            groups[topic] = tuple(
                Sample(code, EXPERIMENTS / "02/saved" / f"{code}.cdxml", REFERENCES / f"{code}.png")
                for code in codes
            )
        elif path.is_relative_to(EXPERIMENTS / "03/collected"):
            number = fixture.verification_evidence_ids[0][-2:]
            # N25 stores a multi-attachment point and ordinary bonds.
            key = "bond-multi-attachment" if topic == "bond-three-center" else topic
            code = f"N{number}"
            groups[key] = (
                Sample(code, path, REFERENCES / f"{code}.png", on_white=code in {"N37", "N46"}),
            )

    # ChemDraw normalizes these orders on save. Use the input and the PNG
    # captured directly from it, before resaving.
    for code, folder, topic in (
        ("E82", "02/probes", "bond-ionic"),
        ("D82", "03/controls", "bond-ionic-dashed"),
        ("E83", "02/probes", "bond-hydrogen"),
        ("E84", "02/probes", "bond-three-center"),
        ("D84", "03/controls", "bond-three-center-dashed"),
    ):
        groups[topic] = (
            Sample(code, EXPERIMENTS / folder / f"inputs/{code}.cdxml", REFERENCES / f"{code}.png"),
        )
    groups["advanced-spectrum"] = (
        Sample(
            "SDK",
            REPOSITORY_ROOT / "examples/render_samples/probe_spectrum_sdk_required_fields.cdxml",
            REFERENCES / "SDK.png",
        ),
    )
    for code, topic in (
        ("A12", "bond-aromatic-inner"),
        ("A13", "bond-aromatic-both"),
        ("H02", "bond-dotted-hydrogen"),
    ):
        groups[topic] = (
            Sample(
                code, EXPERIMENTS / f"03/controls/saved/{code}.cdxml", REFERENCES / f"{code}.png"
            ),
        )
    for name in ("FigS27", "FigS31"):
        groups[name] = (Sample(name, FENG / f"{name}.cdxml", FENG / f"{name}.png"),)
    return groups


def references(groups: dict[str, tuple[Sample, ...]]) -> dict[str, Sample]:
    result: dict[str, Sample] = {}
    for group in groups.values():
        for sample in group:
            if sample.reference:
                # Original Skydive filenames describe the topic. PNGs and
                # comparison pages use the observed sample code throughout.
                if sample.name in result or sample.name != sample.reference.stem:
                    raise ValueError(f"ambiguous reference: {sample.name}")
                result[sample.name] = sample
    return result
