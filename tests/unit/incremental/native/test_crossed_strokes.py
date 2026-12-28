"""Incremental clipping beneath a foreground crossed double bond."""

from __future__ import annotations

from collections import Counter

import pytest
from lxml import etree
from tests.unit.svg.support import NS, by_id, coords

from cdxml_om import CDXMLDocument
from cdxml_om.geometry.page import PagePlan


def _counts(monkeypatch):
    calls = Counter()
    compute = PagePlan._compute

    def count(plan, item):
        calls[item.id] += 1
        return compute(plan, item)

    monkeypatch.setattr(PagePlan, "_compute", count)
    return calls


def _document(first, crossed=True):
    upper = (
        '<b id="6" B="3" E="4" Z="2" CrossingBonds="5 10" Order="2" '
        f'Display="{"Wavy" if crossed else "Solid"}" BondSpacingAbs="12"/>'
    )
    lower = '<b id="5" B="1" E="2" Z="1" CrossingBonds="6"/>'
    # A second reference is above the edited stroke and cannot receive its gap.
    return CDXMLDocument.from_string(
        '<CDXML LineWidth="2" MarginWidth="1"><page><fragment>'
        '<n id="1" p="0 -14"/><n id="2" p="40 -14"/>'
        '<n id="3" p="20 -20" Element="7"/><n id="4" p="20 20"/>'
        '<n id="8" p="0 10"/><n id="9" p="40 10"/>'
        '<b id="10" B="8" E="9" Z="3" CrossingBonds="6"/>'
        + (upper + lower if first else lower + upper)
        + "</fragment></page></CDXML>"
    )


@pytest.mark.parametrize("upper_first", [False, True])
@pytest.mark.parametrize("crossed", [False, True])
def test_trim_moves_only_the_dependent_background_cut(monkeypatch, upper_first, crossed):
    doc = _document(upper_first, crossed)
    previous = doc.to_svg(strict=True)
    assert len(by_id(etree.fromstring(previous.encode()), 5)) == (1 if crossed else 3)
    with doc.begin():
        with doc.begin_nested() as child:
            with monkeypatch.context() as scope:
                calls = _counts(scope)
                doc.get(3).margin_width = 9
                child.flush()
                current = doc.to_svg(strict=True)
                assert current == doc.to_svg(strict=True)
                assert calls == ({3: 1, 5: 1, 6: 1} if crossed else {3: 1, 6: 1})
            assert current == CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True)
            if crossed:
                (line,) = by_id(etree.fromstring(current.encode()), 5)
                assert line.tag == NS + "line" and coords(line) == (0, -14, 40, -14)
            child.rollback()
        calls = _counts(monkeypatch)
        assert doc.to_svg(strict=True) == previous
        assert not calls


def test_two_underlays_observe_the_same_deep_chain_without_remeasuring(monkeypatch):
    size = 220
    tags = []
    for i in range(size):
        first, second, bond = 3 * i + 1, 3 * i + 2, 3 * i + 3
        a, b = (("0 20", "40 20"), ("20 0", "20 40"))[i % 2]
        # Every layer above the first three is shared by two earlier readers.
        higher = " ".join(str(bond + 3 * j) for j in (1, 3) if i + j < size)
        links = f' CrossingBonds="{higher}"' if higher else ""
        tags.append(
            f'<n id="{first}" p="{a}"/><n id="{second}" p="{b}"/>'
            f'<b B="{first}" E="{second}" id="{bond}" Order="2" Display="Wavy" Z="{i}"{links}/>'
        )
    doc = CDXMLDocument.from_string(
        "<CDXML><page><fragment>" + "".join(tags) + "</fragment></page></CDXML>"
    )
    calls = _counts(monkeypatch)
    svg = doc.to_svg(strict=True)
    assert svg == doc.to_svg(strict=True)
    assert len(calls) == size * 3
    assert set(calls.values()) == {1}
