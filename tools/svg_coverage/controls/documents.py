"""Page resources, typography and graphic primitives."""

from __future__ import annotations

from cdxml_om import (
    Annotation,
    Bond,
    CDXMLDocument,
    Curve,
    EmbeddedObject,
    Graphic,
    GraphicType,
    ObjectTag,
    Table,
    Text,
)

from .model import Control, Region, caption, hide, join_crossing, target


def _plain_runs(document: CDXMLDocument) -> None:
    for run in target(document, Text, 14629).runs:
        run.face = 0


def _restore_arial(document: CDXMLDocument) -> None:
    target(document, Text, 14629).runs[0].font_id = 3


def _straighten_first_segment(document: CDXMLDocument) -> None:
    curve = target(document, Curve, 14629)
    points = curve.curve_points
    if not points or len(points) != 9:
        raise ValueError("expected the two cubic segments of curve 14629")
    # The second segment sets the top of the native crop. Keeping that
    # extremum also preserves pixel rounding of both curves' pen widths.
    curve.curve_points = (*points[:2], points[1], points[4], *points[4:])


def _print_annotation(document: CDXMLDocument) -> None:
    (annotation,) = document.find(Annotation)
    if not annotation.content:
        raise ValueError("missing ring annotation")
    caption(document, annotation.content, 111, 122)


def _print_tag(document: CDXMLDocument) -> None:
    (tag,) = (t for t in document.find(ObjectTag) if t.name == "ring6")
    caption(document, str(tag.value), 185, 122)


def _undo_image_move(document: CDXMLDocument) -> None:
    # C40 also moved the root crop. Keep that frame fixed so a stale B40
    # image position is visible at the right edge of the embedded bitmap.
    image = target(document, EmbeddedObject, 2)
    box = image.bounding_box
    if box is None:
        raise ValueError("missing embedded image bounds")
    image.bounding_box = (box.left - 1, box.top, box.right - 1, box.bottom)


def _level(document: CDXMLDocument) -> None:
    target(document, Text, 14629).rotation_angle = 0


def _recolor_ring(document: CDXMLDocument) -> None:
    # Recolor the six strokes on sheet 2. Text antialiasing can change the
    # foreground mask on a color change, confounding the RGB-only control.
    for identifier in range(14651, 14657):
        target(document, Bond, identifier).color = 4


def _blue(document: CDXMLDocument) -> None:
    target(document, Bond, 14633).color = 8


def _move_cell_label(document: CDXMLDocument) -> None:
    target(document, Text, 49).position = (58, 25.5)


def _thinner_grid(document: CDXMLDocument) -> None:
    target(document, Table, 37).line_width = 0.25


def _hide_rectangle(document: CDXMLDocument) -> None:
    (frame,) = (g for g in document.find(Graphic) if g.graphic_type == GraphicType.RECTANGLE)
    frame.visible = False


_NO_FRAME = Control(_hide_rectangle, "hide rectangle", "隐藏矩形")


DOCUMENTS = {
    "document-rich-text-runs": Region(
        "B10",
        (9, 13, 596, 156),
        Control(_plain_runs, "drop subscript, bold and italic", "去掉下标、粗体和斜体"),
    ),
    "document-font-table": Region(
        "C11",
        (5, 15, 261, 130),
        Control(_restore_arial, "restore Arial for Alpha", "把 Alpha 改回 Arial"),
    ),
    "document-curves": Region(
        "B36",
        (13, 8, 576, 377),
        Control(
            _straighten_first_segment,
            "straighten the first segment of curve 14629",
            "将曲线 14629 的第一段拉直",
        ),
    ),
    "document-annotations": Region(
        "B38",
        (12, 140, 321, 235),
        Control(_print_annotation, "print Ring A inside the ring", "在环内误显注释 Ring A"),
    ),
    "document-object-tags": Region(
        "B39",
        (752, 140, 1069, 235),
        Control(_print_tag, "print the ring6 string tag", "在六元环内误显字符串 ring6"),
    ),
    "document-embedded-image": Region(
        "C40",
        (265, 10, 299, 158),
        Control(_undo_image_move, "move only the image 1 pt left", "只把图片左移 1 点"),
    ),
    "document-rotated-text": Region(
        "B41", (5, 14, 185, 190), Control(_level, "set Tilt to 0°", "将 Tilt 的旋转角清零")
    ),
    "document-crossing-bonds": Region(
        "B42",
        (292, 197, 317, 221),
        Control(join_crossing(14633), "join bond 14633 under 14638", "接通 14638 下方的 14633"),
    ),
    "document-multiple-pages": Region(
        "B08",
        (8815, 5, 9520, 408),
        Control(hide(Graphic, 14648), "hide the oval on sheet 3", "隐藏第三张纸上的椭圆"),
    ),
    "document-multipage-resource-references": Region(
        "C44",
        (4455, 8, 4780, 375),
        Control(_recolor_ring, "turn the blue hexagon red", "将蓝色六元环改为红色", color=True),
    ),
    "document-color-table": Region(
        "C12", (178, 49, 278, 83), Control(_blue, "restore blue", "红键改回蓝色", color=True)
    ),
    "document-tables": Region(
        "N37",
        (1860, 1040, 2100, 1200),
        Control(_move_cell_label, "shift D right by 19 pt", "将 D 右移 19 点"),
    ),
    "document-table-grid": Region(
        "N37",
        (1100, 695, 2150, 1110),
        Control(_thinner_grid, "reduce rule width to 0.25 pt", "格线改为 0.25 点"),
    ),
    "document-nested-groups": Region("B09", (64, 4, 784, 50), _NO_FRAME),
    "document-graphics": Region("B35", (0, 0, 700, 430), _NO_FRAME),
    "document-molecule-reaction-integration": Region("B43", (80, 0, 1950, 50), _NO_FRAME),
}
