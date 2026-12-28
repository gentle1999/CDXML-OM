"""Collect issues in traversal order and wrap elements only for diagnostics."""

from __future__ import annotations

from collections.abc import Callable

from lxml import etree

from cdxml_om.core.models import CDXMLElement
from cdxml_om.validation import (
    ValidationCategory,
    ValidationIssue,
    ValidationReport,
    ValidationSeverity,
)

_CATEGORY_BY_CODE: dict[str, ValidationCategory] = {
    "unvalidated-parent": "structure",
    "invalid-parent": "structure",
    "child-cardinality": "structure",
    "invalid-child-order": "structure",
    "invalid-child-choice": "structure",
    "invalid-content-model": "structure",
    "duplicate-id": "references",
    "duplicate-local-id": "resources",
    "dangling-reference": "references",
    "ambiguous-reference": "references",
    "wrong-reference-target": "references",
    "dangling-resource-reference": "resources",
    "ambiguous-resource-reference": "resources",
    "invalid-resource-reference": "resources",
}


class Diagnostics:
    def __init__(self, wrap: Callable[[etree.Element], CDXMLElement]) -> None:
        self._wrap = wrap
        self._issues: list[ValidationIssue] = []

    def report(self) -> ValidationReport:
        return ValidationReport(tuple(self._issues))

    def add(
        self,
        code: str,
        message: str,
        element: etree.Element,
        property_id: str | None = None,
        *,
        severity: ValidationSeverity = "error",
        category: ValidationCategory | None = None,
    ) -> None:
        self._issues.append(
            ValidationIssue(
                code,
                message,
                self._wrap(element),
                property_id,
                severity,
                category if category is not None else _CATEGORY_BY_CODE.get(code, "schema"),
            )
        )
