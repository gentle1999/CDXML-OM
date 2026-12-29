"""Printing features exercised by the ChemDraw Samples, with no installation required."""

from __future__ import annotations

from base64 import b64decode
from math import tau

import pytest
from tests.unit.svg.support import NS, artwork, by_id, render

from cdxml_om import (
    BioShape,
    BioShapeType,
    Bond,
    BoundingBox,
    CDXMLDocument,
    ChemicalProperty,
    GEPBand,
    GraphicType,
    Node,
    OrbitalType,
)
from cdxml_om.canvas import Canvas
from cdxml_om.svg import SVGRenderError, render_page

BIO_SHAPES = (
    BioShapeType.VALUE_1_SUBSTRATE_ENZYME,
    BioShapeType.RECEPTOR,
    BioShapeType.MEMBRANE_ARC,
    BioShapeType.MEMBRANE_LINE,
    BioShapeType.MEMBRANE_ELLIPSE,
    BioShapeType.MEMBRANE_MICELLE,
    BioShapeType.HELIX_PROTEIN,
    BioShapeType.DNA,
    BioShapeType.ION_CHANNEL,
    BioShapeType.IMMUNOGLOBULIN,
    BioShapeType.G_PROTEIN_ALPHA,
    BioShapeType.G_PROTEIN_BETA,
    BioShapeType.G_PROTEIN_GAMMA,
    BioShapeType.MITOCHONDRION,
    BioShapeType.GOLGI,
    BioShapeType.ENDOPLASMIC_RETICULUM,
    BioShapeType.RIBOSOME_A,
    BioShapeType.RIBOSOME_B,
    BioShapeType.CLOUD,
)


@pytest.mark.parametrize("kind", BIO_SHAPES)
def test_each_sample_bioshape_creates_ink_and_moves_in_its_local_frame(kind):
    board = Canvas(unit="pt")
    item = board.part(
        "bio_shape",
        bio_shape_type=kind,
        xyz=(100, 80, 0),
        major_axis_end_3d=(145, 95, 0),
        minor_axis_end_3d=(90, 110, 0),
        color="#1d6872",
        membrane_element_size="6",
    )
    board.add_page(width=220, height=180, parts=[item])
    doc = board.to_document()
    source = doc.find(BioShape)[0]
    first = render_page(doc.pages[0], frame="content", strict=True)
    layer = by_id(artwork(first.svg), source.id)
    assert layer.findall(f".//{NS}path")
    assert "#1d6872" in first.svg
    source.geometry.translate(5, -6)
    after = render_page(doc.pages[0], frame="content", strict=True)
    assert after.svg != first.svg
    assert after.bounds.left == pytest.approx(first.bounds.left + 5, abs=1e-7)
    assert after.bounds.bottom == pytest.approx(first.bounds.bottom - 6, abs=1e-7)
    assert after.svg == CDXMLDocument.from_string(doc.to_string()).to_svg(
        frame="content", padding=2, strict=True
    )


def test_membrane_spacing_and_dna_pitch_have_live_geometry():
    doc = CDXMLDocument.from_string("""<CDXML><page>
    <bioshape id="2" BioShapeType="MembraneLine" xyz="50 30 0" MajorAxisEnd3D="90 30 0"
              MinorAxisEnd3D="50 30.01 0" MembraneElementSize="8"/>
    <bioshape id="3" BioShapeType="DNA" xyz="50 90 0" MajorAxisEnd3D="90 90 0"
              MinorAxisEnd3D="50 90.01 0" DNAWaveLength="25" DNAWaveHeight="12">
      <curve/><curve/>
    </bioshape></page></CDXML>""")

    def paths():
        root = artwork(doc.to_svg(strict=True))
        line = by_id(root, 2).findall(NS + "path")
        dna = by_id(root, 3).findall(f".//{NS}path")
        assert len(dna) == 2
        return line[1].get("d").count("M "), dna[0].get("d")

    count, before = paths()
    assert count == 22
    doc.get(BioShape, 2).membrane_element_size = "4"
    doc.get(BioShape, 3).dna_wave_length = "18"
    count, after = paths()
    assert count == 42 and before != after
    doc.get(BioShape, 2).membrane_element_size = "1e-300"
    with pytest.raises(SVGRenderError, match="membrane elements"):
        doc.to_svg(strict=True)


@pytest.mark.parametrize(
    "kind",
    [
        OrbitalType.LOBE,
        OrbitalType.LOBE_FILLED,
        OrbitalType.LOBE_SHADED,
        OrbitalType.OVAL,
        OrbitalType.OVAL_FILLED,
        OrbitalType.OVAL_SHADED,
        OrbitalType.S,
        OrbitalType.S_FILLED,
        OrbitalType.S_SHADED,
    ],
)
def test_orbital_direction_ink_and_shared_gradients(kind):
    c = Canvas(unit="pt")
    part = c.part(
        "graphic",
        graphic_type=GraphicType.ORBITAL,
        orbital_type=kind,
        bounding_box=(60, 40, 40, 40),
        color="#136F88",
    )
    c.add_page(width=100, height=80, parts=[part, part])
    svg = artwork(c.to_svg(strict=True))
    lobes = kind.value.startswith("lobe")
    nodes = svg.findall(f".//{NS}g/{NS}" + ("path" if lobes else "ellipse"))
    assert len(nodes) == 2
    if lobes:
        assert nodes[0].get("d").startswith("M 40 40 C ")
        assert " 60 40 " in nodes[0].get("d")
    else:
        assert nodes[0].get("cx") == "40" and nodes[0].get("rx") == "20"
    fill = nodes[0].get("fill")
    if kind == OrbitalType.LOBE_SHADED:
        (outline,) = svg.findall(f"./{NS}defs/{NS}path")
        contours = svg.findall(f".//{NS}use")
        assert len(contours) == 64
        assert all(c.get("href") == "#" + outline.get("id") for c in contours)
        assert contours[0].get("fill") == "#136f88"
        assert contours[31].get("fill") == "#ffffff"
    elif kind.value.endswith("Shaded"):
        (gradient,) = svg.findall(f".//{NS}radialGradient")
        assert fill == f"url(#{gradient.get('id')})" == nodes[1].get("fill")
    elif kind in (OrbitalType.LOBE, OrbitalType.S):
        assert fill == "#ffffff"
    else:
        assert fill == ("#136f88" if kind.value.endswith("Filled") else "none")


def test_opposite_orbital_lobes_keep_the_same_page_light():
    svg = render("""
        <graphic id="1" GraphicType="Orbital" OrbitalType="lobeShaded" BoundingBox="60 40 40 40"/>
        <graphic id="2" GraphicType="Orbital" OrbitalType="lobeShaded" BoundingBox="40 40 60 40"/>
    """)
    forward, backward = [by_id(svg, i).findall(NS + "use") for i in (1, 2)]
    assert len(forward) == len(backward) == 32
    assert forward[0].get("href") != backward[0].get("href")
    assert forward[24].get("transform") == "translate(30.5897 25.29514) scale(0.3125)"
    for a, b in zip(forward, backward, strict=True):
        assert a.get("transform") == b.get("transform")
        assert a.get("fill") == b.get("fill")


def test_newman_orbital_covers_only_the_rear_bonds_and_preserves_a_faded_interior():
    svg = render("""
        <fragment><n id="1" p="30 30"/><n id="2" p="10 30"/><n id="3" p="50 30"/>
          <b id="4" B="1" E="2" Z="1"/><b id="5" B="1" E="3" Z="3"/></fragment>
        <graphic id="6" GraphicType="Orbital" OrbitalType="s" OvalType="Circle"
          BoundingBox="30 43 30 30" Z="2"/>
        <graphic id="7" GraphicType="Orbital" OrbitalType="s" OvalType="Circle"
          BoundingBox="70 43 70 30" Z="4" FadePercent="300"/>
        <graphic id="8" GraphicType="Oval" OvalType="Circle" BoundingBox="90 43 90 30" Z="5"/>""")
    ids = [e.get("data-cdxml-id") for e in svg]
    assert ids.index("4") < ids.index("6") < ids.index("5")
    assert by_id(svg, 6)[0].get("fill") == "#ffffff"
    assert by_id(svg, 7)[0].get("fill") == "#b3b3b3"
    assert by_id(svg, 8)[0].get("fill") == "none"


