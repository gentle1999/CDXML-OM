"""Logical changes preserve the unrelated parts of the retained typed source."""

from __future__ import annotations

import pytest
from tests.exports import marked_cdxml

from cdxml_om import Point3D
from cdxml_om.canvas import Atom, Canvas, Text


@pytest.mark.parametrize("font", ["", ' font="7"', ' font="12"'])
@pytest.mark.parametrize("style", ["", ' face="4" color="0"', ' face="33" color="5"'])
def test_replace_a_caption_preserves_run_resources_and_unknowns(font, style):
    original = (
        '<CDXML><fonttable><font id="7" name="Bodoni"/></fonttable>'
        '<page><t id="4" p="15 25" Vendor="yes">'
        f'<s{font}{style} Extra="keep">Before</s></t></page></CDXML>'
    )
    canvas = Canvas.from_string(original)
    (text,) = canvas.find(Text)
    text.value = "After"
    xml = canvas.to_cdxml()
    assert f'<s{font}{style} Extra="keep">After</s>' in xml
    assert 'Vendor="yes"' in xml
    assert xml.count("<font ") == 1


def test_editing_one_number_preserves_the_other_runs_and_symbol_encoding():
    source = (
        '<CDXML><fonttable><font id="19" name="Symbol"/></fonttable>'
        '<page><t id="1" p="30 40"><s font="19">D</s><s face="2">G</s>'
        '<s face="64" Vendor="keep">‡</s><s> = 42</s></t></page></CDXML>'
    )
    canvas = Canvas.from_string(source)
    label = canvas.get(1)
    assert label.value == "ΔG‡ = 42"
    label.value = label.value
    assert canvas.to_cdxml() == marked_cdxml(source)
    label.value = "ΔG‡ = 21.6"
    xml = canvas.to_cdxml()
    assert '<s font="19">D</s><s face="2">G</s>' in xml
    assert '<s face="64" Vendor="keep">‡</s><s> = 21.6</s>' in xml
    assert xml.count("<font ") == 1
    assert Canvas.from_string(xml).get(1).value == label.value


@pytest.mark.parametrize("position", ["", ' p="10 20"'])
def test_an_atom_with_only_spatial_coordinates_stays_editable(position):
    source = (
        '<CDXML><page><fragment id="2">'
        f'<n id="3"{position} xyz="10 20 -3" Vendor="keep"/>'
        '<n id="4" p="50 20"/><b id="5" B="3" E="4"/></fragment></page></CDXML>'
    )
    canvas = Canvas.from_string(source, unit="pt")
    atom = canvas.get(3)
    assert isinstance(atom, Atom)
    assert atom.page_position == pytest.approx((10, 20))
    assert canvas.get(5).start is atom
    atom.translate(5, 2)
    doc = canvas.to_document()
    assert doc.get(3).xyz == Point3D(15, 22, -3)
    assert 'Vendor="keep"' in doc.to_string()
    assert Canvas.from_document(doc, unit="pt").get(3).page_position == pytest.approx((15, 22))
