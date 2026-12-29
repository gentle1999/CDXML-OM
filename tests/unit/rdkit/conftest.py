"""Load the optional RDKit modules only for tests that use them."""

import pytest


@pytest.fixture(scope="module")
def chem():
    return pytest.importorskip("rdkit.Chem")


@pytest.fixture(scope="module")
def layout():
    return pytest.importorskip("rdkit.Chem.rdDepictor")
