"""A native run is not necessarily one logical span or one font substitution."""

from dataclasses import replace

import pytest

from cdxml_om import MutationError
from cdxml_om.canvas import Canvas, Span, sup


def external(body):
    return Canvas.from_string(
        '<CDXML><fonttable><font id="3" name="Arial"/><font id="4" name="Bodoni"/>'
        '<font id="5" name="Symbol"/></fonttable><page><t id="1" p="10 20" Vendor="T">'
        f"{body}</t></page></CDXML>",
        unit="pt",
    )


@pytest.mark.parametrize(
    ("original", "expected", "retained"),
    [
        ('<s Vendor="first">ΔA</s><s Vendor="suffix">X</s>', "ΔAY", '<s Vendor="suffix">Y</s>'),
        ('<s Vendor="first">aΔb</s><s Vendor="suffix">X</s>', "aΔbY", '<s Vendor="first">aΔb</s>'),
        ('<s Vendor="first">ΔA</s>', "ΔAB", '<s Vendor="first">ΔAB</s>'),
        (
            '<s Vendor="first"/><s Vendor="middle">AB</s><s Vendor="suffix">X</s>',
            "ABY",
            '<s Vendor="first"/><s Vendor="middle">AB</s><s Vendor="suffix">Y</s>',
        ),
        (
            '<s Vendor="first" font="3">AB</s><s Vendor="suffix" font="4">X</s>',
            "X",
            '<s Vendor="suffix" font="4">X</s>',
        ),
        (
            '<s>Alpha</s><s Vendor="removed">Beta</s><s Vendor="survivor">Gamma</s>',
            "AlphaGamma",
            '<s Vendor="removed"></s><s Vendor="survivor">Gamma</s>',
        ),
        (
            '<s face="2" Vendor="first">A</s><s face="4" Vendor="suffix">B</s>',
            "B",
            '<s face="4" Vendor="suffix">B</s>',
        ),
    ],
)
def test_native_runs_are_matched_by_retained_content(original, expected, retained):
    canvas = external(original)
    text = canvas.get(1)
    text.value = expected
    xml = canvas.to_cdxml()
    assert retained in xml
    assert xml.count("Vendor=") == original.count("Vendor=") + 1
    saved = Canvas.from_string(xml, unit="pt")
    assert saved.get(1).value == expected
    assert saved.get(1).lettering == text.lettering
    for drawing in (canvas, saved):
        drawing.get(1).value += "7"
        assert Canvas.from_string(drawing.to_cdxml()).get(1).value == expected + "7"
    assert canvas.to_document().get(1).bounding_box == saved.to_document().get(1).bounding_box
    assert canvas.to_svg() == saved.to_svg()


def test_removing_an_opaque_run_cannot_destroy_its_children():
    canvas = external('<s>Alpha</s><s Vendor="removed">Beta<special/>C</s>')
    text = canvas.get(1)
    before = text.lettering
    snapshot = canvas.layout()
    xml = snapshot.to_cdxml()
    text.set_text("Δ")
    with pytest.raises(MutationError, match="opaque children"):
        canvas.layout()
    assert snapshot.to_cdxml() == xml
    text.lettering = before
    assert canvas.to_cdxml() == xml
    text.value = "Alph2BetaC"
    assert '<s Vendor="removed">Beta<special/>C</s>' in canvas.to_cdxml()


@pytest.mark.parametrize("reopen", [True, False])
def test_insert_symbols_before_the_retained_suffix_and_remove_them(reopen):
    body = '<s font="4" Vendor="lead">G</s><!--keep--><s face="4" Vendor="end">eV</s>'
    canvas = external(body)
    text = canvas.get(1)
    text.set_text("G", "ΔG", sup("‡"), "eV")
    xml = canvas.to_cdxml()
    assert '<s font="4" Vendor="lead">G</s><!--keep-->' in xml
    assert '<s face="4" Vendor="end">eV</s>' in xml
    assert 'font="5">D</s>' in xml
    assert Canvas.from_string(xml).get(1).lettering == text.lettering
    if reopen:
        canvas = Canvas.from_string(xml, unit="pt")
    canvas.get(1).set_text("G", "eV")
    assert body in canvas.to_cdxml()


def test_ignored_empty_runs_do_not_own_the_caption_style_or_its_overrides():
    canvas = external('<s size="35" Vendor="empty"/><s size="12" face="7" font="4">G</s>')
    text = canvas.get(1)
    assert text.size == pytest.approx(12)
    assert text.lettering.bold and text.lettering.italic
    text.lettering = replace(text.lettering, italic=False)
    text.set_text(Span("G", color="black"), "ΔG")
    text.size = 17
    xml = canvas.to_cdxml()
    assert '<s size="35" Vendor="empty"/>' in xml
    assert 'face="5" font="4" color="0">G</s>' in xml
    assert Canvas.from_string(xml).get(1).lettering == text.lettering


def test_insertion_rejects_a_different_owner_and_preserves_the_batch():
    canvas = external("<s>one</s>")
    doc = canvas.to_document()
    text = doc.get(1)
    other = doc.pages[0].texts.create(position=(12, 15))
    wrong = other.runs.create(content="second")
    before = doc.to_string()
    with pytest.raises(MutationError, match="must belong"):
        doc.__cdxml_insert_runs__(text, wrong, [{"content": "bad"}])
    assert doc.to_string() == before


@pytest.mark.parametrize("base", ["", ' color="1"'])
def test_inserted_runs_still_follow_the_caption_after_a_save(base):
    source = f'<CDXML><page{base}><t id="1" p="10 20"><s>energy</s></t></page></CDXML>'
    canvas = Canvas.from_string(source, unit="pt")
    text = canvas.get(1)
    text.set_text("energy", "ΔG", Span("!", color="white"))
    xml = canvas.to_cdxml()
    saved = Canvas.from_string(xml, unit="pt")
    assert saved.get(1).lettering == text.lettering
    for drawing in (canvas, saved):
        label = drawing.get(1)
        label.lettering = replace(label.lettering, color=Span("x", color="red").color)
        current = Canvas.from_string(drawing.to_cdxml()).get(1)
        assert current.lettering == label.lettering
        assert current.lettering.spans[-1].color != current.lettering.color
    assert canvas.to_svg() == saved.to_svg()


def test_repeated_text_keeps_the_outer_runs_in_their_original_roles():
    first = '<s Vendor="first">E</s>'
    last = '<s font="4" Vendor="last">Y</s>'
    canvas = external(f"{first}<s>A</s><s>X</s>{last}")
    canvas.get(1).set_text("E", "X", "Y", "Y")
    xml = canvas.to_cdxml()
    assert first + "<s>X</s>" in xml
    assert last + "</t>" in xml
    assert Canvas.from_string(xml).get(1).value == "EXYY"
