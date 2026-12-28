"""Inverse scaling must preserve an active pen across an intermediate projection."""

import pytest

from cdxml_om import CDXMLDocument


@pytest.mark.parametrize("factor", [1.2345, 0.9, 1e-11, 1e-12])
@pytest.mark.parametrize("bold", [False, True])
def test_scaled_pen_preserves_its_relative_precision_across_a_save(factor, bold):
    style = 'LineType="Bold"' if bold else ""
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><graphic id="5" GraphicType="Line" {style} '
        'BoundingBox="0 0 1024 0" LineWidth="0.65" BoldWidth="2.45"/></page></CDXML>'
    )
    doc.get(5).geometry.scale(factor, origin=(0, 0), scale_strokes=True)
    saved = CDXMLDocument.from_string(doc.to_string())
    line = saved.get(5)
    expected = (0.65, 2.45 * factor) if bold else (0.65 * factor, 2.45)
    assert (line.line_width, line.bold_width) == pytest.approx(expected, rel=1e-12, abs=0)
    line.geometry.scale(1 / factor, origin=(0, 0), scale_strokes=True)
    assert (line.line_width, line.bold_width) == (0.65, 2.45)
