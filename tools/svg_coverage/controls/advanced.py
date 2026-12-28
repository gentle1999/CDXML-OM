"""Specialist diagrams and analytical data."""

from __future__ import annotations

from cdxml_om import (
    BioShape,
    CDXMLDocument,
    Graphic,
    PlasmidMap,
    PlasmidMarker,
    PlasmidRegion,
    Spectrum,
    TLCSpot,
)

from .model import Control, Region, hide, target


def _reverse_bracket(document: CDXMLDocument) -> None:
    bracket = target(document, Graphic, 46)
    box = bracket.bounding_box
    if box is None:
        raise ValueError("missing bracket endpoints")
    bracket.bounding_box = (box.right, box.bottom, box.left, box.top)


def _swap_spots(document: CDXMLDocument) -> None:
    left, right = target(document, TLCSpot, 41), target(document, TLCSpot, 43)
    left.rf, right.rf = right.rf, left.rf


def _swap_samples(document: CDXMLDocument) -> None:
    target(document, Spectrum, 3).samples = (400, 500, 0.2, 0.5)


def _shorter_region(document: CDXMLDocument) -> None:
    target(document, PlasmidRegion, 3).region_end = 300000


def _remove_marker(document: CDXMLDocument) -> None:
    diagram = target(document, PlasmidMap, 37)
    diagram.plasmid_markers.remove(target(document, PlasmidMarker, 2))


ADVANCED = {
    "advanced-polymer-brackets": Region(
        "N45",
        (218, 8, 310, 37),
        Control(_reverse_bracket, "reverse the right bracket", "反转右方括号"),
    ),
    "advanced-tlc-plate": Region(
        "N46", (65, 315, 272, 707), Control(_swap_spots, "swap spot heights", "对调两处斑点的 Rf")
    ),
    "advanced-spectrum": Region(
        "SDK",
        (441, 387, 2645, 829),
        Control(_swap_samples, "swap middle samples", "对调中间两个采样值"),
    ),
    "advanced-bio-shape-pathway": Region(
        "N48", (1, 4, 148, 161), Control(hide(BioShape, 36), "hide enzyme", "隐藏酶图形")
    ),
    "advanced-bio-receptor": Region(
        "N48", (1717, 2, 1857, 162), Control(hide(BioShape, 37), "hide receptor", "隐藏受体图形")
    ),
    "advanced-plasmid-map": Region(
        "N49",
        (1330, 1260, 1840, 2110),
        Control(_shorter_region, "shorten region to 18°", "将区段缩短至 18°"),
    ),
    "advanced-plasmid-marker": Region(
        "N49",
        (839, 18, 1060, 531),
        Control(_remove_marker, "remove M1 and leader", "去掉 M1 与引线"),
    ),
}
