"""Offline negative controls for the application export and comparison pipeline."""

from __future__ import annotations

import gzip
import json
import subprocess
from base64 import b64decode
from dataclasses import asdict, replace
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from lxml import html
from tools.chemdraw_corpus import native, pixels, samples
from tools.chemdraw_corpus.components import Components
from tools.chemdraw_corpus.gallery import write_galleries
from tools.chemdraw_corpus.records import CorpusError

_PNG = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
_FILE = "Example & Test.cdxml"
_XML = b"""<CDXML><page id="88" BoundingBox="0 0 8 5">
    <graphic id="289" GraphicType="Line" BoundingBox="1 1 4 4"/>
    </page></CDXML>"""
_DIGEST = sha256(_XML).hexdigest()
_IMAGE = native.NativeImage("26.1", _DIGEST, sha256(_PNG).hexdigest(), 1, 1)
_REF = native.Reference(_IMAGE, (0, 0), native.Limits(0, 0, [0] * 64))
_ZERO = pixels.Difference(0, 1, 0, [0] * 64)


def _stub_application(monkeypatch, tmp_path, exports):
    def export(argv, **options):
        command, script, source, target = argv
        assert command == "osascript"
        assert Path(script).name == "export.applescript"
        copy = Path(source)
        assert copy.name != _FILE and copy.parent == Path(target).parent
        assert options["check"] and options["timeout"] > 0
        exports.append((copy, copy.read_bytes()))
        Path(target).write_bytes(_PNG)
        return subprocess.CompletedProcess(argv, 0, stdout="26.1\n")

    monkeypatch.setattr(native, "_APPLICATION", tmp_path)
    monkeypatch.setattr(native, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(native.subprocess, "run", export)


def _sample_export(tmp_path, monkeypatch):
    def compare(raw, svg, width, height, save_mask):
        assert raw == _PNG and (width, height) == (1, 1)
        save_mask(_PNG)
        return replace(_ZERO, mask_sha256=sha256(_PNG).hexdigest())

    source = tmp_path / "source"
    source.mkdir()
    (source / _FILE).write_bytes(_XML)
    dest = tmp_path / "output"
    exports = []
    _stub_application(monkeypatch, tmp_path, exports)
    row = {"sha256": _DIGEST, "elements": dict(Components.read(_XML).counts)}
    monkeypatch.setattr(samples, "inventory", lambda: {_FILE: row})
    monkeypatch.setattr(native, "references", lambda hashes: {_FILE: _REF})
    monkeypatch.setattr(native, "compare", compare)
    assert samples.run(source, dest, export_native=True) == 0
    return source, dest, exports


def test_export_opens_each_distinct_file_and_validates_the_cache(tmp_path, monkeypatch):
    source, dest, exports = _sample_export(tmp_path, monkeypatch)
    captures = dest / "native"
    originals = ((source / _FILE), (dest / "created" / _FILE), (dest / _FILE))
    assert len({path for path, _ in exports}) == 3
    for (temporary, data), path in zip(exports, originals, strict=True):
        assert data == path.read_bytes()
        assert not temporary.exists()
    assert exports[0][1] == _XML and _XML != exports[1][1]
    assert samples.run(source, dest) == 0
    assert len(exports) == 3
    report = json.loads((dest / "report.json").read_text())
    assert report["comparison"]["reference"] == "ChemDraw PNG"
    assert report["native"][_FILE]["limits"] == asdict(_REF.limits)
    for variant, path in zip(("original", "created", "rebuilt"), originals, strict=True):
        record = report["native"][_FILE][variant]
        assert record["source_sha256"] == sha256(path.read_bytes()).hexdigest()
        assert record["sha256"] == _IMAGE.sha256
    for out in ("index.html", "compare.html", "all-files.html", "single/Example & Test.html"):
        root = html.fromstring((dest / out).read_bytes())
        assert not root.xpath("//script[@src] | //img[@src] | //link[@href]")
        assert root.get("data-engine") == ("native" if out == "compare.html" else "svg")
        assets = json.loads(root.get_element_by_id("assets").text)[_FILE]
        assert b64decode(assets[_IMAGE.sha256]) == _PNG
        assert b64decode(assets["mask"]) == _PNG
        assert root.get_element_by_id("pixels").get("aria-pressed") == "false"
        assert root.get_element_by_id("worst").tag == "button"
        assert assets["aligned"] and root.get_element_by_id("split").get("type") == "range"
        if out == "all-files.html" or out.startswith("single/"):
            for variant, path in zip(("created", "rebuilt"), originals[1:], strict=True):
                assert gzip.decompress(b64decode(assets[variant])) == path.read_bytes()
    (dest / "differences" / "Example & Test.png").write_bytes(b"replaced")
    with pytest.raises(CorpusError, match="difference mask changed"):
        write_galleries(dest, json.dumps(report), captures, samples._write)
    (captures / "created" / "Example & Test.png").unlink()
    with pytest.raises(CorpusError, match="missing native ChemDraw PNG"):
        samples.run(source, dest)


def test_standalone_viewer_offline(tmp_path, monkeypatch):
    """The desktop preview may expose only the HTML, without sibling files."""
    api = pytest.importorskip("playwright.sync_api")
    with monkeypatch.context() as patch:
        _, dest, _ = _sample_export(tmp_path, patch)
    preview = tmp_path / "detached.html"
    preview.write_bytes((dest / "single" / "Example & Test.html").read_bytes())
    with api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except api.Error as error:
            if "Executable doesn't exist" not in str(error):
                raise
            pytest.skip("Install Chromium with python -m playwright install chromium")
        try:
            page = browser.new_page(offline=True)
            page.set_default_timeout(5000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("requestfailed", lambda request: errors.append(request.url))
            page.goto(preview.as_uri())

            def ready(selector):
                page.wait_for_selector(
                    f"#preview[aria-busy=false] .right {selector}", state="attached"
                )

            ready("svg g")
            assert page.locator(".left img").evaluate("img => img.naturalWidth") == 1
            slider = page.locator("#split")
            slider.press("End")
            assert (
                page.locator("#stage").evaluate('stage => stage.style.getPropertyValue("--cut")')
                == "100%"
            )
            page.locator("#reset").click()
            assert slider.input_value() == "50"
            page.locator("#target").select_option("created")
            ready("svg g")
            page.locator("#engine [data-engine=native]").click()
            ready("img")
            page.locator("#tabs [data-mode=marked]").click()
            ready("img")
            assert page.locator("#stage.marked .right img").evaluate("img => img.naturalWidth") == 1
            assert not errors
        finally:
            browser.close()


def test_failed_export_keeps_the_previous_originals(tmp_path, monkeypatch):
    dest = tmp_path / "exports"
    dest.mkdir()
    image = dest / "Example & Test.png"
    image.write_bytes(b"previous")
    (tmp_path / _FILE).write_bytes(_XML)
    calls = []
    _stub_application(monkeypatch, tmp_path, calls)
    with pytest.raises(CorpusError, match="before native export"):
        native.capture(tmp_path, dest, {_FILE: "0" * 64})
    assert not calls
    invalid = replace(_REF, image=replace(_IMAGE, version="25.5"))
    with pytest.raises(CorpusError, match="pinned reference"):
        native.capture(tmp_path, dest, {_FILE: _DIGEST}, originals={_FILE: invalid})
    assert image.read_bytes() == b"previous"
    assert list(dest.iterdir()) == [image]


@pytest.mark.parametrize("key", ["version", "sha256", "width", "source_sha256"])
def test_cannot_relabel_cached_images_as_new_chemistry_or_a_new_export(tmp_path, key):
    record = asdict(_IMAGE)
    record[key] = "different"
    (tmp_path / "manifest.json").write_text(json.dumps({_FILE: record}))
    (tmp_path / "Example & Test.png").write_bytes(_PNG)
    with pytest.raises(CorpusError, match="SHA-256"):
        native.verify_capture(tmp_path, {_FILE: _REF}, {_FILE: _DIGEST})


def test_cached_image_must_match_its_own_input_and_be_a_complete_png(tmp_path):
    (tmp_path / "manifest.json").write_text(json.dumps({_FILE: asdict(_IMAGE)}))
    path = tmp_path / "Example & Test.png"
    path.write_bytes(_PNG)
    with pytest.raises(CorpusError, match="SHA-256"):
        native.verify_capture(tmp_path, {_FILE: _REF}, {_FILE: "0" * 64})
    path.write_bytes(_PNG[:-8])
    with pytest.raises(CorpusError, match="complete ChemDraw PNG"):
        native.verify_capture(tmp_path, {_FILE: _REF})


def test_both_project_exports_are_compared_to_original_even_if_they_match_each_other(
    tmp_path, monkeypatch
):
    path = tmp_path / "image.png"
    path.write_bytes(_PNG)
    altered = replace(_IMAGE, sha256="f" * 64)
    monkeypatch.setattr(native, "compare", lambda *args: _ZERO)
    assert native.measure(path, _REF, "", altered, altered).regressions == [
        "created_png",
        "rebuilt_png",
    ]
    diff = pixels.Difference(1, 1, 80, [0] * 63 + [1])
    monkeypatch.setattr(native, "compare", lambda *args: diff)
    assert native.measure(path, _REF, "", _IMAGE, _IMAGE).regressions == [
        "changed_pixels",
        "mean_absolute_error",
        "tile[7,7]",
    ]
    local = replace(_REF, limits=native.Limits(1, 85, [0] * 64))
    assert native.measure(path, local, "", _IMAGE, _IMAGE).regressions == ["tile[7,7]"]
    path.write_bytes(b"replaced")
    with pytest.raises(CorpusError, match="changed during comparison"):
        native.measure(path, _REF, "", _IMAGE, _IMAGE)


def test_native_pixel_comparison_uses_white_and_any_channel_strictly_above_32():
    pytest.importorskip("resvg_py")
    image = pytest.importorskip("PIL.Image")
    png = BytesIO()
    image.new("RGBA", (16, 16), (80, 0, 40, 0)).save(png, format="PNG")
    svg = """<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16">
       <rect x="1" y="2" width="1" height="1" fill="#dfffff"/>
       <rect x="7" y="8" width="1" height="1" fill="#ffffde"/></svg>"""
    overlays = []
    result = pixels.compare(png.getvalue(), svg, 16, 16, overlays.append)
    assert result.changed_pixels == 1 and result.tile_changes[4 * 8 + 3] == 1
    (mask,) = overlays
    assert result.mask_sha256 == sha256(mask).hexdigest()
    with image.open(BytesIO(mask)) as overlay:
        alpha = overlay.convert("RGBA").getchannel("A")
        assert alpha.size == (16, 16) and alpha.getbbox() == (7, 8, 8, 9)
        assert alpha.histogram()[255] == result.changed_pixels
    assert result.total_pixels == 256
    assert result.mean_absolute_error == round((32 + 33) / (256 * 3), 6)
    with pytest.raises(CorpusError, match="must both measure"):
        pixels.compare(png.getvalue(), svg, 17, 17)


@pytest.mark.parametrize(
    ("field", "invalid"),
    [("origin", [0, 0.12]), ("origin", [0]), ("image", {}), ("limits", {"tile_changes": []})],
)
def test_malformed_crop_or_native_thresholds_fail_closed(tmp_path, field, invalid):
    path = tmp_path / "refs.json"
    path.write_text(json.dumps({_FILE: asdict(_REF) | {field: invalid}}))
    with pytest.raises(CorpusError, match="native reference metadata"):
        native.references({_FILE: _DIGEST}, path=path)


def test_independent_atlas_uses_an_application_export_of_the_drawn_file():
    from examples.chemdraw_samples.draw import build

    source = build().rebuild().to_cdxml().encode()
    refs = native.references(
        {"components.cdxml": sha256(source).hexdigest()},
        path=samples.MANIFEST.with_name("chemdraw_components_native.json"),
    )
    ref = refs["components.cdxml"]
    assert (ref.image.width, ref.image.height) == (1748, 1194)
    assert ref.image.version == "26.1.0.6801"
    assert ref.image.sha256 != ref.image.source_sha256
