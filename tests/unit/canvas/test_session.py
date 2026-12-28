"""A logical edit must reach the same native solver, regardless of its starting point."""

from __future__ import annotations

from collections import Counter
from dataclasses import astuple
from typing import get_args

import pytest
from tests.exports import marked_cdxml
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import Arrow, CDXMLDocument, Node, Point2D, Point3D
from cdxml_om.canvas import Atom, Canvas, EnergyProfile, Group, Level, Stroke, Text
from cdxml_om.canvas.adapters.protocol import Update, recover, revise
from cdxml_om.canvas.changes import Control
from cdxml_om.canvas.drawing import Item, Page
from cdxml_om.geometry.page.resolve import PagePlan
from cdxml_om.layout.engine.solver import Solver
from cdxml_om.layout.logical import LogicalGeometry


def test_every_handle_can_be_updated_without_reconstruction():
    declared = set()
    for cls in (*get_args(Item), Page, Level, Atom):
        adapter = revise.dispatch(cls)
        assert isinstance(adapter, Update)
        declared.update(adapter.controls)
    assert declared == set(Control)
    assert recover.dispatch(Arrow) != recover.dispatch(object)


def sample(reload, sheets=1):
    canvas = Canvas(unit="pt")
    for i in range(sheets):
        page = canvas.add_page(width=480, height=240)
        page.text(f"page {i}", at=(20, 160))
        page.arrow((60, 55), (80, 55))
        fragment = page.molecule()
        fragment.bond(fragment.atom("C", at=(20, 70)), fragment.atom("O", at=(40, 70)))
        graph = page.energy_profile(width=20)
        low = graph.level(at=(70, 90))
        high = graph.level(at=(170, 25))
        high.text("TS", at=(-5, -10))
        graph.path(low, high)
    if reload:
        canvas = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    return canvas


def trace(hooks, *, writes=None):
    """Count actual operation and drawing-plan executions, independent of public statistics."""
    operations = Counter()
    resolved = []
    original = LogicalGeometry.apply
    project = Solver.project
    compute = PagePlan._compute

    def run(model, command, *args, **kwargs):
        operations[type(command).__name__] += 1
        return original(model, command, *args, **kwargs)

    def submit(solver, target, parameters, *args, **kwargs):
        # Record the actual native write set as well as motion commands. A
        # one-end edit cannot submit the tail, a style or a second projection.
        keys = tuple(change.name for change in target) + tuple(p.property_id for p in parameters)
        operations[keys] += 1
        if writes is not None:
            writes.extend((c.owner.id, c.value) for c in target)
        return project(solver, target, parameters, *args, **kwargs)

    def measure(plan, item, *args, **kwargs):
        resolved.append((type(item), item.id))
        return compute(plan, item, *args, **kwargs)

    hooks.setattr(LogicalGeometry, "apply", run)
    hooks.setattr(Solver, "project", submit)
    hooks.setattr(PagePlan, "_compute", measure)
    return operations, resolved


@pytest.mark.parametrize("reload", [False, True])
@pytest.mark.parametrize("output", ["layout", "svg", "cdxml"])
def test_drag_coalesces_one_endpoint_and_keeps_unrelated_ink_warm(reload, output, monkeypatch):
    canvas = sample(reload)
    arrow = canvas.pages[0].children[1]
    assert isinstance(arrow, Stroke)
    canvas.to_svg()
    identifier = canvas.object_id(arrow)

    def unexpected(*args, **kwargs):
        pytest.fail("a control edit recreated, cloned or reparsed the drawing")

    with monkeypatch.context() as hooks:
        for name in ("new", "from_string", "from_file", "copy"):
            hooks.setattr(CDXMLDocument, name, unexpected)
        ops, resolved = trace(hooks)
        for index in range(100):
            arrow.end = (90 + index, 65)
        assert arrow.end == pytest.approx((189, 65))
        assert not ops and not resolved
        if output == "layout":
            canvas.layout()
        elif output == "svg":
            canvas.to_svg()
        else:
            canvas.to_cdxml()
        assert canvas.last_layout.controls == 1
        assert not canvas.last_layout.additions
        assert canvas.last_layout.pages == (1,)
        canvas.to_svg()
        canvas.to_cdxml()
        assert ops == {("head_3d",): 1}
        assert resolved == [(Arrow, identifier)]
    assert canvas.object_id(arrow) == identifier
    assert canvas.get(identifier) is arrow
    native = canvas.to_document().get(Arrow, identifier)
    assert native.tail_3d == Point3D(60, 55, 0)
    assert native.head_3d == Point3D(189, 65, 0)


