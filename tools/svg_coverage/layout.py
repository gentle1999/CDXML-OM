"""Verify direct OM edits and their single-field controls against the same native PNGs."""

from __future__ import annotations

from dataclasses import dataclass

from tools.chemdraw_corpus.records import exact_keys, mapping, read_json

from .browser import Measure, algorithms, chromium, compare_svg
from .evidence import Pixels
from .replay import Replay, Trial, replay, trials
from .samples import BASELINE

LAYOUT_BASELINE = BASELINE.with_name("layout.json")


@dataclass(frozen=True, slots=True)
class Score:
    trial: Trial
    actual: Pixels
    control: Pixels


def _measure(result: Replay, measure: Measure) -> dict[str, object]:
    target = result.trial.target
    # For a colour-only edit, identical geometry would be insufficient
    # evidence. Retain the RGB comparison on all shared foreground pixels.
    boxes = [(0, 0, *result.size)] if result.trial.mode == "color" else []
    actual = compare_svg(target, measure, result.svg, boxes, full=True)
    control = (
        actual
        if result.svg == result.control
        else compare_svg(target, measure, result.control, [], full=True)
    )
    return {
        **result.hashes(),
        "pixels": actual["regions"][0] if boxes else actual["result"],
        "control": control["result"],
    }


def capture_layout() -> dict[str, object]:
    with chromium() as (version, measure):
        return {
            "schema_version": 1,
            "chromium": version,
            "algorithms": algorithms(),
            "edits": {trial.name: _measure(replay(trial), measure) for trial in trials()},
        }


def check_layout(raw: object) -> list[Score]:
    """Bind every pixel record to a newly edited drawing, including its CDXML."""
    data = mapping(raw, "layout")
    exact_keys(data, {"schema_version", "chromium", "algorithms", "edits"}, "layout")
    native = read_json(BASELINE)
    if (
        data["schema_version"] != 1
        or data["algorithms"] != algorithms()
        or data["chromium"] != native["chromium"]
    ):
        raise ValueError("stale layout measurements or comparison environment")
    inputs = trials()
    entries = mapping(data["edits"], "edits")
    exact_keys(entries, {t.name for t in inputs}, "edits")
    scores: list[Score] = []
    for trial in inputs:
        name = trial.name
        expected = native["pages"][trial.target.name]
        record = mapping(entries[name], name)
        live = replay(trial)
        hashes = live.hashes()
        exact_keys(record, {*hashes, "pixels", "control"}, name)
        for field, digest in hashes.items():
            if record[field] != digest:
                raise ValueError(f"{name}: stale layout {field} hash")
        size = live.size[0] * live.size[1]
        pixels = Pixels.parse(record["pixels"], name, size, local=trial.mode == "color")
        control = Pixels.parse(record["control"], f"{name} control", size)
        if (
            hashes["png"] != expected["png"]
            or pixels.ref != expected["pixels"]["ref"]
            or pixels.ref != control.ref
        ):
            raise ValueError(f"{name}: inconsistent native reference")
        if live.svg == live.control and pixels != control:
            raise ValueError(f"{name}: same SVG with inconsistent pixel counts")
        if pixels.missed or pixels.extra or pixels.changed:
            raise ValueError(f"{name}: layout regression {pixels}")
        scores.append(Score(trial, pixels, control))
    return scores


def summary(scores: list[Score]) -> str:
    passed = sum(not (s.control.missed or s.control.extra) for s in scores)
    return (
        f"OM layout {len(scores)} replays, {passed} pass without layout, "
        f"missed={sum(s.actual.missed for s in scores)} "
        f"extra={sum(s.actual.extra for s in scores)} "
        f"changed RGB={sum(s.actual.changed for s in scores)}"
    )
