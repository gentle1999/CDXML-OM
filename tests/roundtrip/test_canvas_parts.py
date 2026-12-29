"""Canvas part and template contracts without any installed sample files."""

from __future__ import annotations

import pytest
from tests.roundtrip.logical_cases import assert_logical_pages

from cdxml_om import CDXMLDocument, MutationError
from cdxml_om.canvas import Canvas, PartKey


def test_logical_keys_are_local_and_page_recipes_can_be_reused():
    canvas = Canvas(unit="cm")
    part = canvas.part
    a, b = PartKey(), PartKey()
    chain = part(
        "fragment",
        part("bond", begin=a, end=b),
        part("node", key=a, position=(1.27, 0.635)),
        part("node", key=b, position=(2.54, 0.635)),
    )
    canvas.unit = "pt"
    for _ in range(2):
        canvas.add_page(width=120, height=50, parts=[chain])
    canvas.to_svg(page=2)
    for doc in canvas.to_document(), canvas.rebuild().to_document():
        assert not doc.validate().errors
        for page in doc.pages:
            fragment = page.fragments[0]
            assert len(fragment.bonds) == 1
            assert fragment.bonds[0].begin is fragment.nodes[0]
            assert fragment.bonds[0].end is fragment.nodes[1]
            assert fragment.nodes[0].position.x == 36
            assert fragment.nodes[1].position.x == 72


def test_parts_reject_raw_ids_missing_targets_and_invalid_parents():
    c = Canvas()
    key = PartKey()
    with pytest.raises(ValueError, match="node.id"):
        c.part("node", id=42)
    with pytest.raises(TypeError, match="keys"):
        c.part("bond", begin=1, end=2)
    with pytest.raises(ValueError, match="invalid child"):
        c.part("node", c.part("bio_shape"))
    with pytest.raises(ValueError, match="missing required"):
        c.part("text_run")
    with pytest.raises(ValueError, match="colour or font"):
        c.part("text_run", content="Text", font_id=1)
    node = c.part("node", key=key)
    for fragment, message in (
        (c.part("fragment", node, node), "duplicate logical part key"),
        (c.part("fragment", node, c.part("bond", begin=key, end=PartKey())), "unresolved required"),
    ):
        board = Canvas()
        with pytest.raises(ValueError, match=message):
            board.add_page(width=1, height=1, parts=[fragment])
        assert not board.pages


def test_bad_dimensions_and_targets_are_rejected_before_the_first_layout():
    board = Canvas(unit="pt")
    with pytest.raises(ValueError, match="2D"):
        board.part("node", position=(5, 10, 15))
    with pytest.raises(ValueError, match="3D"):
        board.part("arrow", head_3d=(1, 2))
    with pytest.raises(ValueError, match="2D"):
        board.part("curve", curve_points=((5, 10), (10, 20, 30)))
    with pytest.raises(MutationError):
        board.part("node", element="carbon")
    with pytest.raises(ValueError, match="invalid child"):
        board.add_page(width=10, height=10, parts=[board.part("node")])
    a, b = PartKey(), PartKey()
    parts = [
        board.part("fragment", board.part("bond", begin=a, end=b), board.part("node", key=a), key=b)
    ]
    with pytest.raises(ValueError, match="invalid reference"):
        board.add_page(width=10, height=10, parts=parts)
    with pytest.raises(ValueError, match="unresolved reference"):
        board.add_page(width=10, height=10, parts=[board.part("arrow", arrow_target=a)])
    assert not board.pages
    board.add_page(width=100, height=40).text("valid", at=(12, 20))
    assert ">valid<" in board.to_svg()


def test_canvas_template_preserves_paper_printing_swatches_and_stereo_without_importing_objects():
    source = CDXMLDocument.from_string(
        '<CDXML MacPrintInfo="000F" PrintMargins="36 72 36 72" ShowAtomStereo="yes" '
        'FractionalWidths="yes"><colortable><color r="0.5765" g="0.7843" b="1"/>'
        '</colortable><page BoundingBox="0 0 100 40"><t p="6 14" color="2">'
        "<s>Sample</s></t></page></CDXML>"
    )
    empty = Canvas.from_template(source, unit="pt")
    assert not empty.pages
    empty.add_page(width=100, height=40).text("New", at=(10, 10), color="#93c8ff")
    copied = Canvas.from_document(source)
    source.root.mac_print_info = b"changed"
    source.colors[0].r = 0.7
    for board in (empty, copied):
        assert_logical_pages(board)
        generated = board.rebuild().to_document()
        assert generated.root.mac_print_info == b"\x00\x0f"
        assert generated.root.print_margins.top == 72
        assert generated.root.show_atom_stereo and generated.root.fractional_widths
        assert generated.pages[0].texts[0].color_resource.r == 0.5765
    assert "Sample" not in empty.to_cdxml()