@pytest.mark.parametrize("reload", [False, True])
@pytest.mark.parametrize("first", [1, 2])
def test_page_preview_consumes_only_the_requested_sheet(reload, first, monkeypatch):
    canvas = sample(reload, sheets=2)
    baseline = canvas.layout()
    old = [baseline.to_svg(page=number) for number in (1, 2)]
    original = baseline.to_cdxml()
    items = [page.children[1] for page in canvas.pages]
    for i, item in enumerate(items):
        item.end = (110 + i, 55)
    second = 3 - first
    with monkeypatch.context() as hooks:
        ops, resolved = trace(hooks)
        assert canvas.to_svg(page=first) != old[first - 1]
        assert ops == {("head_3d",): 1}
        assert resolved == [(Arrow, canvas.object_id(items[first - 1]))]
        assert canvas.last_layout.pages == (first,)
        assert baseline.to_cdxml() == original
        assert canvas.to_svg(page=first) != old[first - 1]
        assert not canvas.last_layout.pages
        assert ops == {("head_3d",): 1}
        assert canvas.to_svg(page=second) != old[second - 1]
        assert canvas.last_layout.pages == (second,)
        assert ops == {("head_3d",): 2}
    assert [baseline.to_svg(page=n) for n in (1, 2)] == old
    assert [a.head_3d.x for a in canvas.to_document().arrows] == [110, 111]


@pytest.mark.parametrize("reload", [False, True])
def test_noop_and_unit_changes_preserve_the_solved_revision(reload, monkeypatch):
    canvas = sample(reload)
    snapshot = canvas.layout()
    previous = snapshot.to_svg()
    line = canvas.pages[0].children[1]
    end = line.end
    with monkeypatch.context() as hooks:
        calls, measured = trace(hooks)
        line.end = (20, 20)
        line.end = end
        canvas.unit = "in"
        assert canvas.layout() is snapshot
        assert not canvas.last_layout.controls
        assert canvas.to_svg() == previous
        assert not calls and not measured
    line.end = (2, 1)
    updated = canvas.to_document().arrows[0]
    assert updated.head_3d == Point3D(144, 72, 0)
    assert snapshot.to_svg() == previous


@pytest.mark.parametrize("reload", [False, True])
@pytest.mark.parametrize("edit", ["atom", "width", "level"])
def test_only_graph_drivers_are_submitted(reload, edit, monkeypatch):
    canvas = sample(reload)
    page = canvas.pages[0]
    canvas.to_svg()
    profile = page.children[3]
    assert isinstance(profile, EnergyProfile)
    level = profile.levels[1]
    writes = []
    with monkeypatch.context() as hooks:
        ops, measured = trace(hooks, writes=writes)
        if edit == "atom":
            page.children[2].atoms[0].translate(5, 6)
        elif edit == "width":
            level.width = 30
        else:
            level.translate(10, 20)
        doc = canvas.to_document()
        assert canvas.last_layout.controls == 1
        assert ops == ({("position", "position"): 1} if edit == "width" else {"Motion": 1})
        assert not any(cls is Arrow for cls, _ in measured)
    graph = doc.pages[0].fragments[1]
    if edit == "width":
        assert Counter(writes) == {
            (graph.nodes[3].id, Point2D(155, 25)): 1,
            (graph.nodes[5].id, Point2D(185, 25)): 1,
        }
    xs = [n.position.x for n in graph.nodes]
    assert xs[:3] == [60, 70, 80]
    assert (
        xs[3:]
        == {"atom": [160, 170, 180], "width": [155, 170, 185], "level": [170, 180, 190]}[edit]
    )
    assert doc.get(Node, canvas.object_id(level)) is graph.nodes[4]
    assert doc.pages[0].texts[-1].position == (
        Point2D(175, 35) if edit == "level" else Point2D(165, 15)
    )
    assert (
        CDXMLDocument.from_string(doc.to_string()).to_svg(frame="page", padding=0)
        == canvas.to_svg()
    )


