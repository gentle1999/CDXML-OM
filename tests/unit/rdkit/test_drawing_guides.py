"""Run the public drawing recipes in both languages in fresh working directories."""

import sys
from pathlib import Path

import pytest
from examples.documentation import __main__ as previews
from examples.rdkit_drawing import cleanup
from lxml import etree
from tests.paths import ROOT
from tests.unit.tooling.test_documentation import _fenced_blocks
from tools.svg_compare import documentation_svg
from tools.svg_compare import svg_without_cdxml_ids as ink

from cdxml_om import CDXMLDocument, Fragment, ReactionStep
from cdxml_om.canvas import Canvas, Molecule, StyleSheet

pytest.importorskip("rdkit.Chem")


def _example(page: Path, marker: str):
    markdown = page.read_text(encoding="utf-8")
    (code,) = (s for lang, s in _fenced_blocks(markdown) if lang == "python" and marker in s)
    scope = {}
    exec(compile(code, str(page), "exec"), scope)
    return scope


@pytest.mark.parametrize("relative", ("README.md", "README.zh-CN.md"))
def test_readme_reaction_has_a_grouped_and_a_flat_copy(relative, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    sheet = Path("examples/rdkit_drawing/journal.cds")
    sheet.parent.mkdir(parents=True)
    sheet.write_bytes((ROOT / sheet).read_bytes())
    _example(ROOT / relative, "reaction_from_smiles")
    board = Canvas.from_file("reaction.cdxml")
    assert board.stylesheet == StyleSheet.from_file(sheet)
    (step,) = board.pages[0].reactions
    assert len(step.reactants) == len(step.products) == 2
    assert len(step.agents) == 1
    assert ink(board.to_svg()) == ink(Path("reaction.svg").read_text("utf-8"))
    doc = CDXMLDocument.from_file("exchange.cdxml")
    assert doc.validate().is_valid
    (native,) = doc.find(ReactionStep)
    assert all(isinstance(m, Fragment) for m in native.reactants + native.products)


@pytest.mark.parametrize("folder", ("docs", "docs/zh-CN"))
def test_cleanup_guide_preserves_source_and_reproduces_the_manual_example(
    folder, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    source = Path("build/cleanup/original.cdxml")
    source.parent.mkdir(parents=True)
    cleanup.draw(preserve_input=True).save(source)
    before = source.read_bytes()
    _example(ROOT / folder / "cleanup.md", "clean_up_structure")
    assert source.read_bytes() == before
    expected = ink(cleanup.tidy_copy(source).to_svg())
    assert expected != ink(Canvas.from_file(source).to_svg())
    assert ink(Canvas.from_file("tidy.cdxml").to_svg()) == expected
    assert ink(Path("tidy.svg").read_text("utf-8")) == expected


@pytest.mark.parametrize("folder", ("docs", "docs/zh-CN"))
def test_stereo_guide_reads_the_platinum_example_and_draws_two_chelates(
    folder, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    page = ROOT / folder / "stereochemistry.md"
    _example(page, 'board.save("platinum.cdxml")')
    _example(page, "coordination_candidates")
    _example(page, 'board.save("chelate.cdxml")')
    (drawing,) = Canvas.from_file("chelate.cdxml").find(Molecule)
    co = next(atom for atom in drawing.atoms if atom.symbol == "Co")
    assert len(co.coordination_sites) == 6
    assert all(atom.symbol == "N" for atom in co.coordination_sites)


def _preview_content(path):
    svg = etree.parse(path).getroot()
    assert svg.get("style") == "background:white"
    objects = []
    for group in svg.iter("{*}g"):
        tag = group.get("data-cdxml-tag")
        label = "".join(group.itertext())
        # RDKit 2024.03 places aspirin's hydroxyl on the opposite side of the ring.
        if tag == "n" and label == "HO":
            label = "OH"
        objects.append((tag, label))
    assert objects
    return svg.get("viewBox"), objects


def _check_coordination_picture(path):
    """The cropped width and the direction on the page depend on RDKit's orientation."""
    svg = etree.parse(path).getroot()
    assert svg.get("style") == "background:white"
    assert svg.find(".//{*}g[@data-cdxml-tag='arrow']") is not None
    _, _, nitrogen, copper = svg.findall(".//{*}g[@data-cdxml-tag='n']")
    assert "".join(nitrogen.itertext()) in {"NH3", "H3N"}
    assert "".join(copper.itertext()) in {"Cu2+", "2+Cu"}
    donor = float(nitrogen.find("{*}text").get("x"))
    acceptor = float(copper.find("{*}text").get("x"))
    (bond,) = svg.findall(".//{*}g[@data-cdxml-tag='b']")
    line = bond.find("{*}line")
    assert bond.find("{*}path") is not None
    # The shaft starts near N and runs toward Cu even if the product faces left.
    start, end = float(line.get("x1")), float(line.get("x2"))
    assert 0 < (start - donor) / (acceptor - donor) < (end - donor) / (acceptor - donor) < 1


def test_docs_previews_render_the_example_drawings(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["examples.documentation", "--output", str(tmp_path)])
    previews.main()
    expected = {p.relative_to(previews.ASSETS) for p in previews.ASSETS.rglob("*.svg")}
    # Only the chart from archived timing data has a separate plotting script.
    expected.remove(Path("guide/registry.svg"))
    assert {p.relative_to(tmp_path) for p in tmp_path.rglob("*.svg")} == expected
    for relative in sorted(expected):
        saved = previews.ASSETS / relative
        rebuilt = tmp_path / relative
        # Only molecule layouts created by RDKit can vary between the tested versions.
        if relative.stem == "coordination":
            _check_coordination_picture(saved)
            _check_coordination_picture(rebuilt)
        elif relative.stem in {
            "teal",
            "compact",
            "reaction",
            "chemistry",
            "stereochemistry",
            "hydrogens",
            "chelates",
            "original",
            "manual",
            "automatic",
        }:
            assert _preview_content(saved) == _preview_content(rebuilt), relative
        else:
            assert documentation_svg(saved.read_text("utf-8")) == documentation_svg(
                rebuilt.read_text("utf-8")
            ), relative
