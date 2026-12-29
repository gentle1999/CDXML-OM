"""Check imported Canvas drawings against the source, a rebuild and a reload."""

from tests.exports import marked_cdxml
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas


def svg(source):
    return svg_without_cdxml_ids(source.to_svg(frame="page", padding=0, strict=True))


def open_canvas(body):
    xml = f'<CDXML><page id="1" BoundingBox="0 0 280 170">{body}</page></CDXML>'
    source = CDXMLDocument.from_string(xml)
    assert not source.validate().errors
    canvas = Canvas.from_string(xml, unit="pt")
    drawing = canvas.layout()
    assert drawing.to_cdxml() == marked_cdxml(source)
    assert svg(drawing) == svg(source)
    return canvas


def checked_pair(canvas):
    fresh = canvas.rebuild()
    current = canvas.layout()
    expected = svg(fresh)
    assert svg(current) == expected
    assert svg(canvas.rebuild()) == expected
    for drawing in (current, fresh):
        native = drawing.to_document()
        assert not native.validate().errors
        assert svg(native) == expected
        native.clear_geometry_cache()
        assert svg(native) == expected
        assert svg(Canvas.from_string(drawing.to_cdxml(), unit="pt").layout()) == expected
    return current, fresh
