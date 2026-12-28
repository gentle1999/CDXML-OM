"""Map retained direct XML content to canonical DTD content-model tokens."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated.schema_registry import OBJECT_BY_XML_TAG
from cdxml_om.core.content_model import PCDATA_TOKEN, ContentModel
from cdxml_om.core.schema.bindings import canonical_xml_tag


def _element_names(model: ContentModel) -> frozenset[str]:
    names: set[str] = set()
    if model.kind == "element" and model.name is not None:
        names.add(model.name)
    for child in model.children:
        names.update(_element_names(child))
    return frozenset(names)


def _element_order(model: ContentModel) -> tuple[str, ...]:
    symbols: list[str] = []

    def visit(node: ContentModel) -> None:
        if node.kind == "element" and node.name is not None:
            if node.name not in symbols:
                symbols.append(node.name)
        elif node.kind == "pcdata" and PCDATA_TOKEN not in symbols:
            symbols.append(PCDATA_TOKEN)
        for child in node.children:
            visit(child)

    visit(model)
    return tuple(symbols)


_SOURCE_CONTENT_TAGS = frozenset(
    name
    for metadata in OBJECT_METADATA.values()
    if metadata.content_model is not None
    for name in _element_names(metadata.content_model)
)
_KNOWN_CONTENT_TAGS = _SOURCE_CONTENT_TAGS | frozenset(OBJECT_BY_XML_TAG)


@cache
def _contains_pcdata(model: ContentModel) -> bool:
    return model.kind == "pcdata" or any(_contains_pcdata(child) for child in model.children)


@dataclass(frozen=True, slots=True)
class ContentTokens:
    """Ordered model tokens and anchors for element insertion gaps."""

    tokens: tuple[str, ...]
    element_at_token: tuple[tuple[int, etree.Element], ...]

    def insertion_index(self, parent: etree.Element, gap: int) -> int | None:
        """Map a token gap to an lxml child index without moving existing content."""
        if gap < 0 or gap > len(self.tokens):
            return None
        if gap == len(self.tokens):
            return len(parent)
        for token_index, element in self.element_at_token:
            if token_index == gap:
                try:
                    return parent.index(element)
                except ValueError:
                    return None
        # A gap inside a retained text run cannot be represented by lxml child
        # insertion without rewriting that text, which this layer never does.
        return None


def content_tokens(element: etree.Element, model: ContentModel) -> ContentTokens:
    """Return known direct children and significant direct PCDATA in XML order.

    Extension elements and namespaced tags that have no source/generated
    declaration are deliberately opaque. Comments and processing instructions
    are likewise ignored as child symbols. Direct text tails participate as
    PCDATA when the model admits text, and significant text is retained as an
    invalid token for element-only models; formatting-only whitespace is
    ignored for element-only content.
    """
    tokens: list[str] = []
    anchors: list[tuple[int, etree.Element]] = []
    mixed = _contains_pcdata(model)

    def add_text(value: str | None) -> None:
        if value is None or not value:
            return
        if mixed or value.strip():
            tokens.append(PCDATA_TOKEN)

    add_text(element.text)
    for child in element:
        if (
            isinstance(child.tag, str)
            and (tag := canonical_xml_tag(child.tag)) in _KNOWN_CONTENT_TAGS
        ):
            anchors.append((len(tokens), child))
            tokens.append(tag)
        add_text(child.tail)
    return ContentTokens(tuple(tokens), tuple(anchors))


def content_model_element_names(model: ContentModel) -> frozenset[str]:
    """Return declared child symbols from a generated recursive model."""
    return _element_names(model)


def classify_content_model_failure(model: ContentModel, tokens: tuple[str, ...]) -> str:
    """Choose a conservative structure issue code for a rejected token stream."""
    names = content_model_element_names(model)
    if any(token != PCDATA_TOKEN and token not in names for token in tokens):
        return "invalid-child-choice"
    if PCDATA_TOKEN in tokens and not _contains_pcdata(model):
        return "invalid-child-choice"

    rank = {name: index for index, name in enumerate(_element_order(model))}
    if model.accepts(tuple(sorted(tokens, key=rank.__getitem__))):
        return "invalid-child-order"

    def has_exclusive_choice(node: ContentModel) -> bool:
        if node.kind == "or" and node.occurrence == "once":
            occupied = 0
            for branch in node.children:
                branch_symbols = set(_element_names(branch))
                if _contains_pcdata(branch):
                    branch_symbols.add(PCDATA_TOKEN)
                if set(tokens).intersection(branch_symbols):
                    occupied += 1
            if occupied > 1:
                return True
        return any(has_exclusive_choice(child) for child in node.children)

    if has_exclusive_choice(model):
        return "invalid-child-choice"
    return "invalid-content-model"


__all__ = [
    "ContentTokens",
    "classify_content_model_failure",
    "content_model_element_names",
    "content_tokens",
]