def test_oval_and_rectangle_pen_selectors_keep_fill_shadow_and_dash():
    svg = render("""
    <graphic id="11" GraphicType="Oval" OvalType="Circle Filled" BoundingBox="5 5 25 25"/>
    <graphic id="12" GraphicType="Rectangle" RectangleType="Shadow Shaded"
             ShadowSize="400" LineWidth="1" BoundingBox="25 50 5 30"/>
    <graphic id="13" GraphicType="Rectangle" RectangleType="RoundEdge Dashed Bold"
             BoldWidth="2" BoundingBox="35 30 65 50"/>""")
    assert by_id(svg, 11)[0].get("fill") == "#000000"
    shadow, body = by_id(svg, 12)
    assert (shadow.get("x"), shadow.get("y")) == ("9", "34")
    assert body.get("fill").startswith("url(")
    outline = by_id(svg, 13)[0]
    assert outline.get("stroke-width") == "2"
    assert outline.get("stroke-dasharray")


@pytest.mark.parametrize(
    "selector",
    [
        'GraphicType="Rectangle" RectangleType="Filled"',
        'GraphicType="Rectangle" RectangleType="RoundEdge Filled" CornerRadius="400"',
        'GraphicType="Oval" OvalType="Circle Filled"',
        'GraphicType="Orbital" OrbitalType="sFilled"',
        'GraphicType="Orbital" OrbitalType="s" OvalType="Circle Filled"',
    ],
)
def test_solid_silhouette_has_no_extra_pen_on_screen_or_on_the_export_grid(selector):
    doc = CDXMLDocument.from_string(
        f'<CDXML LineWidth="1"><page><graphic id="2" {selector} BoundingBox="40 40 20 20" '
        'Center3D="30 30 0" MajorAxisEnd3D="40 30 0" MinorAxisEnd3D="30 40 0"/>'
        "</page></CDXML>"
    )
    before = doc.to_string()
    result = render_page(doc.pages[0], frame="content", padding=0)
    assert result.bounds == BoundingBox(20, 20, 40, 40)
    raster = doc.to_svg(frame=BoundingBox(0, 0, 72, 72), padding=0, raster_size=(300, 300))
    for source in (result.svg, raster):
        (element,) = by_id(artwork(source), 2)
        assert element.get("fill") == "#000000"
        assert element.get("stroke") == "none"
        assert element.get("stroke-width") == "0"
        if "RoundEdge" in selector:
            assert element.get("rx") == "4"
    assert doc.to_string() == before


def test_fill_and_outline_of_overlaid_graphics_remain_independent():
    # The HIV Infections sample uses a separate pen over a solid circle.
    doc = CDXMLDocument.from_string("""<CDXML LineWidth="0.6">
        <colortable><color r="1" g="0" b="0"/><color r="0" g="0" b="1"/></colortable>
        <page><graphic id="3" Z="2" GraphicType="Oval" OvalType="Circle" color="3"
           Center3D="30 30 0" MajorAxisEnd3D="36 38 0" MinorAxisEnd3D="22 36 0"/>
        <graphic id="2" Z="1" GraphicType="Oval" OvalType="Circle Filled" color="2"
           Center3D="30 30 0" MajorAxisEnd3D="36 38 0" MinorAxisEnd3D="22 36 0"/>
        </page></CDXML>""")
    frame = BoundingBox(0, 0, 72, 72)
    svg = artwork(doc.to_svg(frame=frame, padding=0, raster_size=(300, 300)))
    solid, rim = by_id(svg, 2), by_id(svg, 3)
    assert svg.index(solid) < svg.index(rim)
    assert (solid[0].get("fill"), solid[0].get("stroke")) == ("#ff0000", "none")
    assert (rim[0].get("fill"), rim[0].get("stroke")) == ("none", "#0000ff")
    assert rim[0].get("stroke-width") == "0.48"
    assert by_id(artwork(doc.to_svg()), 3)[0].get("stroke-width") == "0.6"


@pytest.mark.parametrize("kind", ["Filled", "Shaded"])
def test_oval_pens_follow_the_native_axis_and_affine_drawing_modes(kind):
    doc = CDXMLDocument.from_string(f"""<CDXML LineWidth="1"><page>
        <graphic id="2" GraphicType="Oval" OvalType="{kind}"
           Center3D="20 20 0" MajorAxisEnd3D="30 20 0" MinorAxisEnd3D="20 25 0"/>
        <graphic id="3" GraphicType="Oval" OvalType="{kind}"
           Center3D="50 20 0" MajorAxisEnd3D="50 30 0" MinorAxisEnd3D="45 20 0"/>
        <graphic id="4" GraphicType="Orbital" OrbitalType="oval{kind}"
           Center3D="20 45 0" MajorAxisEnd3D="26 53 0" MinorAxisEnd3D="16 48 0"/>
        </page></CDXML>""")
    for dots, normal, hairline in [(300, "0.96", "0.24"), (600, "0.96", "0.12")]:
        svg = artwork(
            doc.to_svg(frame=BoundingBox(0, 0, 72, 72), padding=0, raster_size=(dots, dots))
        )
        for identifier in (2, 3):
            assert by_id(svg, identifier)[-1].get("stroke-width") == normal
        oblique = by_id(svg, 4)[-1]
        assert oblique.get("stroke-width") == (hairline if kind == "Shaded" else "0")


@pytest.mark.parametrize("style", ["", 'LineWidth="0.65"', 'LineType="Dashed Bold"'])
def test_filled_curve_uses_the_silhouette_even_with_a_saved_pen(style):
    doc = CDXMLDocument.from_string(f"""<CDXML><page>
        <curve id="4" Closed="yes" CurveType="129" FillType="Solid" {style}
               CurvePoints="1 2 3 4 5 6 7 8 9 10 11 12"/>
    </page></CDXML>""")
    for size in (None, (300, 300), (600, 600)):
        svg = doc.to_svg(frame=BoundingBox(0, 0, 72, 72), padding=0, raster_size=size)
        shape = by_id(artwork(svg), 4)[0]
        assert shape.get("fill") == "#000000"
        assert shape.get("stroke-width") == "0"
        assert "stroke-dasharray" not in shape.attrib


def test_embedded_jpeg_data_is_local_and_validated_before_encoding():
    # Exercise the signature and hex transport separately from image decoding.
    payload = "FFD8FFE00004ABCDFFD9"
    svg = render(f'<embeddedobject id="2" JPEG="{payload}" BoundingBox="0 0 16 20"/>')
    image = by_id(svg, 2)[0]
    mime, encoded = image.get("href").split(",")
    assert mime == "data:image/jpeg;base64" and b64decode(encoded) == bytes.fromhex(payload)
    for raw in ("not-hex", "1234", "FFD8FFE0"):
        with pytest.raises(SVGRenderError, match="JPEG"):
            render(f'<embeddedobject id="2" JPEG="{raw}" BoundingBox="0 0 16 20"/>')


def test_native_embedded_image_snaps_opposite_corners_without_changing_its_data():
    jpeg = "FFD8FFE00004ABCDFFD9"
    doc = CDXMLDocument.from_string(f"""<CDXML><page>
        <embeddedobject id="2" JPEG="{jpeg}" BoundingBox="1.1 2.1 8.17 14.07"/>
        <embeddedobject id="3" JPEG="{jpeg}" BoundingBox="1.1 2.1 8.17 14.07"
                        RotationAngle="5898240"/>
        <embeddedobject id="4" JPEG="{jpeg}" BoundingBox="0.6 1.9 8.04 13.9"/>
        <embeddedobject id="5" JPEG="{jpeg}" BoundingBox="0.6 1.9 0.63 1.91"/>
    </page></CDXML>""")
    before = doc.to_string()

    def positions(size):
        svg = doc.to_svg(
            frame=BoundingBox(0.12, 0.7, 72.12, 72.7), padding=0, raster_size=size, strict=True
        )
        images = artwork(svg).findall(".//" + NS + "image")
        assert all(
            b64decode(im.attrib["href"].split(",")[1]) == bytes.fromhex(jpeg) for im in images
        )
        return [tuple(float(im.attrib[k]) for k in ("x", "y", "width", "height")) for im in images]

    vector = positions(None)
    assert positions((300, 300)) == [
        (1.08, 2.14, 7.2, 12.0),
        vector[1],  # A rotated box keeps its local coordinates.
        (0.6, 2.14, 7.44, 11.76),  # The first row starts just below the exact top edge.
        vector[3],  # Do not collapse an image shorter than a scanline.
    ]
    assert vector[0] == vector[1] == (1.1, 2.1, 7.07, 11.97)
    assert positions((600, 600)) == positions(None) == vector
    assert doc.to_string() == before


