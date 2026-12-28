"""Only decoders can initialize logical state that has no editing control."""

from dataclasses import replace
from functools import partial

import pytest
from tools.svg_compare import svg_without_cdxml_ids

from cdxml_om.canvas import Canvas, Component, EnergyProfile, Level, Molecule
from cdxml_om.canvas.adapters import recovery
from cdxml_om.canvas.chemistry import MoleculeSpec
from cdxml_om.canvas.parts import Decoration, Illustration, Part, Target
from cdxml_om.canvas.structure import AtomLabel
from cdxml_om.canvas.style import RGB


def _drawing():
    board = Canvas(unit="pt")
    page = board.add_page(width=180, height=135)
    molecule = page.molecule(at=(35, 40))
    a = molecule.atom("O", at=(0, 0))
    b = molecule.atom("C", at=(20, 0))
    molecule.bond(a, b)
    profile = page.energy_profile(at=(15, 95), width=20)
    profile.path(profile.level(at=(0, 0)), profile.level(at=(65, -25)))
    return board


@pytest.mark.parametrize("imported", [False, True])
@pytest.mark.parametrize(
    "entry",
    [
        "molecule",
        "profile",
        "level",
        "decorations",
        "illustration",
        "marker",
        "member",
        "cleanup",
        "contacts",
        "spanning",
        "parallel",
        "crossings",
    ],
)
def test_source_only_bindings_cannot_bypass_rollback(entry, imported):
    board = _drawing()
    copy = Canvas.from_string(board.to_cdxml(), unit="pt")
    spec = copy.find(Level)[0].spec
    assert spec is not None
    if imported:
        board = copy
    page = board.pages[0]
    (molecule,) = board.find(Molecule)
    (profile,) = board.find(EnergyProfile)
    level = profile.levels[0]
    atom = molecule.atoms[0]
    marker = Component(atom, (0, 0), "graphic")
    picture = Illustration(Part("graphic", (), ()), 0, 1)
    altered = MoleculeSpec(formula="H2O")
    edge = replace(molecule.bonds[0])
    apply = {
        "molecule": partial(molecule.restore, altered, molecule.relations),
        "profile": partial(profile.restore, altered, (0,)),
        "level": partial(level.restore, spec, (RGB(235, 45, 12),) * 5),
        "decorations": partial(page.restore_decorations, (Decoration(page, atom, picture),), ()),
        "illustration": partial(marker.restore_illustration, picture),
        "marker": partial(atom.retain_marker, marker),
        "member": partial(molecule.retain_member, marker),
        "cleanup": partial(atom.follow_cleanup, molecule),
        "contacts": partial(molecule.index_bond, edge),
        "spanning": partial(page.retain_bond, edge),
        "parallel": partial(molecule.connect, edge, existing=True),
        "crossings": partial(page.crossings.record, Target(molecule.bonds[0]), ()),
    }[entry]

    before = board.to_cdxml()
    rebuilt = svg_without_cdxml_ids(board.rebuild().to_svg())
    original = molecule.spec, profile.spec, level.spec, level.inks
    board.begin()
    try:
        with pytest.raises(RuntimeError, match="during canvas import"):
            apply()
        if entry == "molecule":
            with pytest.raises(RuntimeError, match="during canvas import"):
                atom.__cdxml_restore_label__(AtomLabel((1, 2), (0.3,)))
    finally:
        board.rollback()

    assert (molecule.spec, profile.spec, level.spec, level.inks) == original
    assert molecule.incident(atom) == molecule.bonds and len(molecule.bonds) == 1
    assert not (atom.markers or atom.cleanup_sources or molecule.members or marker.illustration)
    assert not (page.crossings.rows or page.decorations)
    assert board.to_cdxml() == before
    assert svg_without_cdxml_ids(board.rebuild().to_svg()) == rebuilt


def test_original_crossing_rows_cannot_be_replaced():
    board = _drawing()
    page = board.pages[0]
    with pytest.raises(AttributeError):
        page.crossings = _drawing().pages[0].crossings


def test_recovery_closes_on_failure_and_is_scoped_to_one_canvas(monkeypatch):
    board = _drawing()
    source = board.to_cdxml()
    (existing,) = board.find(Molecule)
    recover = recovery._recover
    saved = []

    def fail(ctx, units, pages, defaults):
        recover(ctx, units, pages, defaults)
        (loaded,) = pages[0].find(Molecule)
        saved.append(loaded.restore)
        with pytest.raises(RuntimeError, match="during canvas import"):
            existing.restore(MoleculeSpec(), existing.relations)
        raise ValueError("stop after decoding")

    with monkeypatch.context() as patch:
        patch.setattr(recovery, "_recover", fail)
        with pytest.raises(ValueError, match="stop after decoding"):
            Canvas.from_string(source)
    with pytest.raises(RuntimeError, match="during canvas import"):
        saved[0](MoleculeSpec(), existing.relations)
    assert existing.spec is None and board.to_cdxml() == source


def test_ordinary_edits_remain_available_after_import():
    board = Canvas.from_string(_drawing().to_cdxml(), unit="pt")
    page = board.pages[0]
    (molecule,) = board.find(Molecule)
    level = board.find(Level)[0]
    with board.transaction():
        atom = molecule.atom("N", at=(40, 0))
        molecule.bond(molecule.atoms[1], atom)
        level.attach(page.text("TS", at=(20, 80)))
        level.translate(3, 4)
    assert len(molecule.bonds) == 2 and len(level.children) == 1
    assert svg_without_cdxml_ids(board.to_svg()) == svg_without_cdxml_ids(board.rebuild().to_svg())
