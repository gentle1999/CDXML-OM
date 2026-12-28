"""Partial XML indicators for the acquisition checklist, never semantic verdicts.

These XPath expressions are local constants. They flag conspicuous omissions for
review without treating visual similarity or a matching tag as proof of coverage.
"""

from __future__ import annotations

STEP = "//step[@ReactionStepReactants and @ReactionStepProducts and @ReactionStepArrows]"
MAP = "//step[@ReactionStepAtomMap or @ReactionStepAtomMapManual or @ReactionStepAtomMapAuto]"
TWO_STEPS = f"count({STEP}) >= 2"
# ChemDraw 25.5 can reconstruct a reaction plus from a symbol on the canvas.
# A symbol is only a hint. Verify membership in the reopened application's step.
PLUS = f"({STEP}[@ReactionStepPlusses] or ({STEP} and //graphic[@SymbolType='Plus']))"
# A printed sheet and an XML page have different boundaries. Ignore table cells.
SHEETS = "(sum(@WidthPages) + not(@WidthPages)) * (sum(@HeightPages) + not(@HeightPages))"
RESOURCES = ".//s[@font] and .//*[@color] and .//b[@B and @E]"
CROSSED_DOUBLE = "//b[@Order='2' and @Display='Wavy']"
TARGETS = {
    "stereo-wedge-bond": "//b[@Display='WedgeBegin' or @Display='WedgeEnd']",
    "stereo-hash-bond": "//b[starts-with(@Display,'WedgedHash') or @Display='Hash']",
    "stereo-rs-labels": "//n[@AS='R'] and //n[@AS='S']",
    "stereo-ez-double-bonds": "count(//fragment[b[@Order='2']]) >= 2",
    "reaction-single-step": STEP,
    "reaction-multiple-reactants-products": (
        STEP + "[contains(normalize-space(@ReactionStepReactants),' ')"
        " and contains(normalize-space(@ReactionStepProducts),' ')]"
    ),
    "reaction-pluses-and-arrows": PLUS,
    "document-multiple-pages": f"count(/CDXML/page) >= 3 or /CDXML/page[{SHEETS} >= 3]",
    "document-nested-groups": "//group/group",
    "document-rich-text-runs": "//t[s[2]]",
    "document-font-table": (
        "count(//font[@id=//s/@font or @id=//t/@LabelFont or @id=//n/@LabelFont]) >= 2"
    ),
    "document-color-table": (
        "//colortable/color and //*[@color>3 and @color != (//*[@color>3])[1]/@color]"
    ),
    "mol-query-bond-order": "//b[contains(normalize-space(@Order),' ')]",
    "mol-coordinate-ring-system": "//fragment[count(b) > count(n) and n[@p]]",
    "stereo-crossed-double-bond": CROSSED_DOUBLE,
    "stereo-enhanced-abs": "//n[@EnhancedStereoType='Absolute']",
    "stereo-enhanced-and": "count(//n[@EnhancedStereoType='And' and @EnhancedStereoGroupNum]) >= 2",
    "stereo-enhanced-or": "count(//n[@EnhancedStereoType='Or' and @EnhancedStereoGroupNum]) >= 2",
    "stereo-undefined-center": "//n[@AS='U' or @AS='u' or @AS='?' or not(@AS)]",
    "bond-single-double-triple": (
        "//b[not(@Order) or @Order='1'] and //b[@Order='2'] and //b[@Order='3']"
    ),
    "bond-aromatic": "//b[@Order='1.5']",
    "bond-dative": "//b[@Order='dative']",
    "bond-ionic": "//b[@Order='ionic']",
    "bond-hydrogen": "//b[@Order='hydrogen']",
    "bond-three-center": "//b[@Order='threecenter']",
    "bond-wavy": "//b[@Display='Wavy' and (not(@Order) or @Order='1')]",
    "bond-crossed": CROSSED_DOUBLE,
    "reaction-multistep": TWO_STEPS,
    "reaction-arrow-types": "count(//arrow | //graphic[@ArrowType]) >= 2",
    "reaction-objects-above-below-arrow": (
        STEP + "[@ReactionStepObjectsAboveArrow and @ReactionStepObjectsBelowArrow]"
    ),
    "reaction-atom-mapping": MAP,
    "reaction-branched-scheme": TWO_STEPS,
    "reaction-stereo-change": STEP + " and (//n[@AS or @RxnStereo] or //b[@Display or @BS])",
    "reaction-integrated-document": f"{TWO_STEPS} and {MAP} and {PLUS} and //t",
    "document-graphics": "//graphic[@GraphicType != (//graphic)[1]/@GraphicType]",
    "document-curves": "count(//curve) >= 2",
    "document-tables": "//table[count(page[.//s[normalize-space()]]) >= 4]",
    "document-annotations": "//annotation",
    "document-object-tags": "count(//objecttag) >= 2",
    "document-embedded-image": "//embeddedobject",
    "document-rotated-text": "//t[@RotationAngle and number(@RotationAngle) != 0]",
    "document-crossing-bonds": "//b[@CrossingBonds or @CrossingBondss]",
    "document-molecule-reaction-integration": (
        "count(//fragment) >= 2 and (//arrow or //graphic[@ArrowType]) and //graphic"
        " and //annotation and //t"
    ),
    "document-multipage-resource-references": (
        f"count(/CDXML/page[{RESOURCES}]) >= 2 or /CDXML/page[{SHEETS} >= 2 and {RESOURCES}]"
    ),
    "advanced-polymer-brackets": (
        "//bracketedgroup[@BracketUsage='SRU' and @BracketedObjectIDs and bracketattachment]"
    ),
    "advanced-tlc-plate": "//tlcplate[count(tlclane[tlcspot]) >= 2]",
    "advanced-spectrum": "//spectrum[normalize-space(text())]",
    "advanced-bio-shape-pathway": "count(//bioshape) >= 2",
    "advanced-plasmid-map": "//plasmidmap[plasmidregion and .//plasmidmarker]",
}