def test_gel_lanes_use_logarithmic_distances_and_keep_explicit_marker_text():
    doc = CDXMLDocument.from_string("""<CDXML><page>
    <gepplate id="2" BoundingBox="10 10 150 128" StartRange="1" EndRange="100" ShowBorders="yes">
     <geplane id="3"><gepband id="4" BandValue="10" Width="1310720" Height="131072">
       <marker id="5" Name="scale"><t id="6" p="65 71"><s>10 kDa</s></t></marker>
     </gepband></geplane>
     <geplane id="7"><gepband id="8" BandValue="100" Width="1310720" Height="131072"/></geplane>
    </gepplate></page></CDXML>""")
    svg = artwork(doc.to_svg(strict=True))
    assert by_id(svg, 4)[0].get("d") == "M 35 68 L 55 68 L 55 70 L 35 70 Z"
    assert by_id(svg, 8)[0].get("d").startswith("M 105 18 ")
    assert "".join(by_id(svg, 5).itertext()) == "10 kDa"
    doc.get(GEPBand, 4).band_value = "1"
    assert by_id(artwork(doc.to_svg(strict=True)), 4)[0].get("d").startswith("M 35 118 ")
    doc.get(GEPBand, 4).band_value = "-1"
    with pytest.raises(SVGRenderError, match="logarithmic"):
        doc.to_svg(strict=True)


@pytest.mark.parametrize("order,plain", [("0.5", "1"), ("1.5", "1"), ("2.5", "2")])
@pytest.mark.parametrize("display", ["", 'Display="Dash"', 'Display="Bold"', 'Display2="Solid"'])
def test_fractional_order_does_not_invent_a_dashed_track(order, plain, display):
    source = f"""<CDXML><page><fragment><n id="1" p="5 20"/><n id="2" p="55 20"/>
    <b id="3" B="1" E="2" Order="{order}" {display}/></fragment></page></CDXML>"""
    doc = CDXMLDocument.from_string(source)
    expected = CDXMLDocument.from_string(source.replace(f'Order="{order}"', f'Order="{plain}"'))
    assert doc.to_svg(strict=True) == expected.to_svg(strict=True)
    assert f'Order="{order}"' in doc.to_string()


@pytest.mark.parametrize("display", ["WedgedHashBegin", "WedgeEnd", "WedgeBegin"])
def test_aromatic_order_keeps_a_single_stereo_wedge(display):
    source = f"""<CDXML><page><fragment><n id="1" p="5 20"/><n id="2" p="55 20"/>
    <b id="3" B="1" E="2" Order="1.5" Display="{display}"/></fragment></page></CDXML>"""
    assert CDXMLDocument.from_string(source).to_svg(strict=True) == CDXMLDocument.from_string(
        source.replace('Order="1.5"', 'Order="1"')
    ).to_svg(strict=True)


@pytest.mark.parametrize("style", ["Shadow", "Shadow Bold", "RoundEdge Shadow"])
def test_unfilled_shadows_leave_underlying_objects_visible(style):
    svg = render(f"""
        <graphic id="1" Z="1" GraphicType="Oval" OvalType="Filled" BoundingBox="6 6 18 20"/>
        <graphic id="2" Z="3" GraphicType="Rectangle" RectangleType="{style}"
                 BoundingBox="4 3 26 24" CornerRadius="300" LineWidth="1" ShadowSize="400"/>
    """)
    shadow, front = by_id(svg, 2)
    assert front.get("fill") == "none"
    clip = svg.find(f".//{NS}clipPath")
    assert shadow.get("clip-path") == f"url(#{clip.get('id')})"
    assert clip[0].get("clip-rule") == "evenodd"
    assert clip[0].get("d").count("M ") == 2
    assert ("A " in clip[0].get("d")) == style.startswith("RoundEdge")


def test_shadow_uses_the_rectangle_color_before_fading_the_front():
    doc = CDXMLDocument.from_string("""<CDXML>
       <colortable><color r="1" g="0" b="0"/></colortable>
       <page><graphic id="3" GraphicType="Rectangle" RectangleType="RoundEdge Shadow"
          color="2" FadePercent="300" BoundingBox="10 10 40 40"/></page></CDXML>""")
    shadow, front = by_id(artwork(doc.to_svg(strict=True)), 3)
    assert shadow.get("fill") == front.get("stroke") == "#ff0000"
    assert shadow.get("opacity") == "0.25"
    assert front.get("fill") != shadow.get("fill")


@pytest.mark.parametrize(
    "attrs,offset",
    [
        ('BoundingBox="12 18 48 42"', (-4, -4)),
        ('BoundingBox="12 42 48 18"', (-4, 4)),
        ('BoundingBox="48 18 12 42"', (4, -4)),
        ('BoundingBox="48 42 12 18"', (4, 4)),
        ('Center3D="30 30 0" MajorAxisEnd3D="12 30 0" MinorAxisEnd3D="30 42 0"', (-4, 4)),
        ('Center3D="30 30 0" MajorAxisEnd3D="30 48 0" MinorAxisEnd3D="42 30 0"', (4, -4)),
    ],
)
def test_shadow_follows_directed_handles_in_the_local_frame(attrs, offset):
    doc = CDXMLDocument.from_string(
        f'<CDXML><page><graphic id="2" GraphicType="Rectangle" RectangleType="RoundEdge Shadow" '
        f'LineWidth="1" ShadowSize="400" {attrs}/></page></CDXML>'
    )
    result = render_page(doc.pages[0], frame="content", padding=0)
    item = by_id(artwork(result.svg), 2)
    shadow, body = item
    assert tuple(float(shadow.get(d)) - float(body.get(d)) for d in ("x", "y")) == offset
    if item.get("transform"):
        assert item.get("transform").startswith("rotate(90")
        assert result.bounds == BoundingBox(17.5, 11.5, 46, 52)
    else:
        assert result.bounds.left == (8 if offset[0] < 0 else 11.5)
        assert result.bounds.bottom == (46 if offset[1] > 0 else 42.5)


def test_explicit_fade_covers_rectangle_shading_but_preserves_oval_shading():
    svg = render("""
        <graphic id="1" GraphicType="Rectangle" RectangleType="Shadow Shaded"
          FadePercent="300" BoundingBox="40 40 10 10"/>
        <graphic id="2" GraphicType="Rectangle" RectangleType="Shaded"
          FadePercent="1000" BoundingBox="80 40 50 10"/>
        <graphic id="3" GraphicType="Oval" OvalType="Shaded"
          FadePercent="300" BoundingBox="120 40 90 10"/>""")
    assert by_id(svg, 1)[1].get("fill") == "#b3b3b3"
    assert by_id(svg, 2)[0].get("fill").startswith("url(")
    assert by_id(svg, 3)[0].get("fill").startswith("url(")


def test_fade_truncates_the_amount_of_ink_removed_from_white():
    # GPCR Pathway, including its independent paper and foreground colours.
    doc = CDXMLDocument.from_string("""<CDXML bgcolor="2"><colortable>
        <color r="0.8275" g="0.8941" b="0.8627"/>
        <color r="0.9137" g="0.8706" b="0.7804"/></colortable>
        <page><graphic id="2" GraphicType="Rectangle" RectangleType="Shadow"
            color="3" FadePercent="300" BoundingBox="52 42 2 2"/></page></CDXML>""")
    svg = artwork(doc.to_svg(source_color_space="mac-generic-rgb"))
    shadow, face = by_id(svg, 2)
    assert shadow.get("fill") == face.get("stroke") == "#ede4d1"
    assert face.get("fill") == "#faf8f2"


