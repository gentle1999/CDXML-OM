"""An interrupt in the first publication must never leave a blank, accepted drawing."""

import pytest
from publication import interrupt
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas


@pytest.mark.parametrize("stage", ("after-commits", "before-revision"))
def test_first_layout_retry_has_all_requested_sheets_and_their_content(stage):
    canvas = Canvas(unit="pt")
    first = canvas.add_page(width=300, height=200)
    first.text("A", at=(15, 20))
    line = first.line((35, 20), (90, 20))
    canvas.add_page(width=300, height=200).text("B", at=(19, 20))

    with pytest.raises(KeyboardInterrupt, match=stage), interrupt(stage):
        canvas.layout()

    # Make no other call between the interrupt and a public retry.
    result = canvas.layout()
    doc = result.to_document()
    contents = [(len(p.texts), len(p.graphics)) for p in doc.pages]
    assert contents == [(1, 1), (1, 0)]
    assert not doc.validate().errors
    assert canvas.get(canvas.object_id(line)) is line
    for page in (1, 2):
        assert svg_without_cdxml_ids(result.to_svg(page=page)) == svg_without_cdxml_ids(
            canvas.rebuild().to_svg(page=page)
        )
