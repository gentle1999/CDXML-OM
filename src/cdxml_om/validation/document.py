"""Run structural and property checks once, then resolve the collected links."""

from __future__ import annotations

from collections.abc import Callable

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om._generated._metadata.types import ObjectMetadata
from cdxml_om.core.codecs import decode_property_value
from cdxml_om.core.errors import CodecError
from cdxml_om.core.models import CDXMLElement
from cdxml_om.core.schema.attributes import codec_context, read_property_value
from cdxml_om.core.schema.bindings import root_error, spec_id_for
from cdxml_om.validation import ValidationReport

from .diagnostics import Diagnostics
from .links import ValidationLinks
from .structure import check_content, check_parent


def _properties(
    out: Diagnostics, links: ValidationLinks, element: etree.Element, metadata: ObjectMetadata
) -> None:
    for prop_id, prop in metadata.properties.items():
        try:
            raw_value = read_property_value(element, prop, prop_id)
        except CodecError as exc:
            out.add("conflicting-property-alias", str(exc), element, prop_id)
            continue
        decoded: object = None
        if raw_value is None:
            if prop.required and prop.default is None:
                out.add(
                    "missing-required-property",
                    f"required XML attribute {prop.xml_name!r} is missing",
                    element,
                    prop_id,
                )
            if not prop.required and prop.default is None:
                continue
        else:
            try:
                decoded = decode_property_value(
                    prop_id, raw_value, context_attributes=codec_context(element, prop)
                )
            except CodecError as exc:
                out.add("invalid-value", str(exc), element, prop_id)
        links.observe(element, metadata, prop_id, prop, decoded)


def validate_tree(
    tree: etree.ElementTree, wrap: Callable[[etree.Element], CDXMLElement]
) -> ValidationReport:
    """Use only the current XML and a wrapper factory, never the editor's indexes."""
    root = tree.getroot()
    out = Diagnostics(wrap)
    links = ValidationLinks(root, out)
    if error := root_error(root):
        out.add("invalid-root", error, root, category="document")
    for element in tree.iter():
        spec = spec_id_for(element)
        if spec is None:
            continue
        metadata = OBJECT_METADATA[spec]
        links.tables.observe(element, spec)
        check_parent(out, root, element, metadata)
        _properties(out, links, element, metadata)
        check_content(out, element, metadata)
    links.check()
    return out.report()
