"""Offline replay of the pixel records collected from live OM edits."""

from __future__ import annotations

import base64
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

import pytest
from lxml import etree, html
from tools.chemdraw_corpus.records import read_json
from tools.svg_compare import artwork_bytes
from tools.svg_coverage.__main__ import main
from tools.svg_coverage.layout import LAYOUT_BASELINE, check_layout


def test_every_operation_has_both_inputs_and_a_matching_control() -> None:
    scores = check_layout(read_json(LAYOUT_BASELINE))
    assert len(scores) == 78
    assert set(Counter(s.trial.target.name for s in scores).values()) == {2}
    for stage, passed, misses, extras in (
        ("original", 14, 33241, 33426),
        ("saved", 15, 28867, 27159),
    ):
        items = [s for s in scores if s.trial.name.startswith(stage + "/")]
        assert len(items) == 39
        assert Counter(s.trial.mode for s in items) == {
            "node-x": 31,
            "text": 2,
            "font": 1,
            "color": 4,
            "image-x": 1,
        }
        assert sum(s.control.near == 1 for s in items) == passed
        assert sum(s.control.missed for s in items) == misses
        assert sum(s.control.extra for s in items) == extras
        assert all(s.actual.near == 1 and not s.actual.changed for s in items)


@pytest.mark.parametrize("field", ["source", "edited", "png", "svg", "control_svg"])
def test_a_stale_layout_record_cannot_pass(field: str) -> None:
    data = read_json(LAYOUT_BASELINE)
    data["edits"]["original/C01"][field] = "0" * 64
    with pytest.raises(ValueError, match=f"stale layout {field}"):
        check_layout(data)


def test_cannot_drop_a_trial_or_hide_a_pixel_regression() -> None:
    data = read_json(LAYOUT_BASELINE)
    first = data["edits"].pop("original/C01")
    with pytest.raises(ValueError, match="missing"):
        check_layout(data)
    data["edits"]["original/C01"] = first
    first["pixels"]["missed"] = 1
    with pytest.raises(ValueError, match="layout regression"):
        check_layout(data)


def test_gallery_contains_live_edits_and_their_unmodified_single_field_controls(
    tmp_path: Path,
) -> None:
    output = tmp_path / "layouts.html"
    args = ["compare", "--layout", "--controls", "C10", "C12", "-o", str(output)]
    assert main(args) == 0
    page = html.fromstring(output.read_text(encoding="utf-8"))
    pairs = json.loads(page.get_element_by_id("data").text)
    assert [row["name"] for row in pairs] == [
        "C10-original",
        "C10-saved",
        "C12-original",
        "C12-saved",
    ]
    edits = read_json(LAYOUT_BASELINE)["edits"]

    def digest(encoded: str) -> str:
        svg = etree.fromstring(base64.b64decode(encoded))
        assert "MIT" in svg[0].text
        svg.remove(svg[0])
        assert svg.find("{http://www.w3.org/2000/svg}metadata") is not None
        return sha256(artwork_bytes(etree.tostring(svg, encoding="unicode"))).hexdigest()

    for row in pairs:
        code, stage = row["name"].split("-")
        record = edits[f"{stage}/{code}"]
        assert row["referenceHash"] == record["png"]
        assert row["sourceHash"] == record["edited"]
        assert digest(row["svg"]) == record["svg"]
        if code == "C10":
            (control,) = row["controls"]
            assert digest(control["svg"]) == record["control_svg"]
        else:
            assert row["regions"][0]["color"]
            assert record["svg"] == record["control_svg"] and not row["controls"]
    with pytest.raises(SystemExit):
        main(args)