def test_shaded_panels_keep_their_own_rounded_corners_through_all_insets():
    svg = render("""
        <graphic id="1" GraphicType="Rectangle" RectangleType="RoundEdge Shaded"
           CornerRadius="400" LineWidth="1" BoundingBox="60 40 20 20"/>
        <graphic id="2" GraphicType="Rectangle" RectangleType="RoundEdge Shaded"
           CornerRadius="400" LineWidth="1" BoundingBox="80 100 60 60"/>
        <graphic id="3" GraphicType="Rectangle" RectangleType="RoundEdge Shaded"
           CornerRadius="400" LineWidth="1" BoundingBox="160 40 120 20"/>""")
    fills = [by_id(svg, i)[0].get("fill") for i in (1, 2, 3)]
    assert fills[0] == fills[2] != fills[1]
    wide, tall = svg.findall(f".//{NS}pattern")
    assert len(wide) == len(tall) == 32
    assert wide[16].get("width") == wide[16].get("height") == "0.54167"
    assert wide[16].get("rx") == tall[16].get("ry") == "0.05417"
    assert wide[16].get("ry") == tall[16].get("rx") == "0.10833"
    assert wide[17].get("fill") == "#c7c7c7"
    assert wide[-1].get("fill") == "#ffffff"


def test_oval_highlight_uses_the_page_diagonal_and_native_byte_bands():
    svg = render("""
        <graphic id="1" GraphicType="Oval" OvalType="Shaded" BoundingBox="80 40 120 60"/>
        <graphic id="2" GraphicType="Oval" OvalType="Shaded" Center3D="75 70 0"
           MajorAxisEnd3D="81 78 0" MinorAxisEnd3D="71 73 0"/>""")
    flat, oblique = svg.findall(f".//{NS}radialGradient")
    assert flat.get("fx") == flat.get("fy") == "0.21429"
    assert (oblique.get("fx"), oblique.get("fy")) == ("0.12439", "0.54324")
    assert flat[28].get("stop-color") == flat[29].get("stop-color") == "#c6c6c6"
    assert oblique[28].get("stop-color") == oblique[29].get("stop-color") == "#c7c7c7"
    for gradient in (flat, oblique):
        assert gradient[-1].get("stop-color") == "#000000"
        offsets = [float(v.get("offset")) for v in gradient]
        assert offsets == sorted(offsets)


def test_concave_highlight_follows_the_body_past_a_narrow_tip():
    # Two ray intersections at the tip, then two more across the base.
    # A deep notch facing away from the light must not move it to the far side.
    def light(points):
        triples = " ".join(f"{x} {y} " * 3 for x, y in points)
        svg = render(f'<curve id="4" CurveType="257" Closed="yes" CurvePoints="{triples}"/>')
        contours = by_id(svg, 4).findall(f".//{NS}use")
        assert len(contours) == 32
        # The 24th inset has travelled 11/16 of the way to the focus.
        return contours[24].get("transform")

    shape = [(0, 0), (8, 0), (8, 40), (80, 40), (80, 0), (100, 0), (100, 100), (0, 100)]
    assert light(shape) == light(reversed(shape)) == "translate(20.625 20.625) scale(0.3125)"
    assert light([(0, 0), (100, 0), (100, 100), (0, 100)]) == (
        "translate(8.59375 8.59375) scale(0.3125)"
    )
    assert light([(0, 70), (70, 70), (70, 0), (100, 0), (100, 100), (0, 100)]) == (
        "translate(25.4375 25.4375) scale(0.3125)"
    )


def test_highlights_follow_atoms_and_bonds_without_replacing_the_foreground():
    doc = CDXMLDocument.from_string("""<CDXML BoldWidth="2">
      <colortable><color r="1" g="0" b="0"/><color r="0" g="1" b="0"/></colortable>
      <page><fragment><n id="2" p="10 20" highlightColor="2"/>
      <n id="3" p="45 20"/><b id="4" B="2" E="3" highlightColor="3"/>
      </fragment></page></CDXML>""")
    page = doc.pages[0]
    result = render_page(page, strict=True, frame="content", padding=0)
    svg = artwork(result.svg)
    atom, bond, line = svg
    assert atom.get("data-cdxml-role") == bond.get("data-cdxml-role") == "highlight"
    assert atom[0].get("fill") == "#ff0000" and atom[0].get("cx") == "10"
    assert bond[0].get("stroke") == "#00ff00" and bond[0].get("stroke-linecap") == "round"
    assert line[0].get("stroke") == "#000000"
    assert result.bounds.left == 6 and result.bounds.right == 49
    fragment = page.fragments[0]
    fragment.geometry.translate(6, -4)
    moved = artwork(doc.to_svg(strict=True))
    assert moved[0][0].get("cx") == moved[1][0].get("x1") == "16"
    assert moved[0][0].get("cy") == moved[1][0].get("y1") == "16"
    fragment.nodes[0].highlight_color = None
    fragment.bonds[0].highlight_color = None
    assert "highlight" not in doc.to_svg(strict=True)


@pytest.mark.parametrize("end, expected", [(30, "L 15 14 L 70 14"), (70, "L 15 50.4 L 70 50.4")])
def test_sequence_bridge_avoids_the_residue_row(end, expected):
    data = f"""<fragment>
      <n id="1" p="15 30"><t p="15 34" BoundingBox="10 25 20 35"><s>C</s></t></n>
      <n id="2" p="70 {end}"><t p="70 {end + 4}" BoundingBox="65 {end - 5} 75 {end + 5}">
       <s>C</s></t></n>
      <b id="3" B="1" E="2" Connectivity="Bridged" HashSpacing="15"/></fragment>"""
    svg = render(data, root='MarginWidth="1"')
    path = by_id(svg, 3)[0]
    assert path.tag == NS + "path" and expected in path.get("d")
    if end == 30:
        raised = render(
            data.replace('HashSpacing="15"', 'HashSpacing="20"'), root='MarginWidth="1"'
        )
        assert "L 15 9 L 70 9" in by_id(raised, 3)[0].get("d")


def test_rotated_nickname_clears_the_letter_and_not_its_page_aligned_corners():
    # M in Nucleophilic Substitution Sn2. The bond is nearly horizontal
    # in the letter's local frame, although it lies at 54° on the page.
    doc = CDXMLDocument.from_string("""<CDXML MarginWidth="1.6">
      <fonttable><font id="1" name="Arial"/></fonttable><page><fragment>
      <n id="1" p="207.5 193.94"/><n id="2" p="199.04 182.29" NodeType="GenericNickname"
        GenericNickname="M"><t id="3" p="193.43 181.2" BoundingBox="193.43 176.3 205.09 187.96"
        RotationAngle="3538944" LabelAlignment="Right" LabelJustification="Left">
        <s font="1" size="10" face="96">M</s></t></n>
      <b id="4" B="1" E="2" LineWidth="1.15"/></fragment></page></CDXML>""")
    for pixels in (None, (1500, 900)):
        source = doc.to_svg(frame=BoundingBox(0, 0, 360, 216), padding=0, raster_size=pixels)
        svg = artwork(source)
        assert by_id(svg, 3).get("transform") == "rotate(54 193.43 181.2)"
        bond = by_id(svg, 4)[0]
        end = float(bond.get("x2")), float(bond.get("y2"))
        assert end == pytest.approx((201.978, 186.335), abs=0.02)


def test_centered_residue_clears_the_kerned_advance_at_the_cyclic_return():
    doc = CDXMLDocument.from_string("""<CDXML MarginWidth="2" LineWidth="1" BondLength="30">
      <fonttable><font id="1" name="Arial"/></fonttable><page>
      <fragment SequenceType="Biopolymer"><n id="1" p="192.53 150.75"/>
      <n id="2" p="291.13 150.75" NodeType="GenericNickname" GenericNickname="PAThr">
        <t id="3" p="291.13 154.65" BoundingBox="276.95 146.31 305.31 154.65"
          LabelAlignment="Center" Justification="Center" LabelJustification="Center">
          <s font="1" size="10">PAThr</s></t></n>
      <b id="4" B="1" E="2" Connectivity="Cyclic"/></fragment></page></CDXML>""")
    before = doc.to_string()
    for pixels in (None, (1500, 900)):
        source = doc.to_svg(frame=BoundingBox(0, 0, 360, 216), padding=0, raster_size=pixels)
        svg = artwork(source)
        assert by_id(svg, 3)[0].get("font-kerning") == "normal"
        turn, tip = by_id(svg, 4)[0].get("d").split(" L ")[-2:]
        assert float(turn.split()[0]) == pytest.approx(336.6945, abs=0.05)
        assert float(tip.split()[0]) == pytest.approx(306.6945, abs=0.05)
    assert doc.to_string() == before


