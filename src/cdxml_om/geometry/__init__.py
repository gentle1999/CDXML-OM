"""Device-independent geometry shared by incremental layout and drawing."""

from .coordinates import ComponentCoordinate, Role, coordinates_of
from .operations import CoordinateSpace
from .page.snapshot import ResolvedItem, ResolvedPage, resolve_page
from .style import GeometryIssue

__all__ = [
    "ComponentCoordinate",
    "CoordinateSpace",
    "Role",
    "coordinates_of",
    "ResolvedItem",
    "ResolvedPage",
    "resolve_page",
    "GeometryIssue",
]
