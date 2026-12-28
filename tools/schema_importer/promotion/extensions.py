"""Apply verified SDK-only XML properties and reviewed case variants."""

from __future__ import annotations

from typing import cast

from tools.schema_importer.errors import ImporterError
from tools.schema_importer.promotion.catalog import PropertyCatalog
from tools.schema_importer.promotion.inventory import Inventory
from tools.schema_importer.promotion.policy import FieldPolicy, check_cdx, set_codec
from tools.schema_importer.promotion.records import (
    EVIDENCE_PATH,
    OVERRIDES_PATH,
    Pair,
    Row,
    merge_property_provenance,
    owners_of,
    provenance_entries,
    raw_rows,
    tag_key,
)
from tools.schema_importer.promotion.sdk import sdk_extra_fact


def _add_sdk_case_aliases(source: Inventory, catalog: PropertyCatalog) -> None:
    overrides = source.overrides
    alias_rows = raw_rows(
        overrides.get("sdk_xml_attribute_aliases", []), "sdk_xml_attribute_aliases"
    )
    by_key = {
        tag_key(cast(str, row.get("owner_xml_name")), cast(str, row.get("xml_name"))): row
        for row in source.sdk_only
        if row.get("classification") == "case_variant_of_dtd_xml_attribute"
    }
    if len(alias_rows) != 3 or len(by_key) != 3:
        raise ImporterError(
            "FULL_SCHEMA_SDK_ALIAS",
            "the pinned SDK evidence and explicit alias policy must cover "
            "three curve spelling variants",
            str(EVIDENCE_PATH),
        )
    seen: set[str] = set()
    for alias in alias_rows:
        owner = alias.get("owner_xml_name")
        xml_name = alias.get("xml_name")
        canonical_name = alias.get("canonical_xml_name")
        cdx_id = alias.get("cdx_id")
        constant = alias.get("cdx_constant")
        if (
            not isinstance(owner, str)
            or not isinstance(xml_name, str)
            or not isinstance(canonical_name, str)
            or type(cdx_id) is not int
            or not isinstance(constant, str)
        ):
            raise ImporterError(
                "FULL_SCHEMA_SDK_ALIAS", "malformed explicit SDK alias mapping", str(OVERRIDES_PATH)
            )
        key = tag_key(owner, xml_name)
        if key in seen or key not in by_key:
            raise ImporterError(
                "FULL_SCHEMA_SDK_ALIAS",
                f"unexpected or duplicate SDK alias {key!r}",
                str(OVERRIDES_PATH),
            )
        seen.add(key)
        evidence = by_key[key]
        sdk_type, evidence_id, evidence_constant, source_id, locator = sdk_extra_fact(evidence)
        if evidence_id != cdx_id or evidence_constant != constant:
            raise ImporterError(
                "FULL_SCHEMA_SDK_ALIAS", f"SDK alias facts changed for {key!r}", str(EVIDENCE_PATH)
            )
        prop = catalog.bindings.get((owner, canonical_name))
        if prop is None or prop.get("cdx_id") != cdx_id or prop.get("cdx_constant") != constant:
            raise ImporterError(
                "FULL_SCHEMA_SDK_ALIAS",
                f"canonical DTD property does not match the SDK alias for {key!r}",
                str(OVERRIDES_PATH),
            )
        if prop.get("enum") is None:
            raise ImporterError(
                "FULL_SCHEMA_SDK_ALIAS",
                f"case alias {key!r} must reuse the DTD enum",
                str(OVERRIDES_PATH),
            )
        if owners_of(prop) != [source.tag_to_id[owner]]:
            raise ImporterError(
                "FULL_SCHEMA_SDK_ALIAS",
                f"case alias {key!r} must be scoped to its exact XML owner",
                str(OVERRIDES_PATH),
            )
        with catalog.revise((owner, canonical_name), prop):
            aliases_raw = prop.get("xml_aliases", [])
            aliases = cast(list[str], aliases_raw) if isinstance(aliases_raw, list) else []
            if xml_name not in aliases:
                aliases.append(xml_name)
            prop["xml_aliases"] = aliases
            merge_property_provenance(
                prop,
                [
                    {
                        "source": source_id,
                        "locator": (
                            f"{locator}: {xml_name} / {constant} / 0x{cdx_id:04X} ({sdk_type})"
                        ),
                    }
                ],
            )


def _extension_key(extension: Row, source: Inventory) -> Pair:
    raw_owner = extension.get("owner_xml_name")
    raw_xml_name = extension.get("xml_name")
    if (
        not isinstance(raw_owner, str)
        or raw_owner not in source.tag_to_id
        or not isinstance(raw_xml_name, str)
    ):
        raise ImporterError(
            "FULL_SCHEMA_SDK_EXTRA",
            "SDK-only XML property has an unknown owner",
            str(EVIDENCE_PATH),
        )
    owner = raw_owner
    xml_name = raw_xml_name
    if (owner, xml_name) in source.keys:
        raise ImporterError(
            "FULL_SCHEMA_SDK_EXTRA",
            f"SDK-only field {owner}@{xml_name} is already declared in the DTD inventory",
            str(EVIDENCE_PATH),
        )
    return owner, xml_name


def _extension_candidate(extension: Row, policy: FieldPolicy, object_id: str) -> Row:
    owner, xml_name = policy.key
    sdk_type, cdx_id, cdx_constant, sdk_source_id, sdk_locator = sdk_extra_fact(extension)
    inferred = policy.infer(sdk_type)
    if inferred.reference is not None or inferred.enumeration or inferred.many:
        raise ImporterError(
            "FULL_SCHEMA_SDK_EXTRA",
            f"SDK-only field {owner}@{xml_name} needs an explicit richer mapping override",
            str(OVERRIDES_PATH),
        )
    provenance = [
        {
            "source": sdk_source_id,
            "locator": (
                f"{sdk_locator}: {xml_name} / {cdx_constant} / 0x{cdx_id:04X} ({sdk_type})"
            ),
        },
        {
            "source": "revvity_dtd",
            "locator": f"Pinned DTD has no declared {owner}@{xml_name} attribute pair",
        },
    ]
    for rule in (policy.family, policy.measurement):
        if rule:
            provenance.extend(provenance_entries(rule.get("provenance")))
    candidate: Row = {
        "id": f"sdk.{owner}.{policy.field_name}",
        "owners": [object_id],
        "name": policy.field_name,
        "xml_name": xml_name,
        "datatype": inferred.datatype,
        "cdx_id": cdx_id,
        "cdx_constant": cdx_constant,
        "status": "known",
        "provenance": provenance,
    }
    set_codec(candidate, inferred.codec)
    return candidate


def promote_extensions(source: Inventory, catalog: PropertyCatalog) -> None:
    for extension in source.extensions:
        key = _extension_key(extension, source)
        policy = FieldPolicy.resolve(source, key)
        candidate = _extension_candidate(extension, policy, source.tag_to_id[key[0]])
        prior = catalog.existing(key)
        if prior is None:
            catalog.add(key, candidate)
        else:
            with catalog.revise(key, prior):
                check_cdx(
                    prior, key, cast(int, candidate["cdx_id"]), cast(str, candidate["cdx_constant"])
                )
                prior["datatype"] = candidate["datatype"]
                prior.pop("codec", None)
                if "codec" in candidate:
                    prior["codec"] = candidate["codec"]
                merge_property_provenance(prior, candidate.get("provenance", []))
    _add_sdk_case_aliases(source, catalog)