def test_cyclic_return_moves_with_a_remote_branch_and_short_closures_stay_direct():
    doc = CDXMLDocument.from_string("""<CDXML BondLength="20" LineWidth="1"><page>
        <fragment SequenceType="Biopolymer">
          <n id="1" p="20 30"/><n id="2" p="73 30"/><n id="3" p="45 51"/>
          <b id="4" B="2" E="1" Connectivity="Cyclic"/>
        </fragment></page></CDXML>""")

    def route():
        return by_id(artwork(doc.to_svg(strict=True)), 4)[0]

    assert route().get("d") == "M 18.4 30 L 0 30 L 0 56 L 93 56 L 93 30 L 74.6 30"
    fragment = doc.pages[0].fragments[0]
    fragment.nodes[2].geometry.position = (92, 66)
    # The branch sets the lower clearance, but is not part of either terminal residue.
    assert "L 0 71 L 93 71" in route().get("d")
    fragment.nodes[1].geometry.position = (40, 30)
    assert route().tag == NS + "line"


def test_expanded_sequence_turn_uses_the_linked_terminal_residue_and_its_bond_width():
    doc = CDXMLDocument.from_string("""<CDXML BondLength="20" LineWidth="1" MarginWidth="2">
      <page><fragment SequenceType="Biopolymer">
        <n id="1" p="20 30"/><n id="2" p="73 30"/><n id="3" p="99 51"/>
        <n id="5" p="99 40"/><n id="6" p="130 50"/>
        <b id="4" B="2" E="1" Connectivity="Cyclic"/><b id="7" B="5" E="3"/>
      </fragment><t id="8" p="68 96"><s>Ala</s></t>
      <chemicalproperty id="9" ChemicalPropertyType="0" ChemicalPropertyIsActive="yes"
        Name="Residue" BasisObjects="2 3 5 7" ChemicalPropertyDisplayID="8"/>
      </page></CDXML>""")

    def check(turn, rail):
        route = by_id(artwork(doc.to_svg(strict=True)), 4)[0].get("d")
        assert f"L 0 {rail} L {turn} {rail} L {turn} 30 L 75 30" in route
        assert doc.get(Bond, 4).geometry.bounds.right == turn + 0.5

    check(119.5, 56)
    residue = doc.get(ChemicalProperty, 9)
    residue.chemical_property_is_active = False
    check(93, 56)
    residue.chemical_property_is_active = True
    residue.name = "Mass"
    check(93, 56)
    residue.name = "Residue"
    residue.basis_objects = [doc.get(Node, 2), doc.get(Node, 6)]
    check(150, 56)
    doc.get(Node, 6).geometry.position = (144, 56)
    check(164, 61)


@pytest.mark.parametrize("starts", ["2 3", "2 4"])
@pytest.mark.parametrize("flag", ["", 'NeedsClean="yes"', 'NeedsClean="no"'])
def test_upper_label_accepts_both_saved_separator_conventions(starts, flag):
    svg = render(f"""<fragment><n id="7" p="30 30" Element="7" NumHydrogens="1" {flag}>
      <t p="26.4 25.56" LabelJustification="Left" LabelAlignment="Above"
         LineStarts="{starts}" BoundingBox="26.4 17.22 33.62 33.90">
        <s size="10" face="96">NH</s></t></n></fragment>""")
    rows = by_id(svg, 7).findall(f".//{NS}text")
    assert [(row.get("y"), "".join(row.itertext())) for row in rows] == [
        ("25.56", "H"),
        ("33.9", "N"),
    ]


def test_short_straight_leader_preserves_head_proportions_without_overrunning_tail():
    svg = render("""<arrow id="2" ArrowheadHead="Full" ArrowheadType="Solid"
        HeadSize="2250" Head3D="15 7 0" Tail3D="0 7 0" LineWidth="1"/>""")
    shaft, tip = by_id(svg, 2)
    assert shaft.get("x1") == "0"
    assert tip.get("d").startswith("M 5 4.5 L 15 7 L 5 9.5 ")


def test_saved_caption_pitch_counts_blank_lines_inside_the_text_panel():
    svg = render("""<t id="2" p="8 19" BoundingBox="8 10 100 46" LineHeight="auto">
       <s size="10">One&#13;&#13;Three</s></t>""")
    lines = by_id(svg, 2)
    assert [(line.get("y"), "".join(line.itertext())) for line in lines] == [
        ("19", "One"),
        ("43", "Three"),
    ]


def test_mac_pen_bytes_are_independent_of_glyph_colours_and_default_svg_exports():
    doc = CDXMLDocument.from_string("""<CDXML color="2" bgcolor="3"><colortable>
        <color r="0.9647" g="0.9608" b="0.8275"/><color r="0.749" g="0.749" b="0.749"/>
        </colortable><page>
        <graphic id="2" GraphicType="Rectangle" RectangleType="Filled" BoundingBox="15 15 5 5"/>
        <graphic id="3" GraphicType="Rectangle" color="3" BoundingBox="33 15 22 5"/>
        <t id="4" p="8 24"><s color="3">ABC</s></t></page></CDXML>""")
    before = doc.to_svg()
    assert by_id(artwork(before), 2)[0].get("fill") == "#f6f5d3"
    svg = artwork(doc.to_svg(source_color_space="mac-generic-rgb"))
    assert by_id(svg, 2)[0].get("fill") == "#f7f6db"
    assert by_id(svg, 3)[0].get("stroke") == svg[0].get("fill") == "#cacaca"
    assert by_id(svg, 4).find(f".//{NS}tspan").get("fill") == "#cbcbcb"
    assert doc.to_svg() == before


def test_mac_export_colors_are_optional_and_apply_after_shading_without_changing_the_file(tmp_path):
    doc = CDXMLDocument.from_string("""<CDXML bgcolor="2"><colortable>
        <color r="1" g="0" b="0"/><color r="0" g="0" b="1"/></colortable>
        <page BoundingBox="0 0 120 60">
        <graphic id="2" GraphicType="Rectangle" RectangleType="Shaded"
            BoundingBox="1 1 116 56" color="3"/>
        <graphic id="3" GraphicType="Oval" OvalType="Shaded"
            BoundingBox="5 5 46 46" color="3"/>
        <t id="4" p="8 49" color="3"><s color="3">Blue</s></t></page></CDXML>""")
    before = doc.to_string()
    default = artwork(doc.to_svg())
    assert default[0].get("fill") == "#ff0000"
    assert by_id(default, 2)[0].get("stroke") == "#0000ff"
    result = render_page(
        doc.pages[0], source_color_space="mac-generic-rgb", transparent_background=True
    )
    svg = artwork(result.svg)
    assert svg.find(NS + "rect") is None
    assert svg.find(f".//{NS}pattern/{NS}rect").get("fill") == "#0433ff"
    assert svg.find(f".//{NS}radialGradient/{NS}stop").get("stop-color") == "#ff2600"
    assert by_id(svg, 2)[0].get("stroke") == "#0433ff"
    assert by_id(svg, 4).find(f".//{NS}tspan").get("fill") == "#0433ff"
    assert doc.to_string() == before
    with pytest.raises(ValueError, match="source_color_space"):
        doc.to_svg(source_color_space="invalid")
    canvas = Canvas.from_document(doc)
    for drawing in (canvas, canvas.rebuild()):
        path = tmp_path / "color.svg"
        drawing.save(path, source_color_space="mac-generic-rgb", transparent_background=True)
        assert path.read_text() == drawing.to_svg(
            source_color_space="mac-generic-rgb", transparent_background=True
        )
        assert "#0433ff" in path.read_text()


def test_bold_pen_does_not_rescale_the_arrowhead():
    svg = render("""<arrow id="2" Tail3D="10 20 0" Head3D="80 20 0"
        LineType="Bold" BoldWidth="4" LineWidth="1" ArrowheadHead="Full"
        HeadSize="1200" ArrowheadCenterSize="1200"/>""")
    shaft, head = by_id(svg, 2)
    assert shaft.get("stroke-width") == "4" and shaft.get("x2") == "68"
    assert head.get("d").startswith("M 68 17 L 80 20 L 68 23")


