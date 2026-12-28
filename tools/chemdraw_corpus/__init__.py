"""Validate and exercise the source-grounded ChemDraw fixture corpus.

The manifest distinguishes XML-authored application metadata from actual
ChemDraw application evidence. This module checks provenance and file hashes;
it cannot establish that a file was opened or saved by ChemDraw.
"""

from .candidates import EDIT_MODES, controlled_edit, prepare_candidates
from .catalog import build_indexes, load_corpus, update_indexes
from .cli import main
from .evidence import validate_evidence
from .records import (
    DEFAULT_EVIDENCE,
    DEFAULT_MANIFEST,
    REPOSITORY_ROOT,
    Corpus,
    CorpusError,
    CorpusFixture,
)

__all__ = [
    "Corpus",
    "CorpusError",
    "CorpusFixture",
    "DEFAULT_EVIDENCE",
    "DEFAULT_MANIFEST",
    "EDIT_MODES",
    "REPOSITORY_ROOT",
    "build_indexes",
    "controlled_edit",
    "load_corpus",
    "main",
    "prepare_candidates",
    "update_indexes",
    "validate_evidence",
]
