"""Local details in the two Feng et al. energy diagrams."""

from __future__ import annotations

from cdxml_om import (
    Arrow,
    Bond,
    CDXMLDocument,
    ColoredMolecularArea,
    DoublePosition,
    Fragment,
    Graphic,
    Text,
)

from .model import Control, Region, hide, join_crossing, target


def _reverse_arc(document: CDXMLDocument) -> None:
    arrow = target(document, Arrow, 104219)
    if not arrow.angular_size:
        raise ValueError("missing arc angle")
    arrow.angular_size = -arrow.angular_size


def _lose_replacement_head(document: CDXMLDocument) -> None:
    # The two representations share the same tip. Keep SupersededBy intact:
    # the legacy head must not show through when the replacement changes.
    target(document, Arrow, 104212).arrowhead_head = None


def _narrow_ring(document: CDXMLDocument) -> None:
    target(document, Bond, 3112).bond_spacing_abs = 1.5


def _outer_track(document: CDXMLDocument) -> None:
    target(document, Bond, 86797).double_position = DoublePosition.RIGHT


def _literal_delta(document: CDXMLDocument) -> None:
    target(document, Text, 51027).runs[0].font_id = 3


def _frame_spacing(document: CDXMLDocument) -> None:
    target(document, Graphic, 63929).hash_spacing = 2.7


def _bond_spacing(document: CDXMLDocument) -> None:
    target(document, Bond, 81807).hash_spacing = 2.0


def _remove_fill(document: CDXMLDocument) -> None:
    area = target(document, ColoredMolecularArea, 104198)
    fragment = area.parent
    if not isinstance(fragment, Fragment):
        raise ValueError("S27 area 104198 has no owning fragment")
    fragment.colored_molecular_areas.remove(area)


_FRAME_SPACING = Control(_frame_spacing, "increase frame spacing to 2.7 pt", "框线间距增至 2.7 点")


ENERGY = {
    "energy-arc": Region(
        "FigS27",
        (970, 1780, 1180, 1867),
        Control(_reverse_arc, "reverse the arc sweep", "反转弧线的弯曲方向"),
    ),
    "energy-superseded": Region(
        "FigS27",
        (13, 62, 62, 146),
        Control(
            _lose_replacement_head,
            "omit the head of replacement 104212",
            "去掉替代箭头 104212 的尖端",
        ),
    ),
    "energy-ring-spacing": Region(
        "FigS27",
        (2515, 3165, 2608, 3206),
        Control(_narrow_ring, "reduce double-bond spacing to 1.5 pt", "双键间距减至 1.5 点"),
    ),
    "energy-crossing": Region(
        "FigS31",
        (3400, 882, 3486, 990),
        Control(
            join_crossing(82027),
            "join blue 82027 below red 82173",
            "接通红线 82173 下方的蓝线 82027",
        ),
    ),
    # Focus on the exposed gap at the lower right edge of the bold track.
    # The black double bond would dominate a crop of the entire dashed bond.
    "energy-dashed-crossing": Region(
        "FigS31",
        (4158, 2738, 4178, 2754),
        Control(join_crossing(85948), "join dash 85948 below 85952", "接通 85952 下方的虚线 85948"),
    ),
    "energy-conjugation": Region(
        "FigS31",
        (1814, 2705, 1896, 2748),
        Control(_outer_track, "move the second stroke outside the ring", "将内线移到环外"),
    ),
    "energy-labels": Region(
        "FigS31",
        (102, 111, 214, 213),
        Control(_literal_delta, "render Symbol D as Latin D", "将 Δ 误画成拉丁字母 D"),
    ),
    "energy-double-dagger": Region(
        "FigS27", (5255, 17, 5298, 87), Control(hide(Graphic, 81927), "hide ‡", "隐藏双剑号")
    ),
    "energy-colored-area": Region(
        "FigS27", (1380, 510, 1880, 868), Control(_remove_fill, "omit fill", "去掉填色")
    ),
    "energy-dashed-frame": Region("FigS31", (181, 825, 864, 858), _FRAME_SPACING),
    "energy-dashed-frame-side": Region("FigS31", (92, 420, 120, 796), _FRAME_SPACING),
    "energy-dashed-frame-right": Region("FigS31", (918, 420, 942, 796), _FRAME_SPACING),
    "energy-dashed-frame-top": Region("FigS31", (181, 358, 864, 380), _FRAME_SPACING),
    "energy-dashed-bond": Region(
        "FigS27", (4910, 327, 4957, 470), Control(_bond_spacing, "four dashes", "改成四段虚线")
    ),
}