@pytest.mark.parametrize("angle", [0, 60, -60, 270])
def test_hollow_shaft_forms_a_single_faded_outline_even_on_an_arc(angle):
    svg = render(f"""<arrow id="2" Tail3D="10 20 0" Head3D="80 20 0"
        AngularSize="{angle}" ArrowheadType="Hollow" ArrowheadHead="Full"
        ArrowheadTail="None" LineWidth="1" ArrowShaftSpacing="600" HeadSize="1200"
        ArrowheadCenterSize="1200" ArrowheadWidth="150" FadePercent="300"/>""")
    (path,) = by_id(svg, 2)
    assert path.get("fill") == "#b3b3b3"
    assert path.get("d").endswith(" Z") and "L 80 20 " in path.get("d")
    if not angle:
        assert path.get("d") == "M 10 17 L 68 17 L 68 8 L 80 20 L 68 32 L 68 23 L 10 23 Z"
    else:
        assert path.get("d").count("L ") > abs(angle) / 2


def test_polymer_bead_is_a_shaded_attachment_with_a_live_label_size():
    svg = render(
        """<fragment><n id="2" p="4 10" NodeType="ExternalConnectionPoint"
        ExternalConnectionType="PolymerBead"/><n id="3" p="28 10"/>
        <b id="4" B="2" E="3"/></fragment>""",
        root='LabelSize="12" LineWidth="0.6" BoldWidth="3"',
    )
    bead = by_id(svg, 2)[0]
    assert bead.tag == NS + "circle" and bead.get("r") == "10.2"
    assert bead.get("stroke-width") == "0.6"
    assert by_id(svg, 4)[0].get("x1") == "13.9"
    assert bead.get("fill").startswith("url(#shade-")


def test_membrane_spacing_and_overlapping_half_turns_in_the_export():
    svg = render("""<bioshape id="2" BioShapeType="MembraneLine" xyz="50 25 0"
            MajorAxisEnd3D="89 25 0" MinorAxisEnd3D="50 26 0" MembraneElementSize="10"/>
        <bioshape id="3" BioShapeType="DNA" xyz="50 90 0"
            MajorAxisEnd3D="90 90 0" MinorAxisEnd3D="50 90.01 0" DNAWaveLength="25"
            DNAWaveHeight="12" DNAWaveWidth="3" DNAWaveOffset="4" FadePercent="300"/>""")
    tails, beads = by_id(svg, 2)
    assert tails.get("stroke-width") == beads.get("stroke-width")
    assert beads.get("d").count("M ") == 16
    assert beads.get("d").startswith("M 16 16 ")
    rear, front = by_id(svg, 3)
    assert rear.get("fill") == "#b3b3b3" and front.get("fill") == "#ffffff"
    assert rear.get("d").count("M ") == front.get("d").count("M ") == 6
    assert rear.get("d").startswith("M 10 90 C 16.25 90 16.25 78 22.5 78 L 25.5 78")
    assert front.get("d").startswith("M 14 78 C 20.25 78 20.25 90 26.5 90 L 29.5 90")


def test_mass_scale_has_wells_rounded_bands_and_intermediate_tick_labels():
    svg = render("""<gepplate id="2" StartRange="5" EndRange="300" ShowBorders="yes"
      ShowScale="yes" UnitID="2" BoundingBox="0 0 200 300">
      <geplane><gepband id="3" BandValue="100" CurveType="128"
        Width="1310720" Height="131072"/></geplane>
      <geplane><gepband id="4" BandValue="300" Width="1310720" Height="131072"/></geplane>
    </gepplate>""")
    gel = by_id(svg, 2)
    assert list(gel.itertext()) == ["Mass(kDa)", "10", "32", "100"]
    assert "L 45 7.5 L 75 7.5" in gel[0].get("d")
    assert "L 125 7.5 L 155 7.5" in gel[0].get("d")
    band = by_id(svg, 3)[0]
    assert band.get("d").count("C ") == 4 and band.get("stroke") == band.get("fill")
    assert by_id(svg, 4)[0].get("d") == "M 130 6.5 L 150 6.5 L 150 8.5 L 130 8.5 Z"


def test_caption_with_blank_paragraphs_uses_the_mac_font_pitch_when_the_frame_has_extra_leading():
    svg = render("""<t p="8 19" BoundingBox="8 10 100 68.75" LineHeight="auto" id="2">
        <s size="10" face="1">Title&#13;&#13;</s><s size="10">Body&#13;&#13;Last</s>
    </t>""")
    assert [float(line.get("y")) for line in by_id(svg, 2)] == pytest.approx(
        [19 + n * 10 * 2355 / 2048 for n in (0, 2, 4)]
    )


@pytest.mark.parametrize(
    "root,local,show",
    [
        ("no", "", False),
        ("yes", "", True),
        ("no", 'ShowSequenceTermini="yes"', True),
        ("yes", 'ShowSequenceTermini="no"', False),
    ],
)
def test_hidden_terminus_suppresses_its_saved_text_and_bond_only(root, local, show):
    doc = CDXMLDocument.from_string(f"""<CDXML ShowSequenceTermini="{root}">
      <page><fragment SequenceType="Biopolymer">
        <n id="1" p="10 20" Element="1" ExternalConnectionType="Terminus" {local}>
          <t p="6 24"><s>H</s></t></n>
        <n id="2" p="42 20" ShowSequenceTermini="no" ExternalConnectionType="Peptide">
          <t p="38 24"><s>G</s></t></n>
        <n id="3" p="74 20" Element="8" NumHydrogens="1"
           ExternalConnectionType="Terminus" ShowSequenceTermini="yes"/>
        <b id="4" B="1" E="2" Connectivity="Staggered"/><b id="5" B="2" E="3"/>
      </fragment></page></CDXML>""")
    original = doc.to_string()

    def ids():
        return {g.get("data-cdxml-id") for g in artwork(doc.to_svg(strict=True))}

    assert ids() == ({"1", "2", "3", "4", "5"} if show else {"2", "3", "5"})
    assert doc.to_string() == original
    doc.pages[0].fragments[0].nodes[0].show_sequence_termini = not show
    assert ("4" in ids()) is not show
    doc.pages[0].fragments[0].nodes[0].show_sequence_termini = None
    doc.root.show_sequence_termini = False
    assert ids() == {"2", "3", "5"}
    doc.root.show_sequence_termini = True
    assert ids() == {"1", "2", "3", "4", "5"}


def test_biopolymer_block_numbers_print_once_per_fragment_and_leave_manual_tags_alone():
    def residue(k: int, y: int, value: str = "10", mode: str = "offset") -> str:
        return f"""<n id="{k}" p="30 {y}" NodeType="Fragment" ExternalConnectionType="Peptide"
                ShowResidueID="yes" ResidueID="10">
            <t p="26 {y + 4}"><s>G</s></t>
            <objecttag Name="residueID" PositioningType="{mode}" PositioningOffset="0 -9.38">
              <t id="{k + 10}" p="30 {y - 9.38}"><s size="10">{value}</s></t>
            </objecttag></n>"""

    doc = CDXMLDocument.from_string(f"""<CDXML><page>
        <fragment SequenceType="Biopolymer" NumberResidueBlocks="yes">
          {residue(1, 20)}{residue(2, 45)}{residue(3, 70, "note")}{residue(4, 95, mode="absolute")}
        </fragment>
        <fragment SequenceType="Biopolymer" NumberResidueBlocks="yes">{residue(5, 120)}</fragment>
        </page></CDXML>""")

    def numbers():
        root = artwork(doc.to_svg(strict=True))
        return {
            int(tag.get("data-cdxml-id")): float(tag[0].get("y"))
            for tag in root.findall(".//" + NS + "g[@data-cdxml-tag='t'][@data-cdxml-id]")
        }

    original = doc.to_string()
    assert numbers() == pytest.approx({11: 7.5, 13: 60.62, 14: 85.62, 15: 107.5})
    assert doc.to_string() == original
    first = doc.get(Node, 1).object_tags[0]
    first.visible = False
    assert numbers() == pytest.approx({12: 32.5, 13: 60.62, 14: 85.62, 15: 107.5})
    first.visible = True
    doc.pages[0].fragments[0].number_residue_blocks = False
    assert numbers() == pytest.approx({11: 10.62, 12: 35.62, 13: 60.62, 14: 85.62, 15: 107.5})


