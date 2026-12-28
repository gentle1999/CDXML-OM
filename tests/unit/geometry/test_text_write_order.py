"""Adjacent absolute inputs may share publication only on an independent mark."""

import pytest
from tests.unit.geometry.test_control_dependencies import track
from tests.unit.geometry.test_selection_constraints import check_save

from cdxml_om import CDXMLDocument, MutationError, Point2D
from cdxml_om.core.editing.layout import GeometrySession
from cdxml_om.geometry.page import PagePlan
from cdxml_om.layout.engine import Solver


def document(context="plain"):
    box = ' BoundingBox="11 12 31 23"' if context == "frame" else ""
    crop = ' BoundingBox="10 11 32 24"' if context == "crop" else ""
    tag = (
        '<objecttag Name="T" Tracking="yes" PositioningType="offset" '
        'PositioningOffset="2 4"><t p="13 24"><s>A</s></t></objecttag>'
        if context == "tag"
        else ""
    )
    text = f'<t id="1" p="11 20"{box}><s size="10">ABC</s>{tag}</t>'
    if context == "group":
        text = f"<group>{text}</group>"
    if context == "atom":
        text = f'<fragment><n p="15 16" Element="8">{text}</n></fragment>'
    if context == "replacement":
        text += '<t p="11 20" SupersededBy="1"><s>original</s></t>'
    if context == "failure":
        text += '<group id="2"><arrow Visible="no" Head3D="30 10 0" Tail3D="4 2 0"/></group>'
    return CDXMLDocument.from_string(f"<CDXML{crop}><page>{text}</page></CDXML>")


def assign(text, field, value):
    if field == "size":
        text.runs[0].size = value
    elif field == "translate":
        text.geometry.translate(value, 0)
    else:
        text.position = (value, 20) if value is not None else None


@pytest.mark.parametrize("field", ["size", "position", "translate"])
@pytest.mark.parametrize("warm", [False, True])
@pytest.mark.parametrize("evict", [False, True])
def test_only_the_final_unobserved_input_is_published(monkeypatch, field, warm, evict):
    doc = document()
    text = doc.get(1)
    values = [1] * 64 if field == "translate" else range(11, 75)
    if warm:
        doc.to_svg(strict=True)
    with monkeypatch.context() as hooks:
        calls = track(
            hooks, (Solver, "_publish"), (PagePlan, "_compute"), (GeometrySession, "read_input")
        )
        for value in values:
            assign(text, field, value)
        if evict:
            doc.clear_geometry_cache()
        assert calls[Solver] == calls[PagePlan] == 0
        # Each drag still verifies that the target has a placement.
        preflight = len(values) if field == "translate" else 0
        assert calls[GeometrySession] < 8 + preflight
        if field == "size":
            assert text.runs[0].size == 74
        else:
            assert text.position == Point2D(75 if field == "translate" else 74, 20)
        doc.to_svg(strict=True)
        assert calls[Solver] == calls[PagePlan] == 1
    ordered = document()
    for value in values:
        assign(ordered.get(1), field, value)
        ordered.to_string()
    assert doc.to_string() == ordered.to_string()
    check_save(doc)


@pytest.mark.parametrize("field", ["size", "position", "translate"])
@pytest.mark.parametrize("context", ["frame", "crop", "tag", "group", "atom", "replacement"])
def test_text_writes_respect_the_component_placement_dependencies(monkeypatch, field, context):
    def edit(publish):
        doc = document(context)
        for value in (151, 14):
            assign(doc.get(1), field, value)
            if publish:
                doc.to_string()
        return doc

    ordered = edit(True)
    with monkeypatch.context() as hooks:
        calls = track(hooks, (Solver, "_publish"))
        doc = edit(False)
        assert doc.to_string() == ordered.to_string()
        shared = context == "group" or (context == "atom" and field != "translate")
        assert calls[Solver] == (1 if shared else 2)
    assert doc.to_svg(strict=True) == ordered.to_svg(strict=True)
    check_save(doc)


@pytest.mark.parametrize("field", ["size", "position"])
def test_removal_and_observation_each_end_a_run_of_replacements(monkeypatch, field):
    doc = document()
    text = doc.get(1)
    calls = track(monkeypatch, (Solver, "_publish"))
    assign(text, field, 19)
    assign(text, field, 24)
    if field == "position":
        assert text.position == Point2D(24, 20)
    else:
        assert text.runs[0].size == 24
    assert calls[Solver] == 1
    assign(text, field, None)
    assign(text, field, 32)
    doc.to_string()
    assert calls[Solver] == 3
    check_save(doc)


@pytest.mark.parametrize("field", ["size", "position"])
def test_invalid_intermediate_inputs_are_never_hidden_by_a_later_write(field):
    doc = document()
    text = doc.get(1)
    doc.pages[0].geometry.scale(0.25, origin=(0, 0))
    before = doc.to_string()
    with pytest.raises(MutationError, match="finite"):
        assign(text, field, float("nan"))
    # The number itself is valid, but its inverse in these local axes overflows.
    assign(text, field, 1e308)
    assign(text, field, 12)
    with pytest.raises(MutationError, match="finite"):
        doc.to_string()
    assert doc.to_string() == before
    check_save(doc)


@pytest.mark.parametrize("field", ["size", "position", "translate"])
def test_a_later_failure_undoes_replacements_back_to_the_original_revision(field):
    doc = document("failure")
    before, revision = doc.to_string(), doc.geometry_version
    with pytest.raises(MutationError, match="transform origin"), doc.transaction():
        for value in range(11, 75):
            assign(doc.get(1), field, value)
        doc.get(2).geometry.rotate(15)
        doc.to_string()
    assert doc.geometry_version == revision
    assert doc.to_string() == before
    check_save(doc)


@pytest.mark.parametrize("field", ["size", "position", "translate"])
def test_implicit_failure_keeps_independent_text_replacements(field):
    doc, expected = document("failure"), document("failure")
    for value in range(11, 75):
        for target in (doc, expected):
            assign(target.get(1), field, value)
    doc.get(2).geometry.rotate(15)
    with pytest.raises(MutationError, match="transform origin"):
        doc.to_string()
    assert doc.layout_pending
    assert doc.to_string() == expected.to_string()
    check_save(doc)


@pytest.mark.parametrize("case", ["precision", "axes", "angle", "reverse", "read"])
def test_a_drag_keeps_both_steps_when_a_single_transform_cannot_certify_them(monkeypatch, case):
    def edit(publish):
        doc = document()
        text = doc.get(1)
        if case == "precision":
            text.position = (11.1234567891, 20)
        elif case == "axes":
            doc.pages[0].geometry.translate(33, 0)
        elif case == "angle":
            text.rotation_angle = 30 * 65536
        doc.to_svg(strict=True)
        doc.clear_geometry_cache()
        with monkeypatch.context() as hooks:
            calls = track(hooks, (Solver, "_publish"))
            text.geometry.translate(0.33333333 if case == "precision" else 1, 0)
            if case == "read":
                assert text.position == Point2D(12, 20)
            if publish:
                doc.to_string()
            text.geometry.translate({"precision": 1e-8, "reverse": -1}.get(case, 2), 0)
            saved = doc.to_string()
            assert calls[Solver] == 2
        if case == "precision":
            assert text.position == Point2D(11.456790129100002, 20)
        check_save(doc)
        return saved, doc.to_svg(strict=True)

    assert edit(False) == edit(True)
