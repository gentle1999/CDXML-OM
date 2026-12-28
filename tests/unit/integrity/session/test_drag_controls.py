"""Changes to another input cannot decide which placement a projection publishes."""

from xml.etree.ElementTree import fromstring

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om import CDXMLDocument
from cdxml_om.canvas import Canvas, Group, Stroke


def _ink(drawing):
    return svg_without_cdxml_ids(drawing.to_svg(frame="page", padding=0))


def _input(body):
    return f'<CDXML><page id="1" BoundingBox="0 0 250 200">{body}</page></CDXML>'


@pytest.mark.parametrize("state", ["new", "ready", "open"])
@pytest.mark.parametrize("last", ["color", "width", "pattern"])
@pytest.mark.parametrize("delta,segments", [(0.0, 20), (6e-12, 21)])
def test_joint_and_staged_pen_edits_make_the_same_wave(state, last, delta, segments):
    def draw(read):
        board = Canvas(unit="pt")
        part = board.add_page(width=300, height=140).line((20 - delta, 20), (69.8 + delta, 20))
        part.pattern = "wavy"
        if state == "open":
            board = Canvas.from_string(board.to_cdxml(), unit="pt")
            (part,) = board.find(Stroke)
        elif state == "ready":
            board.layout()
        with board.transaction() as tx:
            part.translate(4, 3)
            if read:
                tx.flush()
            if last == "color":
                part.color = "red"
            if last == "width":
                part.stroke_width = 1.25
            if last == "pattern":
                part.pattern = "solid"
                part.pattern = "wavy"
        assert _ink(board) == _ink(board.rebuild())
        assert _ink(board).count(" Q ") == segments
        return _ink(board)

    assert draw(False) == draw(True)


@pytest.mark.parametrize(
    "box",
    ["65 42 12 29", "65 29 12 42", "12 42 65 29", "12 29 65 42"],
)
def test_multiline_text_keeps_both_directions_of_its_saved_frame(box):
    xml = _input(f'<t id="2" p="30 40" BoundingBox="{box}"><s size="12">Text&#10;with line</s></t>')
    native = CDXMLDocument.from_string(xml)
    native.get(2).geometry.translate(4.25, 6.5)
    expected = native.get(2).bounding_box
    board = Canvas.from_string(xml, unit="pt")
    text = board.get(2)
    with board.transaction() as tx:
        text.translate(1.25, 1.5)
        tx.flush()
        text.translate(3, 5)
    for result in (board, board.rebuild(), Canvas.from_string(board.to_cdxml())):
        assert result.to_document().pages[0].texts[0].bounding_box == expected
        assert _ink(result) == _ink(native)


@pytest.mark.parametrize(
    "tag",
    [
        'arrow ArrowheadHead="Full"',
        'arrow ArrowheadHead="Full" AngularSize="90"',
        'graphic GraphicType="Line"',
    ],
)
@pytest.mark.parametrize("head,tail", [("1e-14", "0"), ("30.00000000000003", "30")])
def test_translation_does_not_collapse_close_but_distinct_endpoints(tag, head, tail):
    xml = _input(f'<{tag} id="2" Head3D="50 {head} 1e-14" Tail3D="50 {tail} 0"/>')
    board = Canvas.from_string(xml, unit="pt")
    item = board.get(2)
    assert isinstance(item, Stroke)
    with board.transaction() as tx:
        item.translate(1.5, 0)
        tx.flush()
        item.translate(1.5, 0)
    native = board.to_document().get(2)
    assert native.head_3d.x == native.tail_3d.x == 53
    assert native.head_3d.y == float(head)
    assert native.tail_3d.y == float(tail)
    assert native.head_3d.z == 1e-14
    for view in (board, board.rebuild()):
        saved = Canvas.from_string(view.to_cdxml(), unit="pt")
        (stroke,) = saved.find(Stroke)
        assert stroke.end != stroke.position
        assert _ink(saved) == _ink(board)


def test_imported_depth_and_untouched_axis_keep_their_original_precision():
    xml = _input(
        '<arrow id="2" Head3D="50 1e-14 1e-14" Tail3D="10 15.343211173155349 6.632618029172424" '
        'Center3D="1e-13 3e-13 4e-13" AngularSize="0"/>'
    )
    board = Canvas.from_string(xml, unit="pt")
    part = board.get(2)
    with board.transaction() as tx:
        part.translate(1.5, 0)
        tx.flush()
        part.translate(1.5, 0)
    original = fromstring(xml).find(".//arrow")
    final = fromstring(board.to_cdxml()).find(".//arrow")
    for key in ("Head3D", "Tail3D", "Center3D"):
        assert final.attrib[key].split()[1:] == original.attrib[key].split()[1:]


def test_restoring_one_component_of_a_native_pair_preserves_authored_spelling():
    xml = _input('<arrow id="2" Head3D="100 51 7" Tail3D="24 51 -2"/>')

    def run(preview):
        board = Canvas.from_string(xml, unit="pt")
        (arrow,) = board.find(Stroke)
        previous = arrow.end
        with board.transaction() as tx:
            arrow.translate(4, 3)
            if preview:
                tx.flush()
            arrow.end = previous
        return board.to_cdxml()

    final = run(True)
    assert final == run(False)
    assert 'Head3D="100 51 7"' in final
    assert 'Tail3D="28 54 -2"' in final


