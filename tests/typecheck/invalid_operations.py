"""These lines must each produce an error in both supported type checkers."""

# pyright: reportUnnecessaryTypeIgnoreComment=error

from cdxml_om import Bond, CDXMLDocument, Font, Fragment, Graphic, Node, Page, ReactionStep, Text


def rejected_calls(document: CDXMLDocument, fragment: Fragment, node: Node) -> None:
    node.id = 77  # type: ignore[assignment]
    document.texts.create()  # type: ignore[attr-defined]
    _ = document.schemes  # type: ignore[attr-defined]
    document.groups.remove(document.groups[0])  # type: ignore[attr-defined]
    fragment.nodes.create(misspelled_position=(1, 2))  # type: ignore[call-arg]
    fragment.bonds.create(begin=3, end="four")  # type: ignore[arg-type]
    fragment.bonds.create()  # type: ignore[call-arg]
    fragment.bonds.create_many([{"begin": node}])  # type: ignore[typeddict-item]
    fragment.nodes.create_many([{"bad": 1}])  # type: ignore[typeddict-unknown-key]


def rejected_assignments(node: Node, bond: Bond, font: Font, step: ReactionStep) -> None:
    node.position = (1, 2, 3)  # type: ignore[assignment]
    node.position = "1 2"  # type: ignore[assignment]
    node.bond_ordering = [node]  # type: ignore[list-item]
    bond.order = "2"  # type: ignore[assignment]
    bond.begin = None  # type: ignore[assignment]
    font.id = None  # type: ignore[assignment]
    step.reactants = [None]  # type: ignore[list-item]
    step.reactants = iter([node])  # type: ignore[assignment]


def rejected_symbolic_strings(page: Page, node: Node, graphic: Graphic, text: Text) -> None:
    graphic.rectangle_type = "Filled"  # type: ignore[assignment]
    graphic.oval_type = ""  # type: ignore[assignment]
    text.line_height = "auto"  # type: ignore[assignment]
    text.caption_line_height = "variable"  # type: ignore[assignment]
    node.enhanced_stereo_type = "And"  # type: ignore[assignment]
    page.graphics.create(oval_type="Circle")  # type: ignore[arg-type]
    page.texts.create_many([{"label_line_height": "auto"}])  # type: ignore[typeddict-item]
