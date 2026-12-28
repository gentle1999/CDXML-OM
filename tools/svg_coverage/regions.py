"""Fixed PNG rectangles and deliberate defects, grouped like the feature catalogue."""

from collections.abc import Iterable, Iterator

from .controls.advanced import ADVANCED
from .controls.bonds import BONDS
from .controls.documents import DOCUMENTS
from .controls.energy import ENERGY
from .controls.model import Control, Region
from .controls.molecules import MOLECULES
from .controls.reactions import REACTIONS
from .drawings import Drawing

REGIONS = MOLECULES | BONDS | REACTIONS | DOCUMENTS | ADVANCED | ENERGY


def regions_for(name: str) -> dict[str, Region]:
    return {key: region for key, region in REGIONS.items() if region.sample == name}


def variants(drawing: Drawing, keys: Iterable[str]) -> Iterator[tuple[Control, list[str], str]]:
    """Render a shared edit once, keeping each affected region independent."""
    groups: dict[Control, list[str]] = {}
    for key in keys:
        if control := REGIONS[key].control:
            groups.setdefault(control, []).append(key)
    for control, group in groups.items():
        yield control, group, control.svg(drawing.sample, frame=drawing.result.bounds)
