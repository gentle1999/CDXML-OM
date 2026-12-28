# AUTO-GENERATED. DO NOT EDIT DIRECTLY.
"""Shared citations for generated schema metadata."""

from functools import cache

from .sources import SOURCE_URIS
from .types import ProvenanceMetadata


@cache
def _record(uri: str, locator: str) -> ProvenanceMetadata:
    return ProvenanceMetadata(uri=uri, locator=locator)


def cite(source: str, locator: str) -> ProvenanceMetadata:
    """Resolve the source before caching so aliases share one record."""
    return _record(SOURCE_URIS[source], locator)
