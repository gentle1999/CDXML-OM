"""Atom, query and skeleton controls."""

from __future__ import annotations

from collections.abc import Callable

from cdxml_om import Bond, BondOrder, CDXMLDocument, Graphic, Node

from .model import Control, Region, hide, target


def _label(identifier: int, content: str) -> Callable[[CDXMLDocument], None]:
    def edit(document: CDXMLDocument) -> None:
        target(document, Node, identifier).texts[0].runs[0].content = content

    return edit


def _lower_isotope(document: CDXMLDocument) -> None:
    target(document, Node, 14637).texts[0].runs[0].face = 0


def _lower_radical(document: CDXMLDocument) -> None:
    target(document, Node, 14631).texts[0].runs[1].face = 1


def _hide_hydrogen(document: CDXMLDocument) -> None:
    target(document, Node, 14666).texts[0].visible = False


def _single_track(document: CDXMLDocument) -> None:
    target(document, Bond, 14641).order = BondOrder.SINGLE


def _single_query(document: CDXMLDocument) -> None:
    bond = target(document, Bond, 14633)
    (query,) = (tag for tag in bond.object_tags if tag.name == "query")
    query.texts[0].runs[0].content = "S"


MOLECULES = {
    "mol-query-bond-order": Region(
        "B13", (125, 174, 257, 256), Control(_single_query, "S/D to S", "S/D 改为 S")
    ),
    "mol-coordinate-ring-system": Region(
        "B14",
        (290, 113, 333, 267),
        Control(hide(Bond, 14633), "omit the shared ring edge", "漏画两环的共用边"),
    ),
    "mol-basic-linear": Region(
        "mol-basic-linear",
        (90, 20, 220, 100),
        Control(_label(14631, "O"), "omit H", "去掉 OH 中的 H"),
    ),
    "mol-basic-branched": Region(
        "mol-basic-branched",
        (312, 215, 350, 330),
        Control(hide(Bond, 14684), "hide the lower branch", "隐藏下方支链"),
    ),
    "mol-salt-multi-fragment": Region(
        "mol-salt-multi-fragment",
        (116, 10, 170, 65),
        Control(hide(Graphic, 14632), "hide the separate +", "隐藏独立的正号"),
    ),
    "mol-formal-charge-zwitterion": Region(
        "mol-formal-charge-zwitterion",
        (98, 42, 190, 137),
        Control(hide(Graphic, 14639), "hide the circled +", "隐藏带圈正号"),
    ),
    "mol-isotope-13c": Region(
        "mol-isotope-13c",
        (130, 34, 202, 93),
        Control(_lower_isotope, "put 13 on the baseline", "将 13 移到基线"),
    ),
    "mol-hydrogen-modes": Region(
        "mol-hydrogen-modes",
        (1105, 406, 1180, 486),
        Control(_hide_hydrogen, "hide the lower right H", "隐藏右下角的 H"),
    ),
    "mol-nickname-ethyl": Region(
        "mol-nickname-ethyl",
        (304, 141, 391, 222),
        Control(_label(14637, "Me"), "Et to Me", "Et 改为 Me"),
    ),
    "mol-organic-multi-fragment": Region(
        "mol-organic-multi-fragment",
        (12, 108, 62, 204),
        Control(_single_track, "remove the inner stroke", "去掉苯环左边的内线"),
    ),
    "mol-radical-methyl": Region(
        "mol-radical-methyl",
        (180, 132, 210, 188),
        Control(_lower_radical, "put the dot on the baseline", "将自由基点移到基线"),
    ),
    "mol-query-atom-element-list": Region(
        "mol-query-atom-element-list",
        (116, 500, 600, 596),
        Control(_label(14667, "[N,O,S]"), "omit NOT", "去掉排除列表中的 NOT"),
    ),
    "mol-query-atom-wildcard": Region(
        "mol-query-atom-wildcard",
        (10, 137, 194, 221),
        Control(_label(14665, "X"), "CYC to X", "CYC 改为 X"),
    ),
}
