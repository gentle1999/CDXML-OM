"""Exercise source assembly with local facts and simulated archive responses."""

from __future__ import annotations

import hashlib
import json
from html import escape
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pytest
from tools.schema_importer.candidate import SDKEntryCandidate
from tools.schema_importer.dtd_importer import import_dtd
from tools.spec_evidence import acquire, archive, inventory
from tools.spec_evidence.focused import pages
from tools.spec_evidence.inventory.pages import Inventory
from tools.spec_evidence.records import DTD_PATH, EvidenceAcquisitionError

ROOT = Path(__file__).resolve().parents[2]


def test_inventory_detail_links_use_record_ids_and_keep_unavailable_pages_unlinked() -> None:
    data = json.loads((ROOT / "schema/sources/sdk/evidence.json").read_bytes())
    sources = {source["id"]: source for source in data["sources"]}
    entries = []
    unavailable = {}
    for row in data["elements"]:
        mapping = row["sdk_mapping"]
        if mapping is None:
            continue
        if mapping["detail_status"] != "captured":
            unavailable[row["xml_name"]] = mapping["detail_status"]
        entries.append(
            SDKEntryCandidate(
                mapping["namespace"],
                "inventory",
                mapping["display_name"],
                None,
                mapping["cdx_id"],
                mapping["cdx_constant"],
                row["xml_name"],
                None,
                None,
                mapping["inventory_locator"],
            )
        )
    pages_by_tag = Inventory(
        entries, {}, {}, sources, unavailable, data["id_semantics"]["generic_object_id"]
    )
    elements = inventory._elements(import_dtd(str(ROOT / DTD_PATH)), pages_by_tag)
    links = {
        row["xml_name"]: row["sdk_mapping"]["detail_source_id"]
        for row in elements
        if row["sdk_mapping"] is not None
    }
    assert links["CDXML"] == "sdk_document"
    assert links["n"] == "sdk_page_n"
    assert links["arrow"] is None
    assert {key for key in links.values() if key} == sources.keys() - {
        "revvity_dtd",
        "sdk_objects",
        "sdk_object_id",
    }


def test_focused_pages_pair_each_request_with_required_markers(monkeypatch) -> None:
    requests = {
        page.id: (
            escape(" ".join(page.markers)).encode("ascii", "xmlcharrefreplace"),
            {"id": page.id},
        )
        for page in pages.PAGES
    }
    fetch = Mock(return_value=requests)
    monkeypatch.setattr(pages, "fetch_pages", fetch)
    assert pages.read_pages({}) == requests
    planned, pins = fetch.call_args.args
    assert not pins
    assert [item.source_id for item in planned] == list(requests)
    requests["sdk_bond_order"] = (b"<p>wrong page</p>", {"id": "sdk_bond_order"})
    with pytest.raises(EvidenceAcquisitionError, match="sdk_bond_order lacks expected"):
        pages.read_pages({})


def test_source_batch_verifies_the_pinned_bytes_and_rejects_duplicate_ids(monkeypatch) -> None:
    content = b"reviewed sample"
    pinned_url = "https://example.invalid/archived"
    request = archive.PageRequest("source", "http://example.invalid:80/source", "timestamp")
    pins = {
        "http://example.invalid/source": {
            "snapshot_url": pinned_url,
            "sha256": hashlib.sha256(content).hexdigest(),
        }
    }

    class Response(BytesIO):
        headers = {}

        def geturl(self):
            return pinned_url

    def read(req, timeout):
        assert req.full_url == pinned_url
        return Response(content)

    fake = Mock(side_effect=read)
    monkeypatch.setattr(archive, "urlopen", fake)
    with pytest.raises(EvidenceAcquisitionError, match="same source ID"):
        archive.fetch_pages([request, request], pins)
    fake.assert_not_called()
    payload, record = archive.fetch_pages([request], pins)["source"]
    assert payload == content
    assert record["original_url"] == "http://example.invalid/source"
    assert record["id"] == "source"
    pins["http://example.invalid/source"]["sha256"] = "0" * 64
    with pytest.raises(EvidenceAcquisitionError, match="hash mismatch"):
        archive.fetch_pages([request], pins)


def test_acquisition_cli_requires_an_explicit_fetch(monkeypatch) -> None:
    fake = Mock()
    monkeypatch.setattr(archive, "urlopen", fake)
    with pytest.raises(SystemExit) as error:
        acquire.main([])
    assert error.value.code == 2
    fake.assert_not_called()
