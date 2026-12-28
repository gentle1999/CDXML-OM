"""A component reads one coordinate model and the pages resolved from it."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import NamedTuple, Protocol

from cdxml_om._generated.models import Node, Text, TextRun
from cdxml_om.core.geometry import BoundingBox
from cdxml_om.core.models import CDXMLElement

from ..coordinates import Coordinates, GeometryModel
from ..coordinates.state import Control, Parameter
from ..page import PagePlan
from ..page.measure import Container
from ..style import DrawingStyle


class GeometrySource(Protocol):
    """Read geometry from either a private layout or a published drawing."""

    @property
    def coords(self) -> Coordinates: ...

    def page(self, item: CDXMLElement) -> PagePlan: ...

    def style(self, item: CDXMLElement) -> DrawingStyle: ...

    def measure_extent(self, owner: Container) -> BoundingBox | None: ...


class GeometryContext(GeometrySource, Protocol):
    """Minimal interface needed to project a placement without accessing the editor."""

    @property
    def coords(self) -> GeometryModel: ...


Follower = Callable[[GeometryContext], None]


class Relabel(NamedTuple):
    """A single retained chemical run, with its synchronized atom fields."""

    node: Node
    fields: Mapping[str, object]
    text: Text
    content: str

    @property
    def owner(self) -> Node:
        return self.node


class RetainedRuns(NamedTuple):
    """Character replacements on a stable set of caption runs."""

    owner: Text
    changes: tuple[tuple[TextRun, str], ...]


class FollowerTarget(NamedTuple):
    """A final placement replaces ordinary motion followers for these owners."""

    finalize: Follower
    owners: tuple[CDXMLElement, ...]
    relabel: Relabel | RetainedRuns | None = None
    parameters: tuple[Parameter, ...] = ()
    parts: tuple[tuple[Control, ...], ...] = ()
