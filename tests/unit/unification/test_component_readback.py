"""Independent tests for equality of component projections and their dependency contracts."""

from __future__ import annotations

from dataclasses import replace
from xml.etree import ElementTree

import pytest
from tests.paths import FIXTURES

from cdxml_om import CDXMLDocument, Graphic
from cdxml_om.canvas import Align, Canvas, EquilibriumArrow, TextFlow
from cdxml_om.canvas.adapters.dependencies import SELF, Dependencies, Relation, ports
from cdxml_om.canvas.adapters.program import Update, on
from cdxml_om.canvas.adapters.protocol import definitions
from cdxml_om.canvas.changes import Change, Control
from cdxml_om.canvas.drawing import Text
from cdxml_om.canvas.solve import Delta
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.effects import Effect


def _font(drawing):
    text = ElementTree.fromstring(drawing.to_svg()).find(".//{*}tspan")
    return float(text.attrib["font-size"])


def _caption(run=""):
    return Canvas.from_string(
        '<CDXML><page id="1" BoundingBox="0 0 300 180">'
        f'<t id="2" p="130 40" CaptionSize="12.5"><s {run}>XYZ</s></t>'
        "</page></CDXML>",
        unit="pt",
    )


def _defaults(text, **changes):
    text.lettering = replace(text.lettering, paragraph=replace(text.lettering.paragraph, **changes))


@pytest.mark.parametrize("run", ["", 'size="12.5"'], ids=["inherited", "explicit"])
def test_visible_size_and_default_size_survive_either_projection(run):
    canvas = _caption(run)
    text = canvas.get(2)
    _defaults(text, caption_size_cm=2.54 * 25 / 72)
    saved = canvas.layout()
    fresh = canvas.rebuild()
    assert not saved.to_document().validate().errors
    assert not fresh.to_document().validate().errors
    assert _font(saved) == _font(fresh) == text.size
    assert Canvas.from_string(saved.to_cdxml(), unit="pt").get(2).size == text.size


def test_changing_a_caption_default_after_undoing_a_size_edit_is_preview_independent():
    def final_size(preview):
        canvas = _caption()
        text = canvas.get(2)
        original = text.size
        text.size = 18
        if preview:
            canvas.to_svg()
        text.size = original
        _defaults(text, caption_size_cm=2.54 * 25 / 72)
        return _font(canvas.layout())

    assert final_size(False) == final_size(True)


@pytest.mark.parametrize("edit", ["default_flow", "align"])
def test_s31_attachment_alignment_survives_rebuild_and_reopen(edit):
    # No native Justification on this 92.56 pt caption. Reopening must preserve the anchor.
    canvas = Canvas.from_file(FIXTURES / "literature/feng-2026/FigS31.cdxml", unit="pt")
    title = canvas.get(85605)
    assert title.value == "C-H bond activation"
    if edit == "align":
        title.lettering = replace(title.lettering, align=Align.RIGHT)
    else:
        _defaults(title, default_flow=TextFlow.RIGHT)

    def anchor(drawing):
        assert not drawing.to_document().validate().errors
        root = ElementTree.fromstring(drawing.to_svg())
        return next(
            el.attrib["text-anchor"]
            for el in root.findall(".//{*}text")
            if "".join(el.itertext()) == title.value
        )

    saved = canvas.layout()
    assert anchor(saved) == anchor(canvas.rebuild())
    assert (
        Canvas.from_string(saved.to_cdxml(), unit="pt").get(85605).lettering.align
        == title.lettering.align
    )


def _pair(manual, side, turn, zoom):
    source = Canvas(unit="pt")
    group = source.add_page(width=420, height=325).group(at=(100, 100))
    pair = group.equilibrium_arrow(at=(40, 10), length=50)
    if manual:
        pair.label("manual", side=side, at=(4, 10))
    else:
        pair.label("auto", side=side, gap=5)
    xml = source.to_cdxml()
    key = source.object_id(group)
    canvas = Canvas.from_string(xml, unit="pt")
    doc = CDXMLDocument.from_string(xml)
    for handle in (canvas.get(key), doc.get(key).geometry):
        if turn:
            handle.rotate(turn, origin=(100, 100))
        if zoom != 1:
            handle.scale(zoom, origin=(100, 100))
        if not turn and zoom == 1:
            handle.translate(3, 4)
    assert not doc.validate().errors
    assert not canvas.to_document().validate().errors
    return canvas, Canvas.from_string(doc.to_string(), unit="pt")


