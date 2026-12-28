"""Reaction schemes, condition labels and arrowheads."""

from __future__ import annotations

from collections.abc import Callable

from cdxml_om import (
    Arrow,
    Bond,
    BondDisplay,
    CDXMLDocument,
    Graphic,
    Node,
    ReactionStep,
    Text,
)

from .model import Control, Region, caption, hide, target


def _reverse(identifier: int) -> Callable[[CDXMLDocument], None]:
    def edit(document: CDXMLDocument) -> None:
        arrow = target(document, Arrow, identifier)
        arrow.arrowhead_head, arrow.arrowhead_tail = arrow.arrowhead_tail, arrow.arrowhead_head

    return edit


def _swap_conditions(document: CDXMLDocument) -> None:
    above, below = target(document, Text, 14640), target(document, Text, 14641)
    above.position, below.position = below.position, above.position
    above.bounding_box, below.bounding_box = below.bounding_box, above.bounding_box


def _number_reactant(document: CDXMLDocument) -> None:
    # ReactionStepAtomMap holds pairs of reactant and product atom references.
    step = target(document, ReactionStep, 14647)
    for index, atom in enumerate(step.reaction_step_atom_map[::2], 1):
        if not isinstance(atom, Node) or atom.position is None:
            raise ValueError("expected positioned reactant atoms")
        caption(document, str(index), atom.position.x, atom.position.y + 7)


def _repeat_wedge(document: CDXMLDocument) -> None:
    target(document, Bond, 14657).display = BondDisplay.WEDGE_BEGIN


def _omit_conditions(document: CDXMLDocument) -> None:
    for identifier in (14645, 14646):
        target(document, Text, identifier).visible = False


def _widen_shafts(document: CDXMLDocument) -> None:
    target(document, Arrow, 14638).arrow_shaft_spacing = 450


def _narrow_heads(document: CDXMLDocument) -> None:
    target(document, Arrow, 14638).arrowhead_width = 150


_NARROW_HEADS = Control(_narrow_heads, "reduce ArrowheadWidth to 150", "将 ArrowheadWidth 减至 150")


REACTIONS = {
    "reaction-single-step": Region(
        "B05",
        (339, 9, 820, 109),
        Control(_reverse(14645), "reverse the reaction arrow", "反转反应箭头"),
    ),
    "reaction-multistep": Region(
        "B28",
        (1195, 9, 1630, 109),
        Control(_reverse(14653), "reverse only the second arrow", "只反转第二支箭头"),
    ),
    "reaction-multiple-reactants-products": Region(
        "B06",
        (2760, 193, 2840, 269),
        Control(hide(Graphic, 14667), "omit the product plus", "漏画产物间的加号"),
    ),
    "reaction-objects-above-below-arrow": Region(
        "B30",
        (529, 15, 632, 375),
        Control(_swap_conditions, "swap A and B across the arrow", "对调箭头上下的 A 和 B"),
    ),
    # The lower track of the double bond and the blank space beneath both atoms.
    "reaction-atom-mapping": Region(
        "B31",
        (8, 61, 225, 125),
        Control(
            _number_reactant, "print the two reactant map numbers", "误显两个反应物原子的映射编号"
        ),
    ),
    "reaction-pluses-and-arrows": Region(
        "B07",
        (319, 5, 398, 84),
        Control(hide(Graphic, 14634), "omit the reactant plus", "漏画反应物之间的加号"),
    ),
    "reaction-branched-scheme": Region(
        "B32",
        (336, 587, 916, 896),
        Control(_reverse(14656), "reverse the lower branch", "反转下方分支箭头"),
    ),
    "reaction-stereo-change": Region(
        "B33",
        (1429, 98, 1485, 219),
        Control(
            _repeat_wedge, "repeat the solid wedge on the product", "把产物的虚线楔形键画成实心"
        ),
    ),
    "reaction-integrated-document": Region(
        "B34",
        (2068, 11, 2219, 389),
        Control(
            _omit_conditions,
            "omit B and H2 around the second arrow",
            "漏画第二支箭头上下的 B 和 H2",
        ),
    ),
    "reaction-arrow-types": Region(
        "B29",
        (0, 510, 776, 674),
        Control(
            _widen_shafts, "increase shaft spacing to 4.5 line widths", "杆间距增至线宽的 4.5 倍"
        ),
    ),
    "reaction-equilibrium-left": Region("B29", (0, 600, 210, 674), _NARROW_HEADS),
    "reaction-equilibrium-right": Region("B29", (566, 510, 776, 600), _NARROW_HEADS),
}
