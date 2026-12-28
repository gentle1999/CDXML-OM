"""Document and resource numbering. Native objects and geometry live outside this package."""

from .allocator import IdManager
from .batch import IdBatch
from .registry import IdRegistry
from .source import local_row_id, read_id

__all__ = [
    "IdBatch",
    "IdManager",
    "IdRegistry",
    "local_row_id",
    "read_id",
]
