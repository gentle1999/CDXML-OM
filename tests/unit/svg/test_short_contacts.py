"""Short contacts keep each visible mark while respecting explicit clearances."""

import pytest
from tests.unit.svg.support import NS, by_id, coords, render

from cdxml_om.svg import SVGRenderError

STYLE = 'LineWidth="0.6" BoldWidth="2" HashSpacing="2.49" MarginWidth="1.59" LabelSize="10"'


def _short(order, margin=""):
    return by_id(
        render(
            '<fragment><n id="1" Element="7" p="20 30"/>'
            '<n id="2" Element="8" p="28.9 30"/>'
            f'<b id="3" B="1" E="2" Order="{order}" {margin}/></fragment>',
            root=STYLE,
        ),
        3,
    )


def test_parallel_tracks_are_shortened_at_the_same_planes():
    first, second = _short("2")
    a, y, b, _ = coords(first)
    c, z, d, _ = coords(second)
    assert 20 < a == c < b == d < 28.9
    assert b - a == pytest.approx(1.2, abs=0.0001)
    assert abs(y - z) == pytest.approx(8.9 * 0.18)


def test_dative_arrow_retains_both_the_tip_and_the_shaft():
    shaft, head = _short("dative")
    a, _, b, _ = coords(shaft)
    assert 20 < a < b < 28.9
    assert head.tag == NS + "path" and head.get("stroke") == "none"
    base, tip, _, join = [
        tuple(map(float, pair.split()))
        for pair in head.get("d").removeprefix("M ").removesuffix(" Z").split(" L ")
    ]
    assert a < base[0] < b == join[0] < tip[0] < 28.9
    assert tip[0] - base[0] >= 2


@pytest.mark.parametrize("order", ["1", "2", "dative"])
def test_explicit_impossible_gap_remains_an_error(order):
    with pytest.raises(SVGRenderError, match="no space"):
        _short(order, 'MarginWidth="2"')


@pytest.mark.parametrize("length", [7.65, 8.9])
def test_exposed_hydrogen_has_two_bars_even_on_a_short_hash_wedge(length):
    svg = render(
        f'<fragment><n id="1" p="20 30"/><n id="2" p="{20 + length} 30" Element="1"/>'
        '<n id="4" p="3 30"/><b id="5" B="4" E="1"/>'
        '<b id="3" B="1" E="2" Display="WedgedHashBegin"/></fragment>',
        root=STYLE,
    )
    first, second = by_id(svg, 3)
    assert first.tag == second.tag == NS + "path"
    _, x, y, *_ = first.get("d").split()
    _, u, v, *_ = second.get("d").split()
    assert 20 < float(x) < float(u) < 20 + length
    assert 30 < float(y) < float(v)
