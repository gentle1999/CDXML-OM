"""Compare the CDXML-OM API from canonical schemas or built distributions."""

from __future__ import annotations

from .cli import main
from .report import SchemaApiDiff, SchemaApiDiffError, SchemaChange, WheelApiDiff
from .schema import compare_schemas
from .schema.loading import load_schema_snapshot
from .upstream import check_upstream_dtd
from .wheel import compare_wheels

__all__ = [
    "SchemaApiDiff",
    "SchemaApiDiffError",
    "SchemaChange",
    "WheelApiDiff",
    "check_upstream_dtd",
    "compare_schemas",
    "compare_wheels",
    "load_schema_snapshot",
    "main",
]
