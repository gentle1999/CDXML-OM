"""Keep a simple automatic elemental label in step with its atom."""

from __future__ import annotations

from dataclasses import dataclass

from cdxml_om._generated.models import Node, Text, TextRun
from cdxml_om.core.errors import CodecError, ReferenceResolutionError
from cdxml_om.core.models import unwrap
from cdxml_om.geometry.text.styles import elemental_text, styles
from cdxml_om.geometry.visibility import label_charge, visible

from .transaction import MutationPlan


def _formula(node: Node) -> str | None:
    formula = elemental_text(node)
    if not formula or node.isotope or node.generic_nickname or node.element_list:
        return None
    charge = label_charge(node)
    if abs(charge) > 1:
        return None
    if charge:
        return formula + ("+" if charge > 0 else "−")
    return formula


@dataclass(frozen=True, slots=True)
class ChemicalLabel:
    node: Node
    text: Text
    run: TextRun
    previous: str

    @classmethod
    def capture(cls, node: Node, property_id: str) -> ChemicalLabel | None:
        if property_id not in (
            Node.element.property_id,
            Node.num_hydrogens.property_id,
            Node.charge.property_id,
        ):
            return None
        try:
            return cls._match(node)
        except (CodecError, ReferenceResolutionError):
            # An unrelated bad attribute must not prevent a manual repair.
            return None

    @classmethod
    def _match(cls, node: Node) -> ChemicalLabel | None:
        if not node.needs_clean or len(node.texts) != 1 or not visible(node):
            return None
        text = node.texts[0]
        if not visible(text) or text.rotation_angle or text.line_starts or len(text.runs) != 1:
            return None
        run, style = next(styles(text, node))
        if len(unwrap(run)):
            # Never rewrite comments, opaque children or their tails.
            return None
        if style.face & 96 != 96 or run.content.replace("-", "−") != _formula(node):
            return None
        return cls(node, text, run, run.content)

    def stage(self, plan: MutationPlan) -> None:
        plan.text(unwrap(self.run), self._content, clear_tails=False)

    def _content(self) -> str:
        """Read the validated, effective atom value after the primary edit."""
        value = _formula(self.node)
        if value is None:
            return self.previous
        return value.replace("−", "-") if self.previous.endswith("-") else value
