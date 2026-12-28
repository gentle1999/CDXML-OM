"""Verify the structural contract, then derive scope-limited verdicts from evidence."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from .drawings import Drawing, render
from .edits import check_edit
from .evidence import MIN_NEAR, Measurements, validate
from .features import FEATURES, Feature
from .regions import REGIONS
from .samples import Sample, samples


class Status(StrEnum):
    UNSUPPORTED = "unsupported"
    IMPLEMENTED = "implemented"
    COMPARED = "compared"
    DEVIATION = "deviation"
    PASSED = "regression-passed"


@dataclass(frozen=True)
class Row:
    feature: Feature
    samples: tuple[Sample, ...]
    status: Status


@dataclass(frozen=True)
class Matrix:
    rows: tuple[Row, ...]
    measurements: Measurements
    drawings: dict[str, Drawing]


def check_feature(feature: Feature, drawing: Drawing) -> None:
    context = f"{feature.key} ({drawing.sample.name})"
    if not drawing.source.xpath(f"boolean({feature.cdxml})"):
        raise ValueError(f"{context}: CDXML assertion failed: {feature.cdxml}")
    if not drawing.svg.xpath(
        f"boolean({feature.svg})", namespaces={"s": "http://www.w3.org/2000/svg"}
    ):
        raise ValueError(f"{context}: SVG assertion failed: {feature.svg}")

    expected: list[tuple[str, str | None]] = []
    if feature.diagnostic:
        expected = [
            (feature.diagnostic, node.get("id")) for node in drawing.source.iter(feature.diagnostic)
        ]
        if not expected:
            raise ValueError(f"{context}: missing diagnostic target")
    issues = drawing.result.issues
    message = "approximated bond order" if feature.diagnostic == "b" else "unsupported page object"
    if [(i.tag, i.object_id) for i in issues] != expected or any(
        not i.message.startswith(message) for i in issues
    ):
        raise ValueError(f"{context}: unexpected diagnostics {issues}")
    if feature.missing:
        if drawing.svg.find(f".//*[@data-cdxml-id='{feature.missing}']") is not None:
            raise ValueError(f"{context}: review the previously missing mark {feature.missing}")


def _status(feature: Feature, cases: tuple[Sample, ...], scores: Measurements) -> Status:
    if feature.diagnostic:
        return Status.UNSUPPORTED
    if feature.missing:
        return Status.DEVIATION
    crop = scores.regions.get(feature.key)
    if not crop:
        if all(sample.name in scores.pages for sample in cases):
            return Status.COMPARED
        return Status.IMPLEMENTED

    region = REGIONS[feature.key]
    if region.sample not in {s.name for s in cases}:
        raise ValueError(f"{feature.key}: region from an unrelated drawing")
    control = region.control
    if crop.actual.near < MIN_NEAR:
        return Status.DEVIATION
    if not control:
        return Status.COMPARED
    if control.color and (crop.actual.changed or not crop.actual.shared):
        return Status.DEVIATION
    if not crop.sensitive(color=control.color):
        raise ValueError(f"{feature.key}: negative control does not distinguish the defect")
    return Status.PASSED


def evaluate(raw: object) -> Matrix:
    groups = samples()
    drawings = {s.name: render(s) for group in groups.values() for s in group}
    keys = {f.key for f in FEATURES}
    if len(keys) != len(FEATURES) or not REGIONS.keys() <= keys:
        raise ValueError("duplicate feature or orphaned region")
    if set(groups) != {f.samples for f in FEATURES} or len(drawings) != sum(
        map(len, groups.values())
    ):
        raise ValueError("features and drawing groups disagree")
    scores = validate(raw, drawings)
    rows: list[Row] = []
    for feature in FEATURES:
        cases = groups[feature.samples]
        for sample in cases:
            drawing = drawings[sample.name]
            check_feature(feature, drawing)
        if len(cases) == 2:
            check_edit(*(drawings[c.name] for c in cases))
        rows.append(Row(feature, cases, _status(feature, cases, scores)))
    return Matrix(tuple(rows), scores, drawings)
