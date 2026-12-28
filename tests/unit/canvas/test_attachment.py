"""Attach native sibling captions explicitly without guessing their owners."""

from __future__ import annotations

import pytest

from cdxml_om.canvas import Canvas, Group, Level, Text


@pytest.mark.parametrize("state", ["new", "solved", "reopened", "new-level", "new-text"])
@pytest.mark.parametrize("pose", ["unchanged", "translate", "nested", "first-move", "simultaneous"])
def test_attach_preserves_page_pose_then_follows_level_with_no_duplicate_text(state, pose):
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=400, height=200)
    group = page.group(at=(10, 12))
    graph = group.energy_profile(width=23, at=(3, 7))
    graph.rotate(17)
    if state != "new-level":
        level = graph.level(at=(62, 46))
        level.scale(1.2)
    if state != "new-text":
        label = group.text("3.2", at=(24, 30), size=9, bold=True)
    if state != "new":
        before = canvas.layout()
        if state == "reopened":
            canvas = Canvas.from_string(before.to_cdxml(), unit="pt")
            (group,) = canvas.find(Group)
            (label,) = canvas.find(Text)
            (level,) = canvas.find(Level)
    if state == "new-level":
        level = graph.level(at=(62, 46))
        level.scale(1.2)
    if state == "new-text":
        label = group.text("3.2", at=(24, 30), size=9, bold=True)
    identifier = canvas.object_id(label)
    group.text("pending", at=(5, 75))
    if pose in ("first-move", "simultaneous"):
        label.translate(6, 5)
        level.rotate(7)
        level.translate(11, 4)
    initial = label.page_position
    level.attach(label)
    assert label.page_position == pytest.approx(initial)
    assert label.parent is level
    assert level.attach(label) is label
    assert label not in group.children
    assert group.find(Text).count(label) == 1
    if pose in ("translate", "simultaneous"):
        x, y = level.page_position
        level.page_position = (x + 13, y - 6)
        assert label.page_position == pytest.approx((initial[0] + 13, initial[1] - 6))
    if pose in ("nested", "simultaneous"):
        level.scale(1.1)
        level.rotate(20)
        group.rotate(20)
        group.scale(1.2)
        label.translate(5, 2)
    group.text("later", at=(5, 100))
    doc = canvas.to_document()
    assert not doc.validate().errors
    assert len(doc.pages[0].groups[0].texts) == 3
    key = canvas.object_id(label)
    assert key is not None and (identifier is None or key == identifier)
    restored = Canvas.from_document(doc, unit="pt")
    other = restored.get(key)
    assert isinstance(other.parent, Level)
    assert other.position == pytest.approx(label.position, abs=1e-6)
    assert other.page_position == pytest.approx(label.page_position, abs=1e-6)
    assert other.size == pytest.approx(label.size, abs=1e-6)
    assert sorted(x.value for x in restored.find(Text)) == ["3.2", "later", "pending"]
    assert canvas.to_svg() == restored.to_svg()

    level.translate(-11, 20)
    other.parent.translate(-11, 20)
    assert canvas.to_svg() == restored.to_svg()


def test_unrelated_surfaces_cannot_acquire_an_existing_label():
    canvas = Canvas()
    page = canvas.add_page(width=10, height=7)
    a, b = page.group(), page.group()
    level = b.energy_profile(width=2).level(at=(3, 4))
    label = a.text("local", at=(2, 2))
    snapshot = canvas.layout()
    with pytest.raises(ValueError, match="same drawing surface"):
        level.attach(label)
    assert label.parent is a
    assert canvas.layout() is snapshot


@pytest.mark.parametrize("kind", ["parent", "group", "line"])
def test_a_level_can_only_adopt_text_even_if_untyped_callers_pass_its_ancestor(kind):
    canvas = Canvas()
    page = canvas.add_page(width=8, height=4)
    profile = page.energy_profile(width=1)
    level = profile.level(at=(2, 3))
    other = {"parent": profile, "group": page.group(), "line": page.line((1, 1), (2, 2))}[kind]
    snapshot = canvas.layout()
    with pytest.raises(TypeError, match="text"):
        level.attach(other)
    assert other.parent is page
    assert level.parent is profile and not level.children
    assert canvas.layout() is snapshot
