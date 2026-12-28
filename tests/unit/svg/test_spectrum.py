"""Compare numeric spectrum traces with the plotted coordinates of the SDK probe."""

from __future__ import annotations

import pytest
from lxml import etree
from tests.paths import ROOT
from tests.unit.svg.support import NS, by_id

from cdxml_om import CDXMLDocument, Spectrum
from cdxml_om.svg import SVGRenderError, render_page

_PROBE = ROOT / "examples/render_samples/probe_spectrum_sdk_required_fields.cdxml"


def _plot(doc: CDXMLDocument) -> etree.Element:
    return by_id(etree.fromstring(doc.to_svg(strict=True).encode()), 3)


def test_sdk_four_samples_not_two_xy_pairs() -> None:
    doc = CDXMLDocument.from_file(_PROBE)
    before = doc.to_string()
    result = render_page(doc.pages[0], strict=True, raster_size=(3201, 939))
    svg = etree.fromstring(result.svg.encode())
    assert svg.get("viewBox") == "117.96 204.36 384.12 112.68"
    assert by_id(svg, 2)[0][0].text == "Spectrum lexical payload differential"
    plot = by_id(svg, 3)
    box = plot.find(NS + "rect")
    assert box.get("stroke-linejoin") == "bevel"
    assert tuple(float(box.get(k)) for k in ("x", "y", "width", "height")) == pytest.approx(
        (162.56, 251, 336.44, 55.25), abs=0.01
    )
    assert list(plot.itertext()) == ["0", "1", "2", "3"]
    assert len(plot.findall(NS + "line")) == 8
    path = plot.find(NS + "path").get("d").split()
    assert path[::3] == ["M", "L", "L", "L"]
    # Endpoint coordinates from ChemDraw EPS. Leave a full bin on the right.
    assert tuple(map(float, path[1::3])) == pytest.approx(
        (162.56, 246.67, 330.78, 414.89), abs=0.01
    )
    assert tuple(map(float, path[2::3])) == pytest.approx(
        (263.56, 303.74, 253.51, 303.71), abs=0.01
    )
    assert doc.get(Spectrum, 3).data == "400 0.2 500 0.5"
    assert doc.to_string() == before


@pytest.mark.parametrize(
    ("start", "step", "ticks"),
    [
        (10, -2, ["2", "4", "6", "8"]),
        (1.5, 0.5, ["2", "3"]),
        (1024, 20, ["1040", "1060", "1080", "1100"]),
    ],
)
def test_tick_edits_keep_the_trace_and_use_the_document_pen(start, step, ticks) -> None:
    doc = CDXMLDocument.from_file(_PROBE)
    obj = doc.get(Spectrum, 3)
    original = _plot(doc).find(NS + "path")
    obj.x_low, obj.x_spacing = start, step
    obj.line_width, obj.color = 2.5, 4
    obj.y_low, obj.y_scale = -100, 2
    plot = _plot(doc)
    assert list(plot.itertext()) == ticks
    assert plot.find(NS + "text")[0].get("fill") == "#ff0000"
    assert plot.find(NS + "path").attrib == original.attrib
    assert len(plot.findall(NS + "line")) == 2 * len(ticks)


def test_sparse_signed_and_constant_traces() -> None:
    doc = CDXMLDocument.from_file(_PROBE)
    obj = doc.get(Spectrum, 3)
    obj.samples = (0, 1, 0, 0.5, 0)
    sticks = _plot(doc).find(NS + "path").get("d")
    assert sticks.startswith("M 162.5575 303.73864 L 499 303.73864 ")
    assert sticks.count("M ") == 3 and "L 229.846 253.51136" in sticks
    obj.data = "-8  -6\n0 20 -10"
    curve = _plot(doc).find(NS + "path").get("d")
    assert curve.count("M ") == 1 and curve.count(" L ") == 4
    assert curve.endswith("303.73864")
    obj.data = "5 5 5"
    assert _plot(doc).find(NS + "path").get("d").split()[2::3] == ["278.625"] * 3
    obj.x_axis_label = "time"
    assert list(_plot(doc).itertext())[-1] == "time"
    assert doc.get(Spectrum, 3).annotations[0].content


def test_narrow_plot_uses_the_wider_caption_for_the_native_crop() -> None:
    doc = CDXMLDocument.from_file(_PROBE)
    doc.get(Spectrum, 3).bounding_box = (160, 250, 310, 320)
    svg = etree.fromstring(doc.to_svg(strict=True, raster_size=(2354, 981)).encode())
    assert svg.get("viewBox") == "117.96 204.36 282.48 117.72"
    assert list(by_id(svg, 3).itertext()) == ["0", "2"]
    # The native plot box can cut through the digits. A content export
    # must include the actual baselines and the full bold caption.
    result = render_page(doc.pages[0], frame="content", strict=True)
    assert result.bounds.right >= 398.31 + 2
    texts = by_id(etree.fromstring(result.svg.encode()), 3).findall(NS + "text")
    assert result.bounds.bottom >= max(float(t.get("y")) for t in texts) + 2 - 1e-5


@pytest.mark.parametrize("payload", ["", "5", "0 X 1", "1_2 3", "NaN 1", "1 inf", "-1e308 1e308"])
def test_non_numeric_and_unrepresentable_traces_do_not_hide_page_text(payload: str) -> None:
    doc = CDXMLDocument.from_file(_PROBE)
    doc.get(Spectrum, 3).data = payload
    result = render_page(doc.pages[0])
    (issue,) = result.issues
    assert (issue.tag, issue.object_id) == ("spectrum", "3")
    assert "Spectrum lexical" in result.svg and "<path" not in result.svg
    with pytest.raises(SVGRenderError) as error:
        doc.to_svg(strict=True)
    assert error.value.issues == result.issues