@pytest.mark.parametrize("via", ["file", "text", "native"])
@pytest.mark.parametrize("unit, inch", [("cm", 2.54), ("pt", 72), ("mm", 25.4), ("in", 1)])
def test_nonzero_page_origin_and_vendor_data_survive_edits(tmp_path, via, unit, inch):
    source = """<?source before?><!DOCTYPE CDXML SYSTEM "example.dtd">
    <CDXML custom="keep"><page id="7" BoundingBox="10 30 226 174">
    <!--preserve--><group id="2" Vendor="whatever">
    <t id="3" p="82 102" Extra="yes"><s size="10">X</s></t><alien key="1"/></group>
    </page></CDXML><!--after--><?audit last?>"""
    source_doc = CDXMLDocument.from_string(source)
    original = source_doc.to_string()
    if via == "file":
        path = tmp_path / "drawing.cdxml"
        path.write_text(source, encoding="utf-8")
        canvas = Canvas.from_file(path, unit=unit)
    elif via == "text":
        canvas = Canvas.from_string(source, unit=unit)
    else:
        canvas = Canvas.from_document(source_doc, unit=unit)
    assert canvas.to_cdxml() == marked_cdxml(source_doc)
    assert source_doc.to_string() == original
    page = canvas.pages[0]
    assert page.size == pytest.approx((3 * inch, 2 * inch))
    label, group = canvas.get(3), canvas.get(2)
    assert isinstance(label, Text) and isinstance(group, Group)
    assert label.parent is group and group.parent is page
    assert canvas.get(7) is page
    assert label.page_position == pytest.approx((inch, inch))
    label.page_position = (2 * inch, 0.5 * inch)
    page.arrow((0, 0), (inch, inch))
    output = canvas.to_document()
    assert astuple(output.get(3).position) == pytest.approx((154, 66))
    assert output.arrows[0].tail_3d == Point3D(10, 30, 0)
    assert output.arrows[0].head_3d == Point3D(82, 102, 0)
    xml = output.to_string()
    for token in (
        "<?source before?>",
        "<!--preserve-->",
        'Extra="yes"',
        'custom="keep"',
        'Vendor="whatever"',
        '<alien key="1"/>',
        "<!--after--><?audit last?>",
        '<!DOCTYPE CDXML SYSTEM "example.dtd">',
    ):
        assert token in xml
    assert source_doc.to_string() == original
    assert 'viewBox="10 30 216 144"' in canvas.to_svg(strict=False)


def test_copy_includes_pending_edits_without_sharing_the_sources_session(monkeypatch):
    source = CDXMLDocument.from_string(
        '<CDXML><page><t id="1" p="50 20"><s>Keep</s></t></page></CDXML>'
    )
    source.get(1).geometry.translate(20, 0)
    assert source.layout_pending

    def unexpected(*args, **kwargs):
        pytest.fail("copy must not export raw XML or reparse text")

    with monkeypatch.context() as hooks:
        hooks.setattr(CDXMLDocument, "tree", property(unexpected))
        hooks.setattr(CDXMLDocument, "from_string", unexpected)
        hooks.setattr(CDXMLDocument, "to_string", unexpected)
        canvas = Canvas.from_document(source, unit="pt")
        canvas.get(1).translate(10, 0)
        branch = canvas.to_document()
    source.get(1).geometry.translate(0, 10)
    branch.get(1).geometry.translate(-5, 5)
    assert source.get(1).position == Point2D(70, 30)
    assert branch.get(1).position == Point2D(75, 25)
    assert canvas.to_document().get(1).position == Point2D(80, 20)
    assert canvas.pages[0].size == pytest.approx((21 * 72 / 2.54, 29.7 * 72 / 2.54))


@pytest.mark.parametrize("method", ["preview", "save"])
def test_first_preview_only_materializes_the_requested_page(method, tmp_path):
    canvas = Canvas(unit="pt")
    first, second, third = [canvas.add_page(width=250, height=250) for _ in range(3)]
    pending = first.molecule().condensed("X", at=(20, 30))
    line = second.arrow((12, 12), (50, 50))
    label = third.text("edit", at=(30, 60))
    assert canvas.find(Stroke) == (line,)
    assert canvas.find(Page) == canvas.pages
    assert canvas.find(Text) == (label,)
    assert canvas.object_id(line) is None

    if method == "preview":
        preview = canvas.to_svg(page=2)
    else:
        path = tmp_path / "preview.svg"
        canvas.save(path, page=2)
        preview = path.read_text(encoding="utf-8")

    assert canvas.last_layout.pages == (2,)
    assert canvas.object_id(label) is canvas.object_id(pending) is None
    identifier = canvas.object_id(line)
    assert identifier is not None
    label.value = "ready"
    with pytest.raises(ValueError, match="inner graph"):
        canvas.layout()
    assert canvas.get(identifier) is line
    assert canvas.object_id(label) is canvas.object_id(pending) is None
    assert canvas.to_svg(page=2) == preview
    assert not canvas.last_layout.pages

    atom = pending.atom("N", at=(1, 2))
    doc = canvas.to_document()
    assert canvas.last_layout.pages == (1, 3)
    assert canvas.get(identifier) is line
    assert canvas.find(Atom)[-1] is atom
    assert doc.get(canvas.object_id(atom)).element == 7
    assert doc.pages[2].texts[0].plain_text == "ready"
    assert not doc.validate().errors
    assert preview == canvas.to_svg(page=2)
    restored = Canvas.from_string(doc.to_string())
    assert restored.find(Stroke) == (restored.get(identifier),)
    assert restored.to_svg(page=2) == preview


