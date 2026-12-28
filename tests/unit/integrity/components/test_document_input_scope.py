"""A callback can retain an OM handle without retaining its caller's permissions."""

from operator import attrgetter, methodcaller

import pytest
from tests.unit.integrity.components.test_native_input_scope import _board, _update

from cdxml_om import CDXMLDocument, Graphic, Text, TextRun
from cdxml_om.canvas import Canvas
from cdxml_om.canvas.adapters.dependencies import SELF, Relation, ports
from cdxml_om.core.models import unwrap

_SOURCE = (
    '<CDXML><page id="1" Width="250" Height="160" BoundingBox="0 0 250 160">'
    '<graphic id="2" GraphicType="Rectangle" BoundingBox="10 10 90 50"/>'
    '<fragment id="3"><n id="4" p="50 110"/><n id="5" p="80 110"/>'
    '<b id="6" B="4" E="5"/><coloredmoleculararea id="7" BasisObjects="6" bgcolor="0"/>'
    "</fragment></page></CDXML>"
)


@pytest.mark.parametrize(
    "operation",
    [
        pytest.param(methodcaller(name), id=name)
        for name in (
            "copy",
            "validate",
            "normalize_chemdraw_tags",
            "clear_geometry_cache",
            "reindex",
            "begin",
            "transaction",
            "commit",
            "rollback",
            "flush",
            "create_font_table",
            "create_color_table",
        )
    ]
    + [
        pytest.param(attrgetter(name), id=name)
        for name in ("auto_layout", "geometry_version", "layout_pending", "in_transaction")
    ]
    + [pytest.param(lambda doc: setattr(doc, "auto_layout", False), id="configure")],
)
def test_scoped_rule_cannot_observe_or_mutate_a_document_as_a_whole(operation):
    board = Canvas.from_string(_SOURCE, unit="pt")
    board.layout()
    ctx = board._session._ctx
    item = board.get(2)
    doc = ctx.doc
    area = doc.get(7)
    other = doc.copy()
    before = doc.to_string(), doc.geometry_version

    def apply(item, context, delta):
        context.native(item, Graphic).bold_width = 2.5
        # The callback's permissions are local to the document it projects.
        assert other.normalize_chemdraw_tags() == 1
        assert not other.validate().errors
        operation(context.doc)

    with pytest.raises(TypeError, match="undeclared projection input"):
        _update(ctx, item, apply, SELF)
    assert (doc.to_string(), doc.geometry_version) == before
    assert doc.get(7) is area and area.xml_tag == "coloredmoleculararea"
    assert doc.normalize_chemdraw_tags() == 1
    assert not doc.copy().validate().errors


@pytest.mark.parametrize(
    "channel",
    [
        "get",
        "typed",
        "missing",
        "registry",
        "identity",
        "reference",
        "indexed",
        "subtree",
        "allocator",
        "reserve",
        "resource",
        "membership",
        "codec",
        "transaction",
    ],
)
def test_retained_document_services_check_the_active_rule_before_work(channel):
    ctx, first, second, _, _ = _board()
    doc = ctx.doc
    registry = doc.objects
    allocator = registry.ids.document
    other = ctx.native(second, Graphic)
    key = other.id
    parent, raw = unwrap(other.parent), unwrap(other)
    transaction = doc.transaction()
    original = doc.to_string(), allocator.next_available()

    def apply(item, context, delta):
        if channel == "get":
            doc.get(key)
        elif channel == "typed":
            doc.get(Graphic, key)
        elif channel == "missing":
            doc.get(904)
        elif channel == "registry":
            registry.by_id(key)
        elif channel == "identity":
            registry.require_identity(other, "other")
        elif channel == "reference":
            registry.reference_ids((other,))
        elif channel == "indexed":
            registry.document_id_for(raw)
        elif channel == "subtree":
            tuple(registry.wrapped_subtree(parent))
        elif channel == "allocator":
            allocator.next_available()
        elif channel == "reserve":
            allocator.allocate()
        elif channel == "resource":
            registry.resources.values("font")
        elif channel == "membership":
            registry.collections.append_state(parent)
        elif channel == "codec":
            doc.decode_value(Graphic.id.property_id, str(key), raw)
        else:
            with transaction:
                pass

    with pytest.raises(TypeError, match="undeclared projection input"):
        _update(ctx, first, apply, SELF)
    assert not doc.in_transaction
    assert (doc.to_string(), allocator.next_available()) == original
    assert registry.by_id(key) is other


