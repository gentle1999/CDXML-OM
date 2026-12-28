"""Propagate component changes to dependent labels, attachments and diagrams."""

from .anchors import TagOrigin
from .attachments import RelativeCaptions, follow_attachments, relative_captions
from .diagrams import DIAGRAM_PARTS, follow_plate
from .labels import follow_element
from .molecules import measure_fragment, molecular_motion
from .neighborhood import affected

__all__ = [
    "DIAGRAM_PARTS",
    "RelativeCaptions",
    "TagOrigin",
    "affected",
    "follow_attachments",
    "follow_element",
    "follow_plate",
    "measure_fragment",
    "molecular_motion",
    "relative_captions",
]
