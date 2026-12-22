"""Value types for CDXML resources without retained table rows."""

from __future__ import annotations

from enum import Enum


class BuiltinColor(Enum):
    """The two source-defined colors that do not have Color XML rows."""

    BLACK = (0.0, 0.0, 0.0)
    WHITE = (1.0, 1.0, 1.0)

    @property
    def rgb(self) -> tuple[float, float, float]:
        """Return normalized red, green, and blue components."""
        return self.value

    @property
    def index(self) -> int:
        """Return the reserved color-table index for this built-in color."""
        return 0 if self is BuiltinColor.BLACK else 1


__all__ = ["BuiltinColor"]
