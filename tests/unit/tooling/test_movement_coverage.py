"""A movement baseline is evidence about this exact pair of live renderings."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from tools.chemdraw_corpus.records import read_json
from tools.svg_coverage.__main__ import main
from tools.svg_coverage.movements import MOVEMENT_BASELINE, Viewports, check_movements, movements


@pytest.mark.parametrize(
    "field,value",
    [
        ("outside", 1),
        ("outside", False),
        ("ink", 0),
        ("ink", True),
        ("digest", "0" * 64),
    ],
)
def test_refuse_a_stale_empty_or_clipped_case(field, value):
    data = read_json(MOVEMENT_BASELINE)
    first = next(movements())
    data["cases"][first.name][field] = value
    with pytest.raises(ValueError, match=first.name):
        check_movements(data)


def test_refuse_missing_cases_and_changed_comparison_code():
    data = read_json(MOVEMENT_BASELINE)
    first = next(movements())
    del data["cases"][first.name]
    with pytest.raises(ValueError, match="cases"):
        check_movements(data)
    data["algorithms"]["movements.js"] = "old"
    with pytest.raises(ValueError, match="stale"):
        check_movements(data)


def test_record_binds_both_views_and_the_persisted_edit():
    case = next(movements())
    doc = case.edit()
    views = Viewports.render(doc)
    digest = views.fingerprint(case, doc)
    assert digest == read_json(MOVEMENT_BASELINE)["cases"][case.name]["digest"]
    for field in ("automatic", "content"):
        view = getattr(views, field)
        changed = replace(views, **{field: replace(view, svg=view.svg + " ")})
        assert changed.fingerprint(case, doc) != digest
    doc.root.name = "edit"
    assert views.fingerprint(case, doc) != digest


def test_measurement_modes_do_not_mix(tmp_path: Path):
    output = tmp_path / "candidate.json"
    with pytest.raises(SystemExit):
        main(["measure", "--layout", "--movements", "-o", str(output)])
    assert not output.exists()
