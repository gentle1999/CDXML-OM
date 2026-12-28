"""Coordinate definitions, component frames and pending placements."""

from .bindings import COORDINATES, Binding, Coordinate, Role, binding_for
from .model import GeometryModel
from .view import (
    INPUTS,
    STORED,
    Axes,
    ComponentCoordinate,
    Coordinates,
    Quadrilateral,
    coordinates_of,
)

__all__ = [
    "COORDINATES",
    "INPUTS",
    "STORED",
    "Axes",
    "Binding",
    "ComponentCoordinate",
    "Coordinate",
    "Coordinates",
    "GeometryModel",
    "Quadrilateral",
    "Role",
    "binding_for",
    "coordinates_of",
]
