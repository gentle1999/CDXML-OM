"""Canonical provenance source registry."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit


@dataclass(frozen=True, slots=True)
class Source:
    id: str
    uri: str


SOURCES = {
    "sdk_objects": Source(
        "sdk_objects", "https://chemapps.stolaf.edu/iupac/cdx/sdk/AllCDXObjects.htm"
    ),
    "sdk_document": Source(
        "sdk_document", "https://chemapps.stolaf.edu/iupac/cdx/sdk/Document.htm"
    ),
    "sdk_object_id": Source(
        "sdk_object_id",
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/DataType/CDXObjectID.htm",
    ),
    "sdk_coordinates": Source(
        "sdk_coordinates",
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/DataType/CDXCoordinates.htm",
    ),
    "sdk_intro": Source(
        "sdk_intro", "https://iupac.github.io/IUPAC-FAIRSpec/cdx_sdk/IntroCDXML.htm"
    ),
    "sdk_fragment": Source(
        "sdk_fragment", "https://chemapps.stolaf.edu/iupac/cdx/sdk/Fragment.htm"
    ),
    "sdk_node": Source("sdk_node", "https://chemapps.stolaf.edu/iupac/cdx/sdk/Node.htm"),
    "sdk_bond": Source("sdk_bond", "https://chemapps.stolaf.edu/iupac/cdx/sdk/Bond.htm"),
    "sdk_cdxml_represents_property": Source(
        "sdk_cdxml_represents_property",
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/DataType/CDXRepresentsProperty.htm",
    ),
    "sdk_line_height_property": Source(
        "sdk_line_height_property",
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/properties/LineHeight.htm",
    ),
    "sdk_label_line_height_property": Source(
        "sdk_label_line_height_property",
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/properties/LabelLineHeight.htm",
    ),
    "sdk_caption_line_height_property": Source(
        "sdk_caption_line_height_property",
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/properties/CaptionLineHeight.htm",
    ),
    "sdk_bond_order": Source(
        "sdk_bond_order",
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/properties/Bond_Order.htm",
    ),
    "sdk_font_charset_xml": Source(
        "sdk_font_charset_xml",
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/DataType/CDXFontTable.htm",
    ),
    "sdk_node_element": Source(
        "sdk_node_element",
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/properties/Node_Element.htm",
    ),
    "sdk_atom_charge": Source(
        "sdk_atom_charge",
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/properties/Atom_Charge.htm",
    ),
    "sdk_atom_isotope": Source(
        "sdk_atom_isotope",
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/properties/Atom_Isotope.htm",
    ),
    "sdk_bond_display": Source(
        "sdk_bond_display",
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/properties/Bond_Display.htm",
    ),
    "sdk_group": Source("sdk_group", "https://chemapps.stolaf.edu/iupac/cdx/sdk/Group.htm"),
    "sdk_text": Source("sdk_text", "https://chemapps.stolaf.edu/iupac/cdx/sdk/Text.htm"),
    "sdk_graphic": Source("sdk_graphic", "https://chemapps.stolaf.edu/iupac/cdx/sdk/Graphic.htm"),
    "sdk_arrow": Source("sdk_arrow", "https://chemapps.stolaf.edu/iupac/cdx/sdk/Arrow.htm"),
    "sdk_scheme": Source(
        "sdk_scheme", "https://chemapps.stolaf.edu/iupac/cdx/sdk/ReactionScheme.htm"
    ),
    "sdk_step": Source("sdk_step", "https://chemapps.stolaf.edu/iupac/cdx/sdk/ReactionStep.htm"),
    "sdk_font": Source("sdk_font", "https://chemapps.stolaf.edu/iupac/cdx/sdk/Font.htm"),
    "sdk_color": Source("sdk_color", "https://chemapps.stolaf.edu/iupac/cdx/sdk/Color.htm"),
    "revvity_dtd": Source(
        "revvity_dtd", "https://static.chemistry.revvitycloud.com/cdxml/CDXML.dtd"
    ),
    "chemdraw25_f01": Source(
        "chemdraw25_f01",
        "urn:sha256:0a6d81d5ce327664cf220588d8cc947933bc150fddb0a3e091b3315bf5dcd992",
    ),
    "chemdraw25_f11": Source(
        "chemdraw25_f11",
        "urn:sha256:f8af24b84600f312951468a81b04da51f8a904286e8702b9347c47a8f3f0d31d",
    ),
    "chemdraw25_f12": Source(
        "chemdraw25_f12",
        "urn:sha256:3c7d19e5845640ae73aeb17221adab238e75587d67d8f57a379ac81f704ad4a1",
    ),
    "chemdraw25_n01": Source(
        "chemdraw25_n01",
        "urn:sha256:1830956f0b8ac93849f988fb58c17862ee8434d42f1603246fe63b36e5b0c984",
    ),
    "chemdraw26_samples": Source(
        "chemdraw26_samples",
        "urn:sha256:05568ef70335f496040d0e6a379d2cca0787bb7311fa70dcf5d567b5dcb9ac5c",
    ),
    "chemdraw13_cyclic_peptide": Source(
        "chemdraw13_cyclic_peptide",
        "urn:sha256:a6e9bf0776e7f8f0f742d6adc1b52a1494b7a2457bc00e5cf17cd2dffa24eef5",
    ),
    "chemdraw13_human_insulin": Source(
        "chemdraw13_human_insulin",
        "urn:sha256:111115d0883007266be899340ffda875cbcc25fe71ad7297b627f4c441885373",
    ),
    "chemdraw25_n02": Source(
        "chemdraw25_n02",
        "urn:sha256:c9e6c2a1a9e23489128d7cbd833b0d55b96f35ef6622fab130c3a881f1eebf5a",
    ),
    "chemdraw25_h02": Source(
        "chemdraw25_h02",
        "urn:sha256:d9a912f39451d32319872397f9ee8ac82af1466e902b3e5927dc78434f4feca6",
    ),
    "chemdraw25_h02_binary": Source(
        "chemdraw25_h02_binary",
        "urn:sha256:fbffb63dab7645b6df8767c8d6808becd3bcf2604d967fd5a702baec6cd359fc",
    ),
    "chemdraw25_n16": Source(
        "chemdraw25_n16",
        "urn:sha256:4f7e25f0e19184fbf36fca6222ebd6c9e168addf554e7d9eeecdad54da10ed2d",
    ),
    "chemdraw25_n17": Source(
        "chemdraw25_n17",
        "urn:sha256:3d6b14b1560d2584f3694b803a2851fa0c111ca07ab04958f197353a705fad77",
    ),
    "chemdraw25_n18": Source(
        "chemdraw25_n18",
        "urn:sha256:323352ef93c8fd7d24fa029eddd09bc34e13dcb605d6a1ad0ef7a961b9edd530",
    ),
    "spectrum_numeric_probe": Source(
        "spectrum_numeric_probe",
        "urn:sha256:8495b38484ca2545555cfd21569eada5f5555ec333a74e2168cb3647bf59e8d8",
    ),
    "chemdraw25_arrow_types": Source(
        "chemdraw25_arrow_types",
        "urn:sha256:ef594696777ebcc4fd734ab1fcdd354306b37ce85c3defb90a43f21bfa32ce23",
    ),
    "chemdraw25_embedded_image": Source(
        "chemdraw25_embedded_image",
        "urn:sha256:7070e73641298c2f3810e406d24b913bd0897bca7f01c91f5a7d6dbda84b826a",
    ),
    "chemdraw25_n48": Source(
        "chemdraw25_n48",
        "urn:sha256:479aa3cb74f4cb00c209bba5ca7726eb2000a76ec006a982185a7c8ce418cc65",
    ),
    "chemdraw25_n49": Source(
        "chemdraw25_n49",
        "urn:sha256:9fdfb396db91f2cbbb2c16fbc51a77bd3a837ba75f288239fcd04bb17e3c0f64",
    ),
    "chemdraw25_r01": Source(
        "chemdraw25_r01",
        "urn:sha256:11690fde4d4e327ca50be88da7e7dcd3bd0211d066806133cdafcf5661cf6ef1",
    ),
    "chemdraw25_r02": Source(
        "chemdraw25_r02",
        "urn:sha256:e1ec2c8cec0369de268a5e4d662f11802fab2a2545c1f5d3e741de4339f8be8f",
    ),
    "chemdraw25_feng_s27": Source(
        "chemdraw25_feng_s27",
        "urn:sha256:84ae68d326d4834797ffc1e6cc9ab3eaeca5297273864feb8d91d7e5ffb9cb2b",
    ),
    "chemdraw25_mol_salt": Source(
        "chemdraw25_mol_salt",
        "urn:sha256:f18e1d99d31bdfffdba283c264c991e823b5bce58ba24d8ad217d3b365f435b9",
    ),
    "chemdraw25_mol_zwitterion": Source(
        "chemdraw25_mol_zwitterion",
        "urn:sha256:ba1cb40ba75f5a1e9d7328564de4183b9d8904b9be5f705484a950d65d60cebf",
    ),
}

# These five curated HTTPS mirrors intentionally coexist with the archived
# CambridgeSDK source pages in the checked-in factual catalogs.  Match both
# the curated URI and the exact original page identity; a reused ID pointing
# at any other page is an error, not a generic “curated source wins” case.
_CURATED_ARCHIVE_PAGE_ALIASES: dict[str, tuple[str, str]] = {
    "sdk_objects": (
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/AllCDXObjects.htm",
        "http://www.cambridgesoft.com/services/documentation/sdk/chemdraw/cdx/AllCDXObjects.htm",
    ),
    "sdk_document": (
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/Document.htm",
        "http://www.cambridgesoft.com/services/documentation/sdk/chemdraw/cdx/Document.htm",
    ),
    "sdk_object_id": (
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/DataType/CDXObjectID.htm",
        "http://www.cambridgesoft.com/services/documentation/sdk/chemdraw/cdx/DataType/CDXObjectID.htm",
    ),
    "sdk_bond_order": (
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/properties/Bond_Order.htm",
        "http://www.cambridgesoft.com/services/documentation/sdk/chemdraw/cdx/properties/Bond_Order.htm",
    ),
    "sdk_coordinates": (
        "https://chemapps.stolaf.edu/iupac/cdx/sdk/DataType/CDXCoordinates.htm",
        "http://www.cambridgesoft.com/services/documentation/sdk/chemdraw/cdx/DataType/CDXCoordinates.htm",
    ),
}
_CATALOG_ORIGINAL_URLS: dict[str, str] = {}


def _normalized_url(value: str) -> str:
    parsed = urlsplit(value)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"invalid source URI {value!r}") from exc
    if (scheme, port) in {("http", 80), ("https", 443)}:
        port = None
    netloc = host if port is None else f"{host}:{port}"
    return parsed._replace(scheme=scheme, netloc=netloc).geturl()


def _source_page_identity(value: str) -> str:
    parsed = urlsplit(value)
    if (parsed.hostname or "").lower() in {"web.archive.org", "www.web.archive.org"}:
        path_parts = parsed.path.split("/", 3)
        if len(path_parts) == 4 and path_parts[1] == "web":
            archived_url = path_parts[3]
            if archived_url.startswith(("http://", "https://")):
                return _normalized_url(archived_url)
    return _normalized_url(value)


def _add_catalog_sources(path: Path) -> None:
    if not path.is_file():
        return
    try:
        payload_object: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read provenance source catalog {path}") from exc
    if not isinstance(payload_object, dict):
        raise ValueError(f"provenance source catalog {path} must contain an object")
    payload = cast(dict[str, object], payload_object)
    raw_sources = payload.get("sources")
    if not isinstance(raw_sources, list):
        raise ValueError(f"provenance source catalog {path} has no sources list")
    seen_ids: set[str] = set()
    parsed_sources: list[tuple[str, str, str]] = []
    for index, raw_source in enumerate(cast(list[object], raw_sources)):
        if not isinstance(raw_source, dict):
            raise ValueError(f"provenance source row {index} in {path} is not an object")
        source = cast(dict[str, object], raw_source)
        source_id = source.get("id")
        original_url = source.get("original_url")
        snapshot_url = source.get("snapshot_url")
        uri = snapshot_url if isinstance(snapshot_url, str) and snapshot_url else original_url
        if not isinstance(source_id, str) or not source_id:
            raise ValueError(f"provenance source row {index} in {path} has no id")
        if not isinstance(uri, str) or not uri:
            raise ValueError(f"provenance source {source_id!r} in {path} has no URI")
        if source_id in seen_ids:
            raise ValueError(f"duplicate provenance source ID {source_id!r} in {path}")
        seen_ids.add(source_id)
        if not isinstance(original_url, str) or not original_url:
            raise ValueError(f"provenance source {source_id!r} in {path} has no original URL")
        if _source_page_identity(uri) != _normalized_url(original_url):
            raise ValueError(
                f"provenance source {source_id!r} URI does not identify its original page in {path}"
            )
        parsed_sources.append((source_id, original_url, uri))

    staged_originals = dict(_CATALOG_ORIGINAL_URLS)
    staged_sources = dict(SOURCES)
    for source_id, original_url, uri in parsed_sources:
        prior_original = staged_originals.get(source_id)
        if prior_original is not None and _normalized_url(prior_original) != _normalized_url(
            original_url
        ):
            raise ValueError(
                f"provenance source ID {source_id!r} names multiple original pages in {path}"
            )
        current = staged_sources.get(source_id)
        if current is not None and current.uri != uri:
            approved_alias = _CURATED_ARCHIVE_PAGE_ALIASES.get(source_id)
            if (
                approved_alias is None
                or current.uri != approved_alias[0]
                or _normalized_url(original_url) != _normalized_url(approved_alias[1])
            ):
                raise ValueError(
                    f"provenance source ID {source_id!r} conflicts with a different page in {path}"
                )
        staged_originals[source_id] = original_url
        staged_sources.setdefault(source_id, Source(source_id, uri))

    # Validate the complete catalog before mutating process-wide registry state.
    _CATALOG_ORIGINAL_URLS.update(staged_originals)
    SOURCES.update(staged_sources)


_schema_root = Path(__file__).resolve().parents[2]
for _catalog_name in ("evidence.json", "focused-properties.json"):
    _add_catalog_sources(_schema_root / "schema" / "sources" / "sdk" / _catalog_name)