@pytest.mark.parametrize(
    "manual,turn",
    [(False, 90), (True, 90), (False, 0)],
    ids=["above-turn", "manual-turn", "above-move"],
)
def test_same_authored_group_has_the_same_caption_after_either_gesture(manual, turn):
    logical, native = _pair(manual, "above", turn, 1)
    # Native IDs are unchanged on these two paths.
    assert logical.to_svg() == native.to_svg()


def test_scale_of_an_outer_group_does_not_detach_a_side_label_on_reopen():
    logical, native = _pair(False, "left", 0, 1.5)
    for canvas in (logical, native):
        (pair,) = canvas.find(EquilibriumArrow)
        assert pair.labels[0].placement is None, "automatic caption changed to a manual caption"


def _two_pages():
    c = Canvas(unit="pt")
    a, b = [
        c.add_page(width=300, height=200).rectangle(at=(30, 20), size=(50, 30)) for _ in range(2)
    ]
    c.layout()
    return c._session._ctx, a, b


@pytest.mark.parametrize("wrong", ["field", "sheet"])
def test_declaring_a_local_stroke_width_does_not_authorize_an_unrelated_edit(wrong):
    # White-box fault injection. The rule was compiled for the first box, with
    # no linked targets. A same-key write into a second page is still unrelated.
    ctx, first, second = _two_pages()
    before = ctx.doc.to_string()

    def bad(item, projection, delta):
        projection.objects[item].line_width = 2
        if wrong == "sheet":
            projection.objects[second].line_width = 7
        else:
            projection.objects[item].bold_width = 7

    dep = Dependencies(SELF, ports(Graphic.line_width), Effect.DRAWING)
    update = Update.compile({Control.SIZE}, (on(bad, Control.SIZE, depends=dep),), ())
    with pytest.raises((TypeError, ValueError)), ctx.batch():
        update(first, ctx, Delta(Change({Control.SIZE: first.size})))
    assert ctx.doc.to_string() == before


@pytest.mark.parametrize("dependency", ["field", "relation"])
def test_an_unambiguous_producer_precedes_the_reader_of_its_output(dependency):
    # A declaration without a competing writer, reverse dependency or marker slot.
    output = ports(Graphic.line_width) if dependency == "field" else ports(Relation.LABELS)

    def record(name):
        def assign(item, ctx, delta):
            seen.append(name)

        return assign

    seen = []
    write = on(record("producer"), Control.SIZE, depends=Dependencies(SELF, output, Effect.DRAWING))
    read = on(
        record("reader"),
        Control.SIZE,
        depends=Dependencies(output, ports(Graphic.bold_width), Effect.DRAWING),
    )
    update = Update.compile({Control.SIZE}, (read, write), ())
    ctx, box, _ = _two_pages()
    with ctx.batch():
        update(box, ctx, Delta(Change({Control.SIZE: box.size})))
    assert seen == ["producer", "reader"]


@pytest.mark.parametrize("action", ["size", "face"])
def test_direct_caption_default_reads_are_declared(monkeypatch, action):
    # Trace the actual rule, excluding downstream layout reads and resource probes.
    from cdxml_om import Text as NativeText
    from cdxml_om.canvas.adapters import runs
    from cdxml_om.canvas.adapters import text as adapter_text
    from cdxml_om.geometry.coordinates.bindings import RUN_SIZE

    canvas = _caption()
    label = canvas.get(2)
    table = definitions[Text].update
    if action == "size":
        rule = next(rule for rule in table.rules if rule.part == RUN_SIZE)
        label.size = 16
        target = NativeText.caption_size.property_id
        handler = adapter_text.sizes
    else:
        rule = next(rule for rule in table.rules if rule.handler is adapter_text.update_lettering)
        label.lettering = replace(label.lettering, bold=True)
        target = NativeText.caption_face.property_id
        handler = runs._write

    import sys

    original = CDXMLElement.__cdxml_read_field__
    observed = set()

    def reading(self, field):
        frame = sys._getframe(1)
        while frame.f_globals.get("__name__") == "cdxml_om.core.fields":
            frame = frame.f_back
        if frame.f_code is handler.__code__ and field.property_id == target:
            observed.add(target)
        return original(self, field)

    with monkeypatch.context() as hook:
        hook.setattr(CDXMLElement, "__cdxml_read_field__", reading)
        canvas.layout()
    assert observed <= rule.dependencies.reads.fields, (
        f"missing {observed - rule.dependencies.reads.fields}"
    )
