"""Check the owner, child counts and DTD content of each modeled element."""

from __future__ import annotations

from collections import Counter

from lxml import etree

from cdxml_om._generated._metadata.types import ObjectMetadata
from cdxml_om.core.schema.bindings import SPEC_ID_BY_XML_TAG, spec_id_for
from cdxml_om.core.schema.content import classify_content_model_failure, content_tokens

from .diagnostics import Diagnostics


def check_parent(
    out: Diagnostics, root: etree.Element, element: etree.Element, metadata: ObjectMetadata
) -> None:
    parent = element.getparent()
    parent_spec_id: str | None = None
    if parent is not None and isinstance(parent.tag, str):
        if parent.tag in SPEC_ID_BY_XML_TAG:
            parent_spec_id = SPEC_ID_BY_XML_TAG[parent.tag]
        elif parent.tag == "CDXML":
            parent_spec_id = "$document"
    if element is not root:
        if parent is not None and parent_spec_id is None:
            out.add(
                "unvalidated-parent",
                "parent tag is not modeled; its child constraints are not validated",
                element,
                severity="warning",
            )
        elif parent_spec_id not in metadata.allowed_parents:
            out.add(
                "invalid-parent",
                f"{metadata.python_name} is not allowed beneath "
                f"{parent_spec_id or 'an unknown element'}",
                element,
            )


def check_content(out: Diagnostics, element: etree.Element, metadata: ObjectMetadata) -> None:
    counts: dict[str | None, int] = (
        Counter(spec_id_for(child) for child in element) if len(element) else {}
    )
    for child_spec in metadata.children:
        actual_children = counts.get(child_spec.object_type, 0)
        if actual_children < child_spec.min_occurs or (
            child_spec.max_occurs is not None and actual_children > child_spec.max_occurs
        ):
            upper_bound = (
                child_spec.max_occurs if child_spec.max_occurs is not None else "unbounded"
            )
            out.add(
                "child-cardinality",
                f"{metadata.python_name}.{child_spec.collection_name} contains "
                f"{actual_children}; expected {child_spec.min_occurs}.."
                f"{upper_bound}",
                element,
            )

    if metadata.content_model is not None:
        content = content_tokens(element, metadata.content_model)
        if not metadata.content_model.accepts(content.tokens):
            code = classify_content_model_failure(metadata.content_model, content.tokens)
            out.add(
                code,
                f"{metadata.python_name} direct content does not match its DTD content model",
                element,
            )
