"""Recovered profiles and imported styles survive the next edit."""

import xml.etree.ElementTree as ET

import pytest
from tests.paths import FIXTURES
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Bond
from cdxml_om.canvas import Canvas, EnergyProfile, Level

FENG = FIXTURES / "literature/feng-2026"
R01 = FIXTURES / "chemdraw/experiments/03/controls/saved/R01.cdxml"


@pytest.mark.parametrize(
    ("fig", "key", "factor"), [(27, 62774, 4), (31, 82228, 2.9), (31, 82228, 4)]
)
def test_recovered_profile_keeps_its_levels_and_followers(fig, key, factor):
    c = Canvas.from_file(FENG / f"FigS{fig}.cdxml", unit="pt")
    level = c.get(key)
    profile_id = c.object_id(level.profile)
    caption = level.text("final", at=(0, -12))
    level.scale(factor)
    q = Canvas.from_string(c.to_cdxml(), unit="pt")
    assert not q.to_document().validate().errors
    assert q.to_svg() == c.to_svg()
    assert isinstance(q.get(profile_id), EnergyProfile)
    assert len(q.find(Level)) == len(c.find(Level))
    other = q.get(c.object_id(caption))
    assert other.parent is q.get(key)
    for board in (c, q):
        board.get(key).translate(10, 0)
    assert other.page_position == pytest.approx(caption.page_position)
    assert q.to_svg() == c.to_svg()


@pytest.mark.parametrize("field", ["dashed", "radius"])
def test_return_to_the_original_rectangle_after_a_preview(field):
    def image(preview):
        c = Canvas.from_file(R01, unit="pt")
        box = c.get(2)
        previous = getattr(box, field)
        setattr(box, field, True if field == "dashed" else 5)
        if preview:
            c.to_svg()
        setattr(box, field, previous)
        assert not c.to_document().validate().errors
        svg = c.to_svg()
        assert ET.fromstring(svg).find(".//*[@data-cdxml-id='2']/{*}rect") is not None
        return svg_without_cdxml_ids(svg)

    assert image(True) == image(False)


@pytest.mark.parametrize("target", ["black", "blue"])
def test_explicit_recolor_of_both_bold_halves_is_independent_of_preview(target):
    c = Canvas.from_file(FENG / "FigS31.cdxml", unit="pt")
    d = c.to_document()
    center = d.get(49930)
    halves = [r.source for r in d.references_to(center) if isinstance(r.source, Bond)]
    assert len(halves) == 2
    for edge in halves:
        edge.color = 4  # S31 red. The node's color is still blue.
    assert not d.validate().errors

    def recolored(preview):
        board = Canvas.from_document(d, unit="pt")
        level = board.get(49930)
        level.color = "green"
        if preview:
            board.to_svg()
        level.color = target
        rendered = board.to_svg()
        svg = ET.fromstring(rendered)
        assert not board.to_document().validate().errors
        result = []
        for edge in halves:
            group = svg.find(f".//*[@data-cdxml-id='{edge.id}']")
            result.extend(
                el.get(k)
                for el in group.iter()
                for k in ("fill", "stroke")
                if el.get(k) not in (None, "none")
            )
        assert result == [color, color]
        return svg_without_cdxml_ids(rendered)

    color = {"blue": "#0000ff", "black": "#000000"}[target]
    assert recolored(False) == recolored(True)
