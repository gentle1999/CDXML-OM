"""Evaluate component inheritance from typed logical inputs, before measuring any ink."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TypeAlias

from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.coordinates.inputs import Fact, Initial, InitialParameter, Unreadable
from cdxml_om.geometry.operations.controls.dependencies import Inheritance, PairedHandles
from cdxml_om.geometry.operations.local import LocalControl

Facts: TypeAlias = Mapping[str, Fact]


def present(facts: Facts, key: str) -> bool:
    fact = facts.get(key)
    return isinstance(fact, Unreadable) or (fact is not None and fact.explicit)


@dataclass(frozen=True, slots=True)
class SourcePolicy:
    """Imported geometry and later local edits share the same projection limits."""

    declaration: Inheritance
    pair: PairedHandles | None

    @classmethod
    def compile(cls, model: type[CDXMLElement], spec: Inheritance) -> SourcePolicy:
        handles = spec.paired_handles
        return cls(spec, handles if handles and handles.model is model else None)

    def framed(self, facts: Facts) -> bool:
        frame = self.declaration.fixed_frame
        if frame is None or not present(facts, frame.property_id):
            return False
        if pair := self.pair:
            selector = facts.get(pair.selector)
            if isinstance(selector, InitialParameter) and selector.value in pair.choices:
                return all(present(facts, slot.property_id) for slot in pair.endpoints)
        return True

    def stationary(self, facts: Facts) -> bool:
        return any(
            isinstance(fact := facts.get(slot.property_id), Initial)
            and fact.explicit
            and fact.value == value
            for slot, value in self.declaration.stationary
        )

    def valid(self, facts: Facts) -> bool:
        """Damaged controls stay lossless and enter the ordinary diagnostic path."""
        for slot in self.declaration.slots:
            fact = facts.get(slot.property_id)
            if isinstance(fact, Unreadable):
                return False
            if fact is None or not fact.explicit:
                if slot is self.declaration.required:
                    return False
            elif not isinstance(fact, Initial) or not LocalControl(fact.value).bounded:
                return False
        return True
