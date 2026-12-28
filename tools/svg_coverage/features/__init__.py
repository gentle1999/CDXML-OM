"""The SVG matrix, ordered by drawing task. Keep the catalogue independent of scores."""

from .bonds import BONDS, STEREO
from .documents import ADVANCED, DOCUMENTS
from .energy import ENERGY
from .model import Feature
from .molecules import MOLECULES
from .reactions import REACTIONS

FEATURES = MOLECULES + STEREO + BONDS + REACTIONS + DOCUMENTS + ADVANCED + ENERGY

__all__ = ["FEATURES", "Feature"]