@pytest.mark.parametrize("pipe", [0, 2])
def test_helical_receptor_has_front_and_rear_tubes_and_one_extended_loop(pipe):
    svg = render(
        f'<bioshape id="2" BioShapeType="HelixProtein" xyz="100 100 0" '
        'MajorAxisEnd3D="153 100 0" MinorAxisEnd3D="100 101 0" FadePercent="300" '
        'CylinderWidth="10" CylinderHeight="50" CylinderDistance="5" '
        f'PipeWidth="{pipe}" HelixProteinExtra="6"/>'
    )
    parts = by_id(svg, 2)
    assert len(parts) == 4 + 7 + 4
    assert all(p.get("d").count("M ") == 2 for p in parts[4:11])
    assert all(p.get("d").count("M ") == 1 for p in [*parts[:4], *parts[11:]])
    if pipe:
        assert parts[0].get("fill") == "#b3b3b3"
        assert "59.5 136.5" in parts[0].get("d")
        assert "89.5 142.5" in parts[1].get("d")
        assert parts[0].get("d").count("C ") == 6
        assert "L 79.5 54.5 L 79.5 56.5" in parts[11].get("d")
    else:
        assert parts[0].get("fill") == "none" and parts[0].get("d").count("C ") == 2
        assert parts[11].get("d").startswith("M 52 76 L 52 64 C ")


def test_cyclic_return_clears_the_real_crossing_instead_of_a_chord_across_residues():
    svg = render(
        '<fragment SequenceType="Biopolymer"><n id="1" p="20 30"/><n id="2" p="73 30"/>'
        '<n id="3" p="45 51"/><b id="4" B="2" E="1" Connectivity="Cyclic" '
        'Z="2" CrossingBonds="7"/></fragment><fragment>'
        '<n id="5" p="60 5"/><n id="6" p="60 73"/>'
        '<b id="7" B="5" E="6" Z="1" CrossingBonds="4"/></fragment>',
        root='BondLength="20" LineWidth="1"',
    )
    assert "L 93 56" in by_id(svg, 4)[0].get("d")
    crossing = by_id(svg, 7)[0].get("d")
    assert crossing.count("M ") == 2 and "53.9" in crossing and "58.1" in crossing


@pytest.mark.parametrize("width", ["0.4", "1.8"])
def test_lone_pair_radius_uses_handle_distance_and_not_the_pen(width):
    svg = render(
        '<graphic id="2" GraphicType="Symbol" SymbolType="LonePair" BoundingBox="3 5 3 9.5"/>'
        '<graphic id="3" GraphicType="Symbol" SymbolType="Electron" BoundingBox="4 8 13 8"/>',
        root=f'LineWidth="{width}"',
    )
    assert [(p.get("cx"), p.get("cy"), p.get("r")) for p in by_id(svg, 2)] == [
        ("3", "5", "1"),
        ("3", "9.5", "1"),
    ]
    assert by_id(svg, 3)[0].get("r") == "1"


def test_tinted_open_curve_closes_only_the_fill_and_a_solid_pen_leaves_no_fringe():
    points = "35 40 35 60 35 60 60 20 60 20 60 20 85 60 85 60 85 40"
    svg = render(
        f'<curve id="2" FadePercent="300" CurvePoints="{points}"/>'
        f'<curve id="3" CurveType="132" LineType="Bold" CurvePoints="{points}"/>'
    )
    tint = by_id(svg, 2)[0]
    assert tint.get("fill") == "#b3b3b3" and not tint.get("d").endswith("Z")
    solid = by_id(svg, 3)[0]
    assert solid.get("fill") == "#000000" and solid.get("stroke-width") == "0"


def test_shaded_cloud_keeps_its_paper_highlight_and_scales_the_actual_outline():
    svg = render(
        '<bioshape id="2" xyz="40 40 0" color="1" FillType="Shaded" BioShapeType="Cloud" '
        'MajorAxisEnd3D="70 40 0" MinorAxisEnd3D="40 60 0" FadePercent="1000"/>',
        root='bgcolor="2"',
        resources='<colortable><color r="0.75" g="0.75" b="0.75"/></colortable>',
    )
    shape = by_id(svg, 2)
    tones = shape.find(NS + "g")
    curves = tones.findall(NS + "use")
    assert len(curves) == 32 and curves[0].get("fill") == "#ffffff"
    assert curves[-1].get("fill") == "#bfbfbf"
    assert "scale(0.54167)" in curves[16].get("transform")
    outline = svg.find(f"./{NS}defs/{NS}path")
    assert outline.get("d").count("C ") == 14
    clip = svg.find(f"./{NS}defs/{NS}clipPath")
    assert tones.get("clip-path") == f"url(#{clip.get('id')})"
    assert clip[0].get("d") == outline.get("d")
    assert all(c.get("href") == f"#{outline.get('id')}" for c in curves)


def test_solid_membrane_has_no_rim_and_tails_end_before_the_midline():
    svg = render(
        '<bioshape id="2" BioShapeType="MembraneLine" xyz="50 30 0" MajorAxisEnd3D="90 30 0" '
        'MinorAxisEnd3D="50 25 0" MembraneElementSize="10" FillType="Solid" FadePercent="300"/>'
    )
    tails, heads = by_id(svg, 2)
    assert heads.get("fill") == "#000000" and heads.get("stroke-width") == "0"
    assert heads.get("d").startswith("M 15 15 ")
    assert "L 11.25 24.5" in tails.get("d") and "L 11.25 25.5" in tails.get("d")
    assert float(tails.get("stroke-width")) > 0


def test_micelle_uses_one_wavy_tail_for_every_head():
    svg = render(
        '<bioshape id="2" BioShapeType="MembraneMicelle" xyz="97 174 0" '
        'MajorAxisEnd3D="137 174 0" MinorAxisEnd3D="97 174.1 0" MembraneElementSize="10"/>'
    )
    tails, heads = by_id(svg, 2)
    assert tails.get("d").count("M ") == heads.get("d").count("M ") == 30
    assert tails.get("d").count("C ") >= 30 * 6
    assert heads.get("fill") != "none" and tails.get("fill") == "none"


@pytest.mark.parametrize(
    "kind,parts,curves",
    [
        ("GProteinAlpha", 1, 2),
        ("GProteinBeta", 1, 2),
        ("GProteinGamma", 1, 4),
        ("IonChannel", 2, 10),
        ("Immunoglobin", 4, 24),
    ],
)
def test_protein_components_have_separate_arms_and_subunit_boundaries(kind, parts, curves):
    svg = render(
        f'<bioshape id="2" xyz="50 50 0" BioShapeType="{kind}" '
        'MajorAxisEnd3D="75 50 0" MinorAxisEnd3D="50 20 0"/>'
    )
    data = by_id(svg, 2)[0].get("d")
    assert data.count("M ") == data.count("Z") == parts
    assert data.count("C ") == curves


def _organelle(kind, attrs=""):
    return by_id(
        render(
            f'<bioshape id="2" xyz="50 50 0" BioShapeType="{kind}" '
            f'MajorAxisEnd3D="75 50 0" MinorAxisEnd3D="50 20 0" {attrs}/>'
        ),
        2,
    )


@pytest.mark.parametrize(
    "attrs,outer,inner",
    [
        ('FadePercent="1000"', "none", "none"),
        ('FadePercent="300"', "#b3b3b3", "#d9d9d9"),
        ('FadePercent="1000" FillType="Solid"', "#000000", "#d9d9d9"),
    ],
)
def test_mitochondrion_has_a_continuous_fold_with_separate_tint(attrs, outer, inner):
    body, folds = _organelle("Mitochondrion", attrs)
    assert [body.get("fill"), folds.get("fill")] == [outer, inner]
    assert body.get("d").count("C ") == 4
    assert folds.get("d").count("C ") == 36
    assert folds.get("d").count("M ") == 1 and folds.get("d").endswith("Z")


def test_reticulum_alternates_rounded_sacs_and_ribosomes_while_golgi_has_only_sacs():
    surface = _organelle("EndoplasmicReticulum")
    golgi = _organelle("Golgi")
    assert len(surface) == 10 and len(golgi) == 6
    for sac in [*surface[::2], *golgi]:
        assert sac.get("d").count("M ") == 1 and sac.get("d").endswith("Z")
        assert sac.get("d").count("C ") >= 8
    assert all(dots.get("d").count("M ") == 6 for dots in surface[1::2])


def test_curved_membrane_fills_overlapping_heads_individually_above_the_tails():
    tails, *heads = _organelle("MembraneArc", 'MembraneElementSize="8" FadePercent="300"')
    assert len(heads) > 2 and tails.get("d").count("M ") == 2 * len(heads)
    assert tails.get("fill") == "none"
    assert all(p.get("d").count("M ") == 1 and p.get("fill") == "#b3b3b3" for p in heads)


