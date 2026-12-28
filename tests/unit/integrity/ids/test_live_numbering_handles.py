"""An allocator, reservation batch or cursor cannot be forked outside its document."""

from copy import copy, deepcopy

import pytest

from cdxml_om import CDXMLDocument
from cdxml_om.core.ids.index import ElementIndex
from cdxml_om.core.models import unwrap


@pytest.mark.parametrize("copier", [copy, deepcopy])
@pytest.mark.parametrize(
    "service",
    ["registry", "document", "font", "batch", "cursor", "index", "font_cursor", "pending_table"],
)
def test_copying_an_id_service_cannot_split_its_cursor_or_reservation_history(service, copier):
    doc = CDXMLDocument.from_string('<CDXML><fonttable/><page id="10"/></CDXML>')
    registry = doc.objects.ids
    cursor = registry.document.candidates(set())
    batch = registry.batch()
    font = batch.local(unwrap(doc.font_table))
    target = {
        "registry": registry,
        "document": registry.document,
        "font": registry.for_edit(unwrap(doc.font_table)),
        "batch": batch,
        "cursor": cursor,
        "index": ElementIndex(),
        "font_cursor": font.candidates(set()),
        "pending_table": font,
    }[service]
    with pytest.raises(TypeError, match="cannot copy live"):
        copier(target)
    assert next(cursor) == 1
    assert doc.font_table.fonts.create(name="A").id == 1
    assert doc.pages[0].graphics.create().id == 1
