"""Select exact, case-variant and shared SDK facts with stable source attribution."""

from __future__ import annotations

from collections import defaultdict
from typing import NamedTuple, cast

from tools.schema_importer.errors import ImporterError
from tools.schema_importer.promotion.records import EVIDENCE_PATH, Row, source_ref


class SdkFact(NamedTuple):
    datatype: str | None
    cdx_id: int | None
    constant: str | None
    source: str | None
    locator: str | None


def _read_fact(first: Row) -> SdkFact:
    sdk_type = first.get("sdk_type")
    cdx_id = first.get("cdx_id")
    constant = first.get("cdx_constant")
    source_raw = first.get("source")
    source = source_ref(cast(Row, source_raw)) if isinstance(source_raw, dict) else None
    return SdkFact(
        sdk_type if isinstance(sdk_type, str) else None,
        cdx_id if type(cdx_id) is int else None,
        constant if isinstance(constant, str) else None,
        source["source"] if source is not None else None,
        source["locator"] if source is not None else None,
    )


def sdk_fact(
    pair: Row,
    global_facts: dict[str, SdkFact] | None = None,
) -> SdkFact:
    matches = pair.get("sdk_matches")
    if isinstance(matches, list) and matches:
        first = cast(Row, matches[0])
    else:
        variants = pair.get("sdk_case_variant_matches")
        first = cast(Row, variants[0]) if isinstance(variants, list) and variants else {}
    if not first and global_facts is not None:
        inherited = global_facts.get(cast(str, pair.get("xml_name", "")))
        if inherited is not None:
            return inherited
    return _read_fact(first)


def sdk_extra_fact(row: Row) -> tuple[str, int, str, str, str]:
    raw_facts = row.get("sdk_facts")
    if not isinstance(raw_facts, list) or len(cast(list[object], raw_facts)) != 1:
        raise ImporterError(
            "FULL_SCHEMA_SDK_EXTRA",
            f"expected exactly one SDK fact for {row.get('owner_xml_name')}@{row.get('xml_name')}",
            str(EVIDENCE_PATH),
        )
    fact = cast(Row, cast(list[object], raw_facts)[0])
    sdk_type, cdx_id, constant, source, locator = _read_fact(fact)
    if sdk_type is None or cdx_id is None or constant is None or not source or not locator:
        raise ImporterError(
            "FULL_SCHEMA_SDK_EXTRA",
            f"SDK fact is incomplete for {row.get('owner_xml_name')}@{row.get('xml_name')}",
            str(EVIDENCE_PATH),
        )
    return sdk_type, cdx_id, constant, source, locator


def global_sdk_facts(
    pairs: list[Row],
) -> dict[str, SdkFact]:
    """Reuse an exact SDK property spelling only when its mapping is unique."""
    candidates: dict[str, set[SdkFact]] = defaultdict(set)
    for pair in pairs:
        matches = pair.get("sdk_matches")
        if not isinstance(matches, list) or not matches:
            continue
        first = cast(Row, matches[0])
        fact = _read_fact(first)
        if fact.datatype is not None and fact.cdx_id is not None and fact.constant is not None:
            candidates[cast(str, pair["xml_name"])].add(fact)
    result: dict[str, SdkFact] = {}
    for xml_name, values in candidates.items():
        if len({(item.datatype, item.cdx_id, item.constant) for item in values}) == 1:
            result[xml_name] = min(values, key=lambda item: (item.source or "", item.locator or ""))
    return result


def object_sdk_identifiers(tag: str, sdk: Row) -> tuple[int | None, str | None]:
    if sdk.get("namespace") != "object":
        return None, None

    raw_cdx_id = sdk.get("cdx_id")
    raw_cdx_constant = sdk.get("cdx_constant")
    if raw_cdx_id is not None and type(raw_cdx_id) is not int:
        raise ImporterError(
            "FULL_SCHEMA_OBJECT_MAPPING",
            f"SDK object ID for {tag!r} must be an integer or null",
            str(EVIDENCE_PATH),
        )
    if raw_cdx_constant is not None and not isinstance(raw_cdx_constant, str):
        raise ImporterError(
            "FULL_SCHEMA_OBJECT_MAPPING",
            f"SDK object constant for {tag!r} must be text or null",
            str(EVIDENCE_PATH),
        )
    return raw_cdx_id, raw_cdx_constant
