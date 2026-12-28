"""Saved files exercise native menu execution, reopen, and another Save As."""

from decimal import Decimal
from math import dist
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from tests.exports import marked_cdxml
from tests.roundtrip.cleanup_cases import (
    ARCHIVE,
    CHAINS,
    METALS,
    REACTIONS,
    STRUCTURES,
    clean,
    distance,
    opened,
    points,
    recording,
    source,
)

from cdxml_om.canvas import Canvas, Molecule
from cdxml_om.svg import SVGRenderError

COMMANDS = {"S": (356, "Structure"), "R": (368, "Reaction"), "B": (2160, "Biopolymer")}
CASES = (*STRUCTURES, *REACTIONS, *CHAINS)


def _saved_geometry(xml):
    """Ignore IDs and compare each coordinate at the recorded decimal precision."""
    for obj in ET.fromstring(xml).iter():
        for key in ("p", "xyz", "Head3D", "Tail3D", "Center3D", "BoundingBox"):
            if value := obj.get(key):
                yield (obj.tag, key), tuple(map(Decimal, value.split()))


def test_second_save_keeps_positions_and_only_rounds_text_and_bounds():
    with ZipFile(ARCHIVE) as archive:
        entries = set(archive.namelist())
        saves = {
            name.removesuffix("-again.cdxml")
            for name in entries
            if name.endswith(("-save-again.cdxml", "-native-again.cdxml", "-project-again.cdxml"))
            and name.removesuffix("-again.cdxml") + ".cdxml" in entries
        }
        # Four branches each, two reprojections, two stripped controls and six label grids.
        assert len(saves) == 4 * len(CASES) + 2 * len(STRUCTURES) + 2 * len(METALS) + 6
        for stem in sorted(saves):
            first = _saved_geometry(archive.read(f"{stem}.cdxml"))
            second = _saved_geometry(archive.read(f"{stem}-again.cdxml"))
            for (field, before), (other, after) in zip(first, second, strict=True):
                assert field == other, stem
                if field == ("t", "p") or field[1] == "BoundingBox":
                    for a, b in zip(before, after, strict=True):
                        assert abs(a - b) <= Decimal("0.01"), (stem, field, a, b)
                else:
                    assert before == after, (stem, field)


@pytest.mark.parametrize("case", CASES)
def test_menu_ran_and_each_branch_survived_two_native_saves(case):
    log = recording(f"chemdraw/{case}")
    code, command = COMMANDS[case[0]]
    assert (log["case"], log["version"]) == (case, "25.5.0.5789")
    assert (log["commandID"], log["command"]) == (code, f"Clean Up {command}")
    assert log["selectedAtoms"] > 0 and log["enabled"] and log["executed"] and log["modified"]
    assert log["native"] == log["project"] == log["save"]
    repeat = recording(f"repeat/{case}")
    for key in (
        "case",
        "version",
        "commandID",
        "command",
        "enabled",
        "executed",
        "modified",
        "native",
    ):
        assert repeat[key] == log[key]
    assert repeat["selectedAtoms"] > 0
    before = {}
    for branch in ("save", "native", "project", "repeat"):
        first = opened(case, branch)
        raw = source(case, branch + "-again")
        other = Canvas.from_string(raw, unit="pt")
        assert distance(points(first), points(other)) < 1e-7
        before[branch] = points(other, signs=False)
        assert other.to_document().validate().is_valid
        if (branch in ("native", "repeat") and case in {"STB1", "STB2", "Sdative"}) or (
            branch == "repeat" and case == "STB6"
        ):
            # The native command puts two labels on top of a dative arrow.
            # Report the collision in strict mode. Reading must not repair it.
            with pytest.raises(SVGRenderError, match="no space"):
                other.to_svg(strict=True)
            other.to_svg(strict=False)
        else:
            other.to_svg(strict=True)
        assert other.to_cdxml() == marked_cdxml(raw)
        expected = (4 if branch == "native" else 2) if case == "Rpluses" else 0
        assert len(ET.fromstring(raw).findall(".//*[@Warning]")) == expected
    assert distance(before["save"], before["native"]) > 3
    assert distance(before["project"], points(opened(case, "clean"), signs=False)) < 0.01


@pytest.mark.parametrize("case", CASES)
def test_clean_up_original_and_native_result_are_repeatable_and_editable(case):
    if case in STRUCTURES:
        pytest.importorskip("rdkit.Chem")
    for branch in ("input", "native-again", "repeat-again"):
        board = opened(case, branch)
        clean(board, case)
        if case == "Sring":
            # RDKit versions differ on the ethoxy rotamer and ring orientation.
            # All bonds and the three opposite pairs of the hexagon are constrained.
            (m,) = board.find(Molecule)
            lengths = [dist(b.start.page_position, b.end.page_position) for b in m.bonds]
            assert lengths == pytest.approx([28] * 10, abs=0.01)
            pos = points(board)
            for i, j in ((3, 6), (4, 8), (5, 9)):
                assert abs(pos[i] - pos[j]) == pytest.approx(56, abs=0.01)
        elif branch == "input":
            assert distance(points(board), points(opened(case, "clean"))) < 1e-6
            assert distance(points(board), points(opened(case, "project-again"))) < 0.01
        board.to_svg(strict=True)
        snapshot = board.to_cdxml()
        clean(board, case)
        assert board.to_cdxml() == snapshot
        rebuilt = board.rebuild().to_document()
        assert rebuilt.validate().is_valid
        reopened = Canvas.from_string(rebuilt.to_string(), unit="pt")
        assert distance(points(board), points(reopened)) < 1e-6
        reopened.to_svg(strict=True)
