"""The only bridge between logical drawing objects and the native typed OM."""

from types import MappingProxyType

from . import graph, shapes, surfaces, text
from .protocol import definitions
from .session import Drawing, Frame, LayoutStats, Session

INPUT_PLANS = MappingProxyType(
    {kind: spec.update.input_plan() for kind, spec in definitions.items()}
)

__all__ = [
    "INPUT_PLANS",
    "Drawing",
    "Frame",
    "LayoutStats",
    "Session",
    "graph",
    "shapes",
    "surfaces",
    "text",
]