@pytest.mark.parametrize("reload", [False, True])
def test_append_page_preserves_existing_snapshot_and_identity(reload):
    canvas = sample(reload)
    first = canvas.layout()
    old = first.to_cdxml()
    existing = canvas.find(Stroke)[0]
    identifier = canvas.object_id(existing)
    second = canvas.add_page(width=321, height=120)
    second.arrow((12, 20), (22, 55))
    assert canvas.to_svg() == first.to_svg()
    assert canvas.last_layout.pages == ()
    assert 'viewBox="0 0 321 120"' in canvas.to_svg(page=2)
    assert canvas.last_layout.pages == (2,)
    assert first.to_cdxml() == old
    with pytest.raises(ValueError, match="unavailable"):
        first.to_svg(page=2)
    assert canvas.get(identifier) is existing
    assert len(canvas.to_document().pages) == 2


@pytest.mark.parametrize("reload", [False, True])
def test_undeclared_input_cannot_be_silently_accepted(reload):
    canvas = sample(reload)
    prior = canvas.layout()
    before = prior.to_cdxml()
    title = canvas.find(Text)[0]
    title.translate(8, -8)
    journal = title.units.__cdxml_changes__
    journal.record(title, Control.SWEEP, 0, 5)
    with pytest.raises(TypeError, match="Text cannot apply SWEEP"):
        canvas.layout()
    assert prior.to_cdxml() == before

    journal.record(title, Control.SWEEP, 5, 0)
    current = canvas.to_document()
    assert current.get(canvas.object_id(title)).position == Point2D(28, 152)
    assert canvas.last_layout.controls == 1


