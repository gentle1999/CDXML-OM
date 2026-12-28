from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from lxml import etree
from tests.unit.svg.support import NS, SAVED

from cdxml_om import CDXMLDocument


def _cli(*args: object) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, "-m", "cdxml_om.svg", *map(str, args)], capture_output=True, check=False
    )


def test_cli_matches_document_api_and_keeps_warnings_out_of_stdout(tmp_path: Path) -> None:
    source = tmp_path / "input.cdxml"
    source.write_text(
        '<CDXML><page/><page><spectrum id="2"/><t p="3 4"><s>Δ → Δ</s></t></page></CDXML>',
        encoding="utf-8",
    )
    p = _cli(source, "--page", 2, "--padding", 3, "--frame", "content")
    assert p.returncode == 0 and b"spectrum" in p.stderr
    assert p.stdout.decode() == CDXMLDocument.from_file(source).to_svg(
        page=2, padding=3, frame="content"
    )
    output = tmp_path / "existing.svg"
    output.write_text("unchanged", encoding="utf-8")
    p = _cli(source, "--page", 2, "--strict", "--output", output)
    assert p.returncode == 2 and not p.stdout and b"spectrum" in p.stderr
    assert output.read_text(encoding="utf-8") == "unchanged"


def test_cli_protects_the_source_and_accepts_real_files(tmp_path: Path) -> None:
    target = tmp_path / "figure.svg"
    p = _cli(SAVED / "B01.cdxml", "--strict", "-o", target)
    assert p.returncode == 0 and not p.stdout and not p.stderr
    assert etree.parse(str(target)).getroot().tag == NS + "svg"
    source = tmp_path / "file.cdxml"
    before = b"<CDXML><page/></CDXML>"
    source.write_bytes(before)
    alias = tmp_path / "alias"
    alias.hardlink_to(source)
    for args in [("-o", source), ("-o", alias), ("--page", 0), ("--padding", "nan")]:
        result = _cli(source, *args)
        assert result.returncode == 2 and b"Traceback" not in result.stderr
        assert source.read_bytes() == before


def test_cli_matches_a_pixel_viewport_but_still_writes_svg(tmp_path: Path) -> None:
    source = tmp_path / "line.cdxml"
    source.write_text(
        '<CDXML HashSpacing="2.49"><page Width="100" Height="50">'
        '<graphic GraphicType="Line" LineType="Dashed" BoundingBox="50 10 5 10"/>'
        "</page></CDXML>",
        encoding="utf-8",
    )
    result = _cli(source, "--padding", "0", "--raster-size", 400, 200)
    assert result.returncode == 0 and not result.stderr
    assert result.stdout.decode() == CDXMLDocument.from_file(source).to_svg(
        padding=0, raster_size=(400, 200)
    )
    assert b'stroke-dasharray="2.5 2.5"' in result.stdout
    for dims in [(100, -1), (0, 200), ("nan", 42), (400,)]:
        invalid = _cli(source, "--raster-size", *dims)
        assert invalid.returncode == 2 and not invalid.stdout and b"Traceback" not in invalid.stderr
