"""Effects shared by control declarations, layout and the projected page."""

from enum import Flag, auto


class Effect(Flag):
    """Local inputs can affect ink, contact geometry or the structure of a sheet."""

    NONE = 0
    FRAME = auto()
    LAYER = auto()
    VISIBILITY = auto()
    DRAWING = auto()
    MOLECULE = auto()
    TOPOLOGY = auto()
    ENDPOINTS = auto()
    ATTACHMENT = auto()
    ATOM_LABEL = auto()
    LABELS = auto()
    CAPTIONS = auto()
    METRICS = auto()
    RUN_SIZE = auto()
    PLATE = auto()
    FONT = auto()
    PAINT = auto()
    GLYPH_COLOR = auto()
    METADATA = auto()