@pytest.mark.parametrize(
    "head,tail,native,logical",
    [
        ("1.25", 0, "1.50", "1.5"),
        ("1.250", 24, "1.500", "1.500"),
        ("1.375", 12, "1.500", "1.5"),
        ("1.3750", 0, "1.5000", "1.5000"),
    ],
)
def test_input_precision_does_not_come_from_a_provisional_endpoint(head, tail, native, logical):
    xml = _input(f'<arrow id="2" Head3D="{head} 51.00 7" Tail3D="{tail} 51 -2"/>')
    dx = 1.5 - float(head)
    doc = CDXMLDocument.from_string(xml)
    arrow = doc.get(2)
    arrow.geometry.translate(dx, 0)
    assert arrow.raw_attributes["Head3D"] == f"{native} 51.00 7"

    def run(read):
        board = Canvas.from_string(xml, unit="pt")
        (item,) = board.find(Stroke)
        with board.transaction() as tx:
            item.translate(1.125, 0)
            if read:
                tx.flush()
            item.translate(dx - 1.125, 0)
            saved = tx.flush()
            if read:
                assert f'Head3D="{logical} 51.00 7"' in saved.to_cdxml()
        xml_after = board.to_cdxml()
        item.translate(10, 0)
        board.layout()
        assert saved.to_cdxml() == xml_after
        return xml_after

    assert run(True) == run(False)


def _short(state, shape, move, preview):
    board = Canvas(unit="pt")
    group = board.add_page(width=220, height=160).group(at=(0, 0))
    start = (20 + 1e-13, 20)
    if shape == "divider":
        part = group.stage_divider(at=start, height=35)
    elif shape == "line":
        part = group.line(start, (72, 20))
    elif shape == "arc":
        part = group.arc(start, (72, 20), sweep=35)
    else:
        part = group.arrow(start, (72, 20), sweep=35 if shape == "bent" else 0)
    if state == "open":
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        (part,) = board.find(Stroke)
        (group,) = board.find(Group)
    elif state == "ready":
        board.layout()
    with board.transaction() as tx:
        if move == "drag":
            part.translate(4, 3)
        elif move == "turn":
            part.rotate(45)
        else:
            group.scale(2)
        if preview:
            tx.flush()
        part.end = (24, 23) if move == "drag" else (20, 20)
    result = _ink(board)
    rebuilt = board.rebuild()
    assert result == _ink(rebuilt)
    row = fromstring(board.to_cdxml())
    if shape == "divider":
        a, b = (node.get("p") for node in row.iter("n"))
    elif shape == "line":
        x1, y1, x2, y2 = row.find(".//graphic").get("BoundingBox").split()
        a, b = f"{x1} {y1}", f"{x2} {y2}"
    else:
        arrow = row.find(".//arrow")
        a, b = arrow.attrib["Head3D"], arrow.attrib["Tail3D"]
    first, second = (tuple(map(float, value.split()[:2])) for value in (a, b))
    assert first != second
    return first, second, result


@pytest.mark.parametrize("state", ["new", "ready", "open"])
@pytest.mark.parametrize("shape", ["line", "arrow", "arc", "bent", "divider"])
@pytest.mark.parametrize("move", ["drag", "turn", "parent"])
def test_close_endpoints_remain_distinct_in_all_projection_paths(state, shape, move):
    assert _short(state, shape, move, True) == _short(state, shape, move, False)


@pytest.mark.parametrize("shape", ["line", "arrow", "divider"])
def test_coincident_endpoint_still_rejected_and_rolls_back(shape):
    board = Canvas(unit="pt")
    page = board.add_page(width=200, height=140)
    item = (
        page.stage_divider(at=(20, 20), height=35)
        if shape == "divider"
        else getattr(page, shape)((20, 20), (70, 20))
    )
    before = board.to_cdxml()
    with pytest.raises(ValueError, match="different points"):
        with board.transaction() as tx:
            item.translate(4, 3)
            tx.flush()
            item.end = item.position
    assert board.to_cdxml() == before


@pytest.mark.parametrize("when", ["pending", "inside"])
@pytest.mark.parametrize("read", ["flush", "svg", "cdxml"])
def test_an_unsaved_component_has_no_original_xml_precision(when, read):
    def run(observe):
        board = Canvas(unit="pt")
        group = board.add_page(width=490, height=320).group(at=(80, 72))

        def create():
            return group.arrow((24, 51), (100, 51), sweep=35)

        if when == "pending":
            item = create()
        else:
            board.layout()
        with board.transaction() as tx:
            if when == "inside":
                item = create()
            end = item.end
            snapshots = []
            for step in ("right", "shorten", "up", "restore", "right", "up"):
                if step == "shorten":
                    item.end = (98, 48)
                elif step == "restore":
                    item.end = end
                elif step == "right":
                    item.translate(4, 3)
                else:
                    item.translate(8, -2)
                if observe and read == "flush":
                    preview = tx.flush()
                    snapshots.append((preview, preview.to_cdxml()))
                elif observe and read == "svg":
                    board.to_svg()
                elif observe:
                    board.to_cdxml()
        for view, original in snapshots:
            assert view.to_cdxml() == original
        return fromstring(board.to_cdxml()).find(".//arrow").attrib

    assert run(True) == run(False)
