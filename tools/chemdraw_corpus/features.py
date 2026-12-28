"""Check observed XML features and validate the evidence for curated claims."""

from __future__ import annotations

from typing import Any, cast

from lxml import etree

from .records import FEATURE, CorpusError, exact_keys, mapping, string


def _observed_features(root: etree.Element) -> set[str]:
    elements = [element for element in root.iter() if isinstance(element.tag, str)]
    observed: set[str] = set()
    if any(element.tag == "fragment" for element in elements):
        observed.add("molecule")
    if any(element.tag == "n" and element.get("NodeType") == "ElementList" for element in elements):
        observed.add("query-atom")
    if any(
        element.tag == "n" and element.get("Charge") not in {None, "0", "+0", "-0"}
        for element in elements
    ):
        observed.add("formal-charge")
    if any(element.tag == "n" and "ImplicitHydrogens" in element.attrib for element in elements):
        observed.add("implicit-hydrogen")
    if any(element.tag == "s" for element in elements):
        observed.add("rich-text")
    if any(element.tag == "graphic" for element in elements):
        observed.add("graphic")
    if any(
        element.tag == "fonttable" and any(child.tag == "font" for child in element)
        for element in elements
    ):
        observed.add("font-table")
    if any(
        element.tag == "colortable" and any(child.tag == "color" for child in element)
        for element in elements
    ):
        observed.add("color-table")
    return observed


def check_features(entry: dict[str, Any], context: str, root: etree.Element) -> tuple[str, ...]:
    raw_features = entry["features"]
    if not isinstance(raw_features, list) or not raw_features:
        raise CorpusError(f"{context}.features must be a non-empty list")
    features: list[str] = []
    for feature in cast(list[object], raw_features):
        name = string(feature, f"{context}.features[]")
        if not FEATURE.fullmatch(name):
            raise CorpusError(f"{context}.features contains invalid feature id {name!r}")
        if name in features:
            raise CorpusError(f"{context}.features contains duplicate feature {name!r}")
        features.append(name)
    elements = [element for element in root.iter() if isinstance(element.tag, str)]
    observed_features = _observed_features(root)
    known_features = {
        "molecule",
        "query-atom",
        "formal-charge",
        "implicit-hydrogen",
        "rich-text",
        "graphic",
        "font-table",
        "color-table",
    }
    claimed_known = set(features) & known_features
    if claimed_known != observed_features:
        raise CorpusError(
            f"{context}.features must include exactly the built-in XML observations; "
            f"missing={sorted(observed_features - claimed_known)}, "
            f"unobserved={sorted(claimed_known - observed_features)}"
        )
    curated_features = set(features) - known_features
    raw_feature_evidence = mapping(entry["feature_evidence"], f"{context}.feature_evidence")
    if raw_feature_evidence.keys() != curated_features:
        raise CorpusError(
            f"{context}.feature_evidence keys must match curated feature labels "
            f"{sorted(curated_features)}"
        )
    for feature_name in sorted(curated_features):
        evidence_rows = raw_feature_evidence[feature_name]
        if not isinstance(evidence_rows, list) or not evidence_rows:
            raise CorpusError(f"{context}.feature_evidence.{feature_name} must be a non-empty list")
        for evidence_index, raw_evidence in enumerate(cast(list[object], evidence_rows)):
            evidence_context = f"{context}.feature_evidence.{feature_name}[{evidence_index}]"
            evidence = mapping(raw_evidence, evidence_context)
            exact_keys(evidence, {"tag", "attribute", "value", "description"}, evidence_context)
            tag = string(evidence["tag"], f"{evidence_context}.tag")
            attribute = string(
                evidence["attribute"], f"{evidence_context}.attribute", nullable=True
            )
            value = string(evidence["value"], f"{evidence_context}.value", nullable=True)
            string(evidence["description"], f"{evidence_context}.description")
            if (attribute is None) != (value is None):
                raise CorpusError(
                    f"{evidence_context} attribute and value must both be set or null"
                )
            if not any(
                element.tag == tag and (attribute is None or element.get(attribute) == value)
                for element in elements
            ):
                raise CorpusError(f"{evidence_context} does not match any XML element")

    return tuple(features)
