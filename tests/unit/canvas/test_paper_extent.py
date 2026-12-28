"""Changing page contents can enlarge an ink crop on a fixed sheet."""

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import BoundingBox, CDXMLDocument, GraphicType
from cdxml_om.canvas import Canvas
from cdxml_om.geometry.coordinates.inputs import Inputs
from cdxml_om.geometry.page import PagePlan


def _svg(drawing, frame):
    return svg_without_cdxml_ids(drawing.to_svg(frame=frame))


@pytest.mark.parametrize("source", ["new", "reopen", "copy"])
@pytest.mark.parametrize("grouped", [False, True])
@pytest.mark.parametrize("preview", ["cold", "warm"])
def test_appending_outside_paper_matches_an_independent_projection(source, grouped, preview):
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=120, height=90)
    surface = page.group() if grouped else page
    surface.line((10, 10), (18, 20))
    if source == "reopen":
        canvas = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    elif source == "copy":
        canvas = Canvas.from_document(canvas.to_document(), unit="pt")
    page = canvas.pages[0]
    surface = page.children[0] if grouped else page
    snapshot = canvas.layout()
    if preview == "warm":
        snapshot.to_svg(frame="auto")
    with canvas.transaction() as tx:
        surface.line((210, 190), (280, 200))
        trial = tx.flush()
        fresh = canvas.rebuild()
        for frame in ("auto", "page", "content"):
            assert _svg(trial, frame) == _svg(fresh, frame)
        assert trial.to_document().root.bounding_box == BoundingBox(0, 0, 120, 90)
        tx.rollback()
    assert snapshot.to_cdxml() == canvas.to_cdxml()
    surface.line((210, 190), (280, 200))
    assert canvas.to_cdxml() == trial.to_cdxml()
    assert _svg(canvas.layout(), "auto") == _svg(canvas.rebuild(), "auto")


@pytest.mark.parametrize("reopen", [False, True])
@pytest.mark.parametrize("background", [1, 64])
@pytest.mark.parametrize("operation", ["line", "text"])
def test_first_append_does_not_measure_or_decode_passive_marks(
    monkeypatch, reopen, background, operation
):
    canvas = Canvas(unit="pt")
    page = canvas.add_page(width=400, height=300)
    for y in range(background):
        page.line((12, y), (90, y))
    if reopen:
        canvas = Canvas.from_string(canvas.to_cdxml(), unit="pt")
    page = canvas.pages[0]
    saved = canvas.layout()
    previous = set(canvas.object_id(item) for item in page.children)

    def local_only(fn):
        def check(self, item, *args, **kwargs):
            assert getattr(item, "id", None) not in previous
            return fn(self, item, *args, **kwargs)

        return check

    with monkeypatch.context() as hooks:
        for cls, name in [(PagePlan, "_compute"), (Inputs, "import_control")]:
            hooks.setattr(cls, name, local_only(getattr(cls, name)))
        with canvas.transaction() as tx:
            if operation == "line":
                page.line((30, 60), (80, 70))
            else:
                page.text("new", at=(35, 65))
            trial = tx.flush()
            tx.rollback()
    assert trial.to_svg() != saved.to_svg()
    assert canvas.to_cdxml() == saved.to_cdxml()


@pytest.mark.parametrize("paper", [False, True])
def test_native_insertion_distinguishes_paper_from_a_document_crop(paper):
    width = 100 if paper else 300
    doc = CDXMLDocument.from_string(
        '<CDXML BoundingBox="10 20 110 120">'
        f'<page BoundingBox="10 20 110 120" Width="{width}" Height="100">'
        '<graphic id="2" GraphicType="Line" BoundingBox="30 40 70 80"/>'
        "</page></CDXML>"
    )
    with doc.transaction():
        doc.pages[0].graphics.create(
            graphic_type=GraphicType.LINE, bounding_box=(170, 90, 200, 130)
        )
    box = doc.root.bounding_box
    if paper:
        assert box == BoundingBox(10, 20, 110, 120)
    else:
        assert box.right >= 200 and box.bottom >= 130
    assert doc.to_svg(strict=True) == CDXMLDocument.from_string(doc.to_string()).to_svg(strict=True)