@pytest.mark.parametrize("kind", ["children", "collection", "document", "subtree", "ids"])
def test_denied_resume_does_not_advance_or_close_a_retained_iterator(kind):
    ctx, first, second, _, _ = _board()
    doc = ctx.doc
    own = ctx.native(first, Graphic)
    other = ctx.native(second, Graphic)
    page = own.parent
    expected = other
    if kind == "children":
        cursor = page.iter_children()
    elif kind == "collection":
        cursor = iter(page.graphics)
    elif kind == "document":
        cursor = iter(doc.graphics)
    elif kind == "subtree":
        cursor = iter(doc.objects.wrapped_subtree(unwrap(page)))
        assert next(cursor) is page
    else:
        manager = doc.objects.ids.document
        cursor = manager.candidates(set())
        expected = manager.next_available()
    if kind != "ids":
        assert next(cursor) is own

    def apply(item, context, delta):
        next(cursor)

    with pytest.raises(TypeError, match="undeclared projection input"):
        _update(ctx, first, apply, SELF)
    assert next(cursor) == expected


def test_declared_collection_and_resource_resolution_still_work_from_retained_handles():
    ctx, _, _, first, _ = _board()
    label = ctx.native(first, Text)
    runs = iter(label.runs)
    children = label.iter_children()
    expected = label.runs[0]
    font = expected.font_resource
    reads = ports(Relation.STRUCTURE, TextRun.font_id, members=(TextRun,))

    def consume(item, context, delta):
        assert label.xml_tag == "t"
        assert next(runs) is next(children) is expected
        assert expected.font_resource is font

    _update(ctx, first, consume, reads)
    assert CDXMLDocument.from_string(ctx.doc.to_string()).validate().is_valid


def test_declared_structure_is_limited_to_the_selected_native_owner():
    ctx, first, second, _, _ = _board()
    own, other = ctx.native(first, Graphic), ctx.native(second, Graphic)

    def consume(item, context, delta):
        assert own.xml_tag == "graphic"
        with pytest.raises(TypeError, match="undeclared projection input owner"):
            _ = other.xml_tag
        with pytest.raises(TypeError, match="undeclared projection input owner"):
            _ = other.parent

    _update(ctx, first, consume, ports(Relation.STRUCTURE))


def test_direct_child_operations_keep_declared_output_ownership():
    ctx, _, _, first, second = _board()
    own, other = ctx.native(first, Text), ctx.native(second, Text)
    parent, foreign = unwrap(own), unwrap(other)
    outputs = ports(Relation.MEMBERS, Relation.LABELS, members=(TextRun,))
    with ctx.batch(), ctx.projecting(outputs, item=first, reads=SELF):
        row = ctx.doc.create_child(parent, TextRun.__spec_id__, "runs", {"content": "x"})
        ctx.doc.remove_child(parent, TextRun.__spec_id__, row)
        with pytest.raises(TypeError, match="undeclared projection target"):
            ctx.doc.create_child(foreign, TextRun.__spec_id__, "runs", {"content": "x"})
    assert len(own.runs) == len(other.runs) == 1


def test_transaction_status_remains_available_after_an_early_commit():
    doc = CDXMLDocument.new()
    with doc.transaction() as tx:
        assert doc.in_transaction
        tx.commit()
        assert not doc.in_transaction