def test_native_membrane_chords_share_a_normal_without_snapping_the_heads():
    doc = CDXMLDocument.from_string("""<CDXML><page>
        <bioshape id="2" xyz="115.6 115.6 0" BioShapeType="MembraneArc"
          MajorAxisEnd3D="205.6 115.6 0" MinorAxisEnd3D="115.6 205.6 0"
          MembraneElementSize="4.8" MembraneStartAngle="0" MembraneEndAngle="90"
          LineWidth=".48" FadePercent="300"/>
        </page></CDXML>""")
    frame = BoundingBox(0, 0, 240, 240)
    original = doc.to_string()

    def centers(size):
        svg = doc.to_svg(frame=frame, raster_size=size, padding=0, strict=True)
        tails, *heads = by_id(artwork(svg), 2)
        assert len(heads) == 60 and tails.get("d").count("M ") == 120
        # ChemDraw paints the last pair first. Each path starts at centre + radius.
        points = []
        for head in heads[::-1][10:14]:
            x, y = map(float, head.get("d").split()[1:3])
            points.extend((x - 2.4, y))
        return points

    vector = centers(None)
    # Centres fitted to four circles in the native 300 dpi quarter arc.
    projected = centers((1000, 1000))
    assert projected == pytest.approx(
        [206.841, 141.140, 197.711, 138.192, 205.342, 145.773, 196.212, 142.828], abs=0.01
    )
    assert projected != vector
    assert centers((999, 1001)) == vector == centers(None)
    assert doc.to_string() == original


@pytest.mark.parametrize("radius", [25, 50, 55, 100])
@pytest.mark.parametrize("shorter,pairs", [(0, 39), (0.16, 40)])
def test_membrane_ring_fits_whole_pairs_on_chords_without_a_duplicate_seam(radius, shorter, pairs):
    step = (tau * radius - shorter) / 40
    svg = render(
        f'<bioshape id="2" xyz="120 120 0" BioShapeType="MembraneEllipse" '
        f'MajorAxisEnd3D="{120 + radius} 120 0" MinorAxisEnd3D="120 {120 + radius} 0" '
        f'MembraneElementSize="{step}"/>'
    )
    tails, *heads = by_id(svg, 2)
    assert len(heads) == 2 * pairs
    assert tails.get("d").count("M ") == 4 * pairs
    assert heads[0].get("d") != heads[-2].get("d")


@pytest.mark.parametrize("a,b", [(0.75, 36), (36, 0.75)])
def test_flat_quarter_membrane_includes_both_endpoints(a, b):
    svg = render(
        f'<bioshape id="2" xyz="120 120 0" BioShapeType="MembraneArc" '
        f'MajorAxisEnd3D="{120 + a} 120 0" MinorAxisEnd3D="120 {120 + b} 0" '
        'MembraneElementSize="3" MembraneStartAngle="-90" MembraneEndAngle="0"/>'
    )
    _, *heads = by_id(svg, 2)
    assert len(heads) == 26

    def midpoint(pair):
        # Every head starts on the rightmost point of its circle.
        coords = [list(map(float, p.get("d").split()[1:3])) for p in pair]
        return ((coords[0][0] + coords[1][0]) / 2 - 1.5, (coords[0][1] + coords[1][1]) / 2)

    assert midpoint(heads[:2]) == pytest.approx((120 + a, 120))
    assert midpoint(heads[-2:]) == pytest.approx((120, 120 - b))
    # The tight turn in Cell Structure uses the first chord long enough to
    # be visible. Its terminal pair tilts about 18 degrees, not 32 degrees.
    pair = heads[-2:] if a < b else heads[:2]
    u, v = [list(map(float, p.get("d").split()[1:3])) for p in pair]
    assert sorted(abs(x - y) for x, y in zip(u, v, strict=True)) == pytest.approx(
        [1.8141, 5.7192], abs=0.001
    )


def test_membrane_pair_count_and_native_export_pen_on_a_nearly_circular_guide():
    doc = CDXMLDocument.from_string("""<CDXML><page>
        <bioshape id="2" xyz="120 120 0" BioShapeType="MembraneEllipse"
          MajorAxisEnd3D="227.02 120 0" MinorAxisEnd3D="120 225.236 0"
          MembraneElementSize="3.81" LineWidth=".41"/>
        </page></CDXML>""")
    page = doc.pages[0]
    frame = BoundingBox(0, 0, 240, 240)
    vector = render_page(page, frame=frame, padding=0)
    raster = render_page(page, frame=frame, padding=0, raster_size=(1000, 1000))
    for result, width in ((vector, "0.41"), (raster, "0.48")):
        tails, *heads = by_id(artwork(result.svg), 2)
        assert len(heads) == 2 * 174
        assert tails.get("stroke-width") == width
        assert all(h.get("stroke-width") == width for h in heads)


def test_curve_heads_use_free_handles_and_the_actual_pen_including_legacy_type_bits():
    points = 'CurvePoints="6 20 10 20 10 15 30 15 30 20 34 20"'
    svg = render(
        f'<curve id="2" CurveType="14" {points}/>'
        f'<curve id="3" ArrowheadHead="HalfRight" ArrowheadTail="Full" {points}/>'
        f'<curve id="4" CurveType="8" ArrowheadHead="None" {points}/>',
        root='LineWidth="1" BoldWidth="2"',
    )
    shaft, head = by_id(svg, 2)
    assert shaft.get("stroke-width") == "2" and shaft.get("stroke-dasharray") == "2.5 2.5"
    assert shaft.get("d") == "M 10 20 C 10 15 30 15 30 20"
    assert head.get("d") == "M 27.5 25 L 30 20 L 27.5 15 L 43.5 20 Z"
    _, half, tail = by_id(svg, 3)
    assert "L 28.75 22.5 L 36.75 19.58333" in half.get("d")
    assert "L 3.25 20 Z" in tail.get("d")
    assert len(by_id(svg, 4)) == 1


def test_highlight_uses_nominal_spacing_and_pads_the_whole_formula_with_elliptic_ends():
    svg = render(
        '<fragment><n id="2" p="20 10"/><n id="3" p="45 10" Element="8" highlightColor="2">'
        '<t p="41 13.6" BoundingBox="41.5 6.4 55.5 13.6"><s>OH</s></t></n>'
        '<b id="5" B="2" E="3" highlightColor="2"/></fragment>',
        root='LineWidth="1" BondLength="20" BondSpacing="10"',
        resources='<colortable><color r=".3" g=".4" b=".7"/></colortable>',
    )
    atom, bond = (x[0] for x in svg.iter() if x.get("data-cdxml-role") == "highlight")
    assert atom.tag == NS + "rect"
    assert (atom.get("rx"), atom.get("ry")) == ("2.675", "5.35")
    assert (atom.get("width"), atom.get("height")) == ("19.35", "10.7")
    assert bond.get("stroke-width") == "7" and float(bond.get("x2")) < 41.5


def test_perspective_uses_spatial_depth_independently_of_stacking_and_labels():
    doc = CDXMLDocument.from_string("""<CDXML><page><fragment>
      <n id="1" p="10 10" xyz="10 10 -20"/>
      <n id="2" p="50 10" xyz="50 10 0" ShowPerspective="yes" Element="8">
        <t p="46 13.5"><s>O</s></t></n>
      <n id="3" p="90 10" xyz="90 10 20"/>
      <b id="4" B="1" E="2" Z="100" ShowPerspective="yes"/>
      <b id="5" B="2" E="3" Z="1" ShowPerspective="yes"/>
    </fragment></page></CDXML>""")

    def colors():
        svg = artwork(doc.to_svg(strict=True))
        return (
            svg.find(".//" + NS + "tspan").get("fill"),
            by_id(svg, 4)[0].get("stroke"),
            by_id(svg, 5)[0].get("stroke"),
        )

    assert colors() == ("#5f5f5f", "#313131", "#8f8f8f")
    doc.get(4).show_perspective = False
    assert colors() == ("#5f5f5f", "#000000", "#8f8f8f")
    doc.get(1).xyz = (10, 10, 0)
    doc.get(3).xyz = (90, 10, 0)
    assert colors() == ("#000000",) * 3
