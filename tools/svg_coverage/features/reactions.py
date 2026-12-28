"""Reaction drawings. The checks do not infer chemistry from scheme metadata."""

from .model import Feature

_ARROW = "//s:g[@data-cdxml-tag='arrow' and s:line and s:path]"
_EQUILIBRIUM = (
    "//arrow[@id='14638' and @ArrowShaftSpacing='300' and "
    "@ArrowheadHead='HalfLeft' and @ArrowheadTail='HalfLeft' and @ArrowheadType='Solid']"
)
_PAIR = "//s:g[@data-cdxml-id='14638' and @data-cdxml-tag='arrow']"
_PLUS = (
    "//s:g[@data-cdxml-tag='graphic' and count(s:line)=2 "
    "and s:line[1]/@y1=s:line[1]/@y2 and s:line[2]/@x1=s:line[2]/@x2 "
    "and (s:line[1]/@x1 + s:line[1]/@x2) div 2=s:line[2]/@x1 "
    "and (s:line[2]/@y1 + s:line[2]/@y2) div 2=s:line[1]/@y1]"
)

REACTIONS = (
    Feature(
        "reaction-single-step",
        "One arrow between two fragments",
        "两个片段之间的一支箭头",
        "//step[@ReactionStepArrows] and count(//fragment)=2",
        f"count({_ARROW})=1 and count(//s:g[@data-cdxml-tag='b'])=2",
    ),
    Feature(
        "reaction-multistep",
        "Two reaction arrows",
        "连续反应的两支箭头",
        "count(//step[@ReactionStepArrows])=2",
        f"count({_ARROW})=2",
    ),
    Feature(
        "reaction-multiple-reactants-products",
        "Two centered plus signs",
        "两侧各一个居中的加号",
        "//step[contains(@ReactionStepReactants,' ') and contains(@ReactionStepProducts,' ')]",
        f"count({_PLUS})=2 and {_ARROW}",
    ),
    Feature(
        "reaction-arrow-types",
        "Single and equilibrium arrows, lower pair",
        "普通箭头与平衡箭头，检查下方双箭头",
        f"{_EQUILIBRIUM} and count(//arrow)=2",
        "count(//s:g[@data-cdxml-id='14637']/*)=2 and "
        "not(//s:g[@data-cdxml-tag='graphic']) and "
        f"{_PAIR}[count(s:line)=2 and count(s:path)=2 and "
        "round(100 * (s:line[1]/@y1 - s:line[2]/@y1))=390]",
    ),
    Feature(
        "reaction-equilibrium-left",
        "Equilibrium arrow 14638, lower left half head",
        "平衡箭头 14638 的左下半箭头",
        f"{_EQUILIBRIUM}[@Head3D='120 165 0']",
        f"{_PAIR}/s:path[starts-with(@d,'M 118.05 166.3 L ') and contains(@d,' C ')]",
        group="reaction-arrow-types",
    ),
    Feature(
        "reaction-equilibrium-right",
        "Equilibrium arrow 14638, upper right half head",
        "平衡箭头 14638 的右上半箭头",
        f"{_EQUILIBRIUM}[@Tail3D='205 165 0']",
        f"{_PAIR}/s:path[starts-with(@d,'M 206.95 163.7 L ') and contains(@d,' C ')]",
        group="reaction-arrow-types",
    ),
    Feature(
        "reaction-objects-above-below-arrow",
        "A above and B below the arrow",
        "箭头上方 A 与下方 B",
        "//step[@ReactionStepObjectsAboveArrow and @ReactionStepObjectsBelowArrow]",
        f"//s:text[.='A']/@y < {_ARROW}/s:line/@y1 and //s:text[.='B']/@y > {_ARROW}/s:line/@y1",
    ),
    Feature(
        "reaction-atom-mapping",
        "Mapped reaction without added map numbers",
        "带映射的反应不额外显示编号",
        "//step[@ReactionStepAtomMap]",
        f"{_ARROW} and count(//s:text)=2 and count(//s:text[.='CH3'])=2",
    ),
    Feature(
        "reaction-pluses-and-arrows",
        "One centered plus and one arrow",
        "居中加号与一支箭头",
        "//graphic[@SymbolType='Plus'] and //arrow",
        f"count({_PLUS})=1 and count({_ARROW})=1",
    ),
    Feature(
        "reaction-branched-scheme",
        "Arrows diverging above and below",
        "上下分支箭头",
        "//step[1]/@ReactionStepReactants=//step[2]/@ReactionStepReactants",
        f"{_ARROW}/s:line[@y1<@y2] and {_ARROW}/s:line[@y1>@y2]",
    ),
    Feature(
        "reaction-stereo-change",
        "Solid and hashed wedges across the arrow",
        "箭头两侧的实心与虚线楔形键",
        "//b[@Display='WedgeBegin'] and //b[@Display='WedgedHashBegin'] and //step",
        f"{_ARROW} and count(//s:g[@data-cdxml-id='14642']/s:path)=1 and "
        "count(//s:g[@data-cdxml-id='14657']/s:path[@fill='#000000' and contains(@d,' Z')])=5",
    ),
    Feature(
        "reaction-integrated-document",
        "Plus, two arrows and condition labels",
        "加号、双箭头与条件文字",
        "count(//arrow)=2 and //graphic[@SymbolType='Plus'] and //step",
        f"{_PLUS} and count({_ARROW})=2 and //s:text[.='A'] and //s:text[.='B']",
    ),
)
