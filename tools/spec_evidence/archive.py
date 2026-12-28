"""Acquire explicitly requested archive snapshots and verify their pins."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import cast
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from tools.spec_evidence.records import (
    EvidenceAcquisitionError,
    PinRecord,
    Snapshot,
    SourceRecord,
    utc_now,
)

_ARCHIVE_ROOT = "https://web.archive.org/web"
ORIGINAL_ROOT = "http://www.cambridgesoft.com:80/services/documentation/sdk/chemdraw/cdx"
INDEX_CAPTURE = "20100502023312"
NEAREST_CAPTURE = "20100502000000"
INVENTORY_URL = f"{ORIGINAL_ROOT}/AllCDXObjects.htm"
OBJECT_ID_URL = f"{ORIGINAL_ROOT}/DataType/CDXObjectID.htm"


def _fetch_snapshot(
    original_url: str,
    *,
    capture: str,
    pin: PinRecord | None = None,
) -> tuple[bytes, SourceRecord]:
    pinned_url = pin.get("snapshot_url") if pin is not None else None
    requested_url = (
        str(pinned_url)
        if isinstance(pinned_url, str)
        else f"{_ARCHIVE_ROOT}/{capture}id_/{original_url}"
    )
    request = Request(requested_url, headers={"User-Agent": "CDXML-OM-spec-evidence/1"})
    content = b""
    final_url = requested_url
    last_error: Exception | None = None
    memento: str | None = None
    for attempt in range(3):
        try:
            with urlopen(request, timeout=60) as response:
                content = response.read()
                final_url = response.geturl()
                memento = response.headers.get("Memento-Datetime")
            last_error = None
            break
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(0.4 * (attempt + 1))
    else:
        try:
            content, final_url, memento = _curl_snapshot(requested_url)
        except (OSError, subprocess.SubprocessError) as exc:
            raise EvidenceAcquisitionError(
                f"cannot acquire {original_url}: {last_error}; curl fallback: {exc}"
            ) from exc
    if not content:
        raise EvidenceAcquisitionError(f"empty archived response for {original_url}")
    digest = hashlib.sha256(content).hexdigest()
    expected_digest = pin.get("sha256") if pin is not None else None
    if isinstance(expected_digest, str) and digest != expected_digest:
        raise EvidenceAcquisitionError(
            f"pinned SDK snapshot hash mismatch for {original_url}: "
            f"expected {expected_digest}, found {digest}"
        )
    source: SourceRecord = {
        "id": "sdk_objects" if original_url == INVENTORY_URL else "",
        "original_url": original_url,
        "snapshot_url": final_url,
        "captured_at": memento,
        "retrieved_at": utc_now(),
        "sha256": digest,
        "bytes": len(content),
        "snapshot_kind": "Internet Archive memento, original HTML bytes",
        "redistribution": "facts extracted; HTML snapshot not redistributed",
    }
    return content, source


def _curl_snapshot(requested_url: str) -> tuple[bytes, str, str | None]:
    """Use curl's retrying transport as a fallback for intermittent Wayback EOFs."""
    with tempfile.TemporaryDirectory(prefix="cdxml-sdk-snapshot-") as temporary:
        directory = Path(temporary)
        content_path = directory / "snapshot.html"
        headers_path = directory / "headers.txt"
        result = subprocess.run(
            [
                "curl",
                "--fail",
                "--location",
                "--silent",
                "--show-error",
                "--retry",
                "5",
                "--retry-all-errors",
                "--retry-delay",
                "1",
                "--dump-header",
                str(headers_path),
                "--output",
                str(content_path),
                "--write-out",
                "%{url_effective}",
                requested_url,
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            raise subprocess.CalledProcessError(
                result.returncode, result.args, result.stdout, result.stderr
            )
        header_text = headers_path.read_text(encoding="latin-1")
        memento_matches = re.findall(r"(?im)^memento-datetime:\s*(.+?)\s*$", header_text)
        return (
            content_path.read_bytes(),
            result.stdout,
            memento_matches[-1] if memento_matches else None,
        )


def load_pins(path: Path | None) -> dict[str, PinRecord]:
    if path is None:
        return {}
    try:
        payload: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise EvidenceAcquisitionError(f"cannot read pinned source catalog {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise EvidenceAcquisitionError("pinned source catalog root must be an object")
    payload_mapping = cast(dict[str, object], payload)
    sources_value = payload_mapping.get("sources")
    if not isinstance(sources_value, list):
        raise EvidenceAcquisitionError("pinned source catalog has no sources array")
    sources = cast(list[object], sources_value)
    pins: dict[str, PinRecord] = {}
    for source in sources:
        if not isinstance(source, dict):
            continue
        record = cast(dict[str, object], source)
        original = record.get("original_url")
        snapshot_url = record.get("snapshot_url")
        sha256 = record.get("sha256")
        if isinstance(original, str) and isinstance(snapshot_url, str) and isinstance(sha256, str):
            pins[original.replace(":80", "")] = {
                "snapshot_url": snapshot_url,
                "sha256": sha256,
            }
    return pins


@dataclass(frozen=True, slots=True)
class PageRequest:
    source_id: str
    url: str
    capture: str


def fetch_page(page: PageRequest, pins: dict[str, PinRecord]) -> Snapshot:
    """Use the same canonical URL for pin lookup and persisted source records."""
    original = page.url.replace(":80", "")
    content, record = _fetch_snapshot(page.url, capture=page.capture, pin=pins.get(original))
    record["id"] = page.source_id
    record["original_url"] = original
    return content, record


def fetch_pages(pages: list[PageRequest], pins: dict[str, PinRecord]) -> dict[str, Snapshot]:
    if len({item.source_id for item in pages}) != len(pages):
        raise EvidenceAcquisitionError("two requested pages have the same source ID")
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(fetch_page, page, pins) for page in pages]
        return {
            page.source_id: future.result() for page, future in zip(pages, futures, strict=True)
        }