@pytest.mark.parametrize("unit", ["cm", "mm", "in", "pt"])
@pytest.mark.parametrize("reload", [True, False])
@pytest.mark.parametrize("operation", ["page", "translate", "rotate", "scale"])
def test_equivalent_pose_round_trips_leave_no_pending_control(unit, reload, operation, monkeypatch):
    canvas = Canvas()
    group = canvas.add_page(width=12, height=8).group(at=(1.2344567, 2.34555321))
    group.rotate(23)
    group.scale(1.057)
    group.text("X", at=(1.23552, 3.36))
    group.arrow((1.12451, 0.82), (3.17, 2.02))
    if reload:
        canvas = Canvas.from_string(canvas.to_cdxml())
        (group,) = canvas.find(Group)
    initial = canvas.layout()
    canvas.unit = unit
    with monkeypatch.context() as hooks:
        calls, resolved = trace(hooks)
        for item in (group, *group.children):
            if operation == "page":
                item.page_position = item.page_position
            elif operation == "translate":
                item.translate(10.1, 2.5)
                item.translate(-10.1, -2.5)
            elif operation == "rotate":
                item.rotate(19, origin=(3.46, 0.27))
                item.rotate(-19, origin=(3.46, 0.27))
            else:
                item.scale(1.3, origin=(0.12, 0.8))
                item.scale(1 / 1.3, origin=(0.12, 0.8))
        assert canvas.layout() is initial
        assert not canvas.last_layout.controls
        assert not calls and not resolved


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize("mode", ["append", "deferred"])
def test_new_sheets_do_not_reflow_each_component_or_reset_existing_inputs(
    monkeypatch, reopen, mode
):
    from cdxml_om.layout import Reflow

    canvas = sample(False)
    if reopen:
        canvas = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    first = canvas.find(Stroke)[0]
    if mode == "deferred":
        second = canvas.add_page(width=150, height=200)
    canvas.to_svg()
    first.end = (87, 55)
    before = canvas.to_svg()
    if mode == "append":
        second = canvas.add_page(width=150, height=200)
    second.text("Product", at=(72, 119))
    profile = second.energy_profile(width=14)
    profile.path(
        profile.level(at=(20, 90)), profile.level(at=(70, 45)), profile.level(at=(120, 100))
    )
    second.equilibrium_arrow(at=(75, 20), length=40).label("T", gap=3)

    def unexpected(*args, **kwargs):
        pytest.fail("reflow of an incomplete sheet")

    with monkeypatch.context() as hooks:
        hooks.setattr(Reflow, "__call__", unexpected)
        preview = canvas.to_svg(page=2)
    assert canvas.last_layout.pages == (2,)
    assert canvas.to_svg() == before
    first.end = (90, 55)
    doc = canvas.to_document()
    assert doc.arrows[0].head_3d == Point3D(90, 55, 0)
    assert not doc.validate().issues
    assert Canvas.from_document(doc).to_svg(page=2) == preview


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize("grouped", [False, True])
@pytest.mark.parametrize("empty", [False, True])
def test_append_complete_subtrees_measures_the_existing_container_once(
    monkeypatch, reopen, grouped, empty
):
    from cdxml_om.layout import Reflow

    def start():
        canvas = Canvas(unit="pt")
        page = canvas.add_page(width=260, height=190)
        parent = page.group(at=(4, 3)) if grouped else page
        if not empty:
            parent.arrow((10, 130), (170, 130))
        return canvas

    def extend(canvas):
        surface = canvas.find(Group)[0] if grouped else canvas.pages[0]
        graph = surface.energy_profile(width=18)
        left, right = graph.level(at=(35, 75)), graph.level(at=(155, 42))
        left.text("A", at=(-4, 14))
        right.text("B", at=(-4, -8))
        graph.path(left, right)
        molecule = surface.molecule()
        molecule.bond(molecule.atom("C", at=(28, 102)), molecule.atom("O", at=(46, 102)))
        return surface.arrow((15, 16), (64, 16))

    eager = start()
    extend(eager)
    expected = eager.to_svg()
    actual = start()
    if reopen:
        actual = Canvas.from_string(actual.to_cdxml(), unit="pt")
    snapshot = actual.layout()
    before = snapshot.to_cdxml()
    arrow = extend(actual)
    original = Reflow.__call__
    measured = []

    def record(request, *args, **kwargs):
        measured.append(request)
        return original(request, *args, **kwargs)

    with monkeypatch.context() as hooks:
        hooks.setattr(Reflow, "__call__", record)
        preview = actual.to_svg()
    # The initial group's annotation already had its own permanent ID.
    # A one-shot build assigns nonprinting annotations after all visible objects.
    assert svg_without_cdxml_ids(preview) == svg_without_cdxml_ids(expected)
    assert len(measured) <= 1
    assert snapshot.to_cdxml() == before
    assert Canvas.from_string(actual.to_cdxml()).to_svg() == preview
    arrow.end = (80, 20)
    assert actual.to_document().get(actual.object_id(arrow)).head_3d == (
        Point3D(84, 23, 0) if grouped else Point3D(80, 20, 0)
    )


@pytest.mark.parametrize("grouped", [False, True])
def test_bulk_insertion_extends_a_real_crop_and_can_be_undone(grouped):
    drawing = '<t id="3" p="12 16" BoundingBox="12 8 20 18"><s>Q</s></t>'
    if grouped:
        drawing = f'<group id="2" BoundingBox="0 0 25 25">{drawing}</group>'
    source = f'<CDXML BoundingBox="0 0 25 25"><page id="1">{drawing}</page></CDXML>'
    canvas = Canvas.from_string(source, unit="pt")
    surface = canvas.get(2 if grouped else 1)
    arrow = surface.arrow(surface.from_page((65, 20)), surface.from_page((120, 40)))
    second = surface.molecule().condensed("Z", at=(20, 20))
    with pytest.raises(ValueError, match="inner graph"):
        canvas.layout()
    assert canvas.object_id(arrow) is None
    second.atom("O", at=(0, 0))
    doc = canvas.to_document()
    assert doc.root.bounding_box.right >= 120
    if grouped:
        assert doc.get(2).bounding_box.right >= 120
    assert doc.get(3).position == Point2D(12, 16)
    assert canvas.to_svg() == Canvas.from_document(doc).to_svg()
