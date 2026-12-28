"""Field collection must not extend the write contract of an individual component."""

from __future__ import annotations

import pytest

from cdxml_om import Point2D
from cdxml_om.canvas import Canvas
from cdxml_om.canvas.adapters.dependencies import SELF, Relation, ports
from cdxml_om.geometry.coordinates.bindings import POSITION, RUN_SIZE
from cdxml_om.geometry.coordinates.state import Control
from cdxml_om.geometry.operations.context import FollowerTarget


@pytest.mark.parametrize(
    "path", ["row", "action", "parts", "output", "follower", "native", "drain"]
)
def test_a_scoped_calculation_cannot_submit_other_components_or_undeclared_slots(path):
    board = Canvas(unit="pt")
    page = board.add_page(width=480, height=180)
    a = page.text("a", at=(12, 40))
    b = page.text("b", at=(66, 40))
    board.layout()
    ctx = board._session._ctx
    own, other = ctx.objects[a], ctx.objects[b]
    point = Point2D(27, 60)
    fields = frozenset({POSITION.property_id})
    row = {"position": point}
    run = own.runs[0]
    before = ctx.doc.to_string()

    def shift_other(layout):
        layout.coords.set(other, POSITION, point)

    target = FollowerTarget(shift_other, (other,))
    with (
        pytest.raises(TypeError, match="undeclared projection"),
        ctx.batch(),
        ctx.component_fields(),
    ):
        ctx.project_fields(a, fields, row, local=True)
        with ctx.projecting(ports(POSITION, Relation.LABELS), item=a, reads=SELF):
            if path == "row":
                ctx.project_fields(b, fields, row, local=True)
            elif path == "action":
                ctx.after_fields(lambda: setattr(other, "position", point))
            elif path == "parts":
                ctx.stage_parts(a, (Control(other, POSITION, point),))
            elif path == "output":
                ctx.stage_parts(a, (Control(run, RUN_SIZE, 15.0),))
            elif path == "follower":
                ctx.stage_follower(a, target)
            elif path == "native":
                ctx.doc.__cdxml_project_controls__({own: (fields, row)}, followers=((own, target),))
            else:
                ctx.flush_fields()
    assert not ctx.collecting
    assert ctx.doc.to_string() == before
    assert not ctx.doc.validate().errors
