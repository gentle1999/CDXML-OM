"""Stereochemical labels and bond strokes."""

from __future__ import annotations

from collections.abc import Callable

from cdxml_om import Bond, BondDisplay, BondOrder, CDXMLDocument, ObjectTag

from .model import Control, Region, hide, target


def _dense_aromatic(document: CDXMLDocument) -> None:
    target(document, Bond, 63).hash_spacing = 1.5


def _dash_hydrogen(document: CDXMLDocument) -> None:
    target(document, Bond, 10).display = BondDisplay.DASH


def _plain(document: CDXMLDocument) -> None:
    target(document, Bond, 14642).display = BondDisplay.SOLID


def _parallel(document: CDXMLDocument) -> None:
    target(document, Bond, 14633).display = BondDisplay.SOLID


def _toggle_ionic(document: CDXMLDocument) -> None:
    bond = target(document, Bond, 7)
    bond.display = BondDisplay.SOLID if bond.display == BondDisplay.DASH else BondDisplay.DASH


def _solid_arms(document: CDXMLDocument) -> None:
    for identifier in (9, 10):
        target(document, Bond, identifier).display = BondDisplay.SOLID


def _ring_spacing(document: CDXMLDocument) -> None:
    target(document, Bond, 10).hash_spacing = 2.0


def _ordinary_dash(document: CDXMLDocument) -> None:
    target(document, Bond, 10).display2 = BondDisplay.SOLID


def _stereo_labels(name: str, replacement: str | None = None) -> Callable[[CDXMLDocument], None]:
    def edit(document: CDXMLDocument) -> None:
        for tag in document.find(ObjectTag):
            if tag.name != name:
                continue
            if replacement is None:
                tag.visible = False
            else:
                tag.texts[0].runs[0].content = replacement

    return edit


def _add_wedge(document: CDXMLDocument) -> None:
    target(document, Bond, 14642).display = BondDisplay.WEDGE_BEGIN


def _single_bonds(document: CDXMLDocument) -> None:
    for identifier in (14638, 14643):
        target(document, Bond, identifier).order = BondOrder.SINGLE


def _no_head(document: CDXMLDocument) -> None:
    target(document, Bond, 14633).order = BondOrder.SINGLE


_PLAIN = Control(_plain, "plain single bond", "改成普通单键")
_PARALLEL = Control(_parallel, "parallel strokes", "改成平行双键")
_NO_STEREO = Control(
    _stereo_labels("stereo"), "omit the stored stereo labels", "漏画保存的立体标签"
)
_DENSE_RING = Control(_ring_spacing, "one extra dash per dashed stroke", "每条虚线多画一段")

# Include both B–H strokes and the gap between the boron atoms, excluding the letters.
_BRIDGE = (70, 90, 516, 279)
_IONIC = (163, 40, 568, 90)


BONDS = {
    "stereo-rs-labels": Region("B03", (112, 233, 1100, 317), _NO_STEREO),
    "stereo-ez-double-bonds": Region("B04", (135, 42, 1118, 263), _NO_STEREO),
    "stereo-enhanced-abs": Region(
        "B16",
        (105, 232, 225, 317),
        Control(_stereo_labels("enhancedstereo"), "omit abs", "漏画 abs"),
    ),
    "stereo-enhanced-and": Region(
        "B17",
        (110, 215, 363, 315),
        Control(
            _stereo_labels("enhancedstereo", "or1"),
            "replace both &1 labels with or1",
            "两处 &1 都改为 or1",
        ),
    ),
    "stereo-enhanced-or": Region(
        "B18",
        (110, 215, 363, 315),
        Control(
            _stereo_labels("enhancedstereo", "&1"),
            "replace both or1 labels with &1",
            "两处 or1 都改为 &1",
        ),
    ),
    "stereo-undefined-center": Region(
        "B19",
        (130, 97, 198, 215),
        Control(_add_wedge, "add a solid wedge", "误画实心楔形键"),
    ),
    "bond-single-double-triple": Region(
        "B20",
        (890, 15, 1660, 97),
        Control(
            _single_bonds, "draw the double and triple bonds as singles", "双键和三键都改为单键"
        ),
    ),
    "bond-dative": Region(
        "B22",
        (174, 181, 337, 254),
        Control(_no_head, "draw a single bond instead of the dative arrow", "把配位键画成普通单键"),
    ),
    "bond-crossed": Region("B27", (102, 119, 275, 178), _PARALLEL),
    "bond-aromatic": Region(
        "N21",
        (12, 115, 60, 170),
        Control(_dense_aromatic, "reduce hash spacing to 1.5 pt", "双虚线间隔减至 1.5 点"),
    ),
    "bond-hydrogen": Region(
        "E83",
        (392, 37, 747, 77),
        Control(_dash_hydrogen, "use dashes as in D83", "改为 D83 的虚线"),
    ),
    "stereo-wedge-bond": Region("B01", (130, 97, 198, 215), _PLAIN),
    "stereo-hash-bond": Region("B02", (130, 97, 198, 215), _PLAIN),
    "stereo-crossed-double-bond": Region("B15", (130, 113, 247, 181), _PARALLEL),
    "bond-wavy": Region("B26", (130, 97, 198, 215), _PLAIN),
    "bond-ionic": Region("E82", _IONIC, Control(_toggle_ionic, "use dashes", "改成虚线")),
    "bond-ionic-dashed": Region(
        "D82", _IONIC, Control(_toggle_ionic, "use a solid line", "改成实线")
    ),
    "bond-three-center": Region(
        "E84", _BRIDGE, Control(hide(Bond, 10), "hide right bond 10", "隐藏右侧键 10")
    ),
    "bond-three-center-dashed": Region(
        "D84", _BRIDGE, Control(_solid_arms, "make both bonds solid", "两条键都改为实线")
    ),
    # Both pieces of the underlying B–B stroke, excluding H–40 and the labels.
    "bond-multi-attachment": Region(
        "N25", (70, 263, 89, 280), Control(hide(Bond, 39), "hide bond 39", "隐藏键 39")
    ),
    "bond-aromatic-inner": Region("A12", (170, 410, 374, 441), _DENSE_RING),
    "bond-aromatic-both": Region("A13", (170, 410, 374, 470), _DENSE_RING),
    "bond-dotted-hydrogen": Region(
        "H02", (409, 38, 627, 73), Control(_ordinary_dash, "ordinary dashes", "改成普通虚线")
    ),
}
