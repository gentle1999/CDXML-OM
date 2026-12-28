"""Shared dispatch for coordinate readers, gestures and the layout solver.

The package installs the OM adapters together in operations.controls. Keeping
the dispatch point independent lets a binding ask about an owner's coordinate
convention without importing selection, measurement or projection code.
"""

from __future__ import annotations

from functools import singledispatch
from typing import TYPE_CHECKING

from cdxml_om.core.models import CDXMLElement

if TYPE_CHECKING:
    from .operations.controls.common import Controls


@singledispatch
def controls_for(item: CDXMLElement) -> Controls[CDXMLElement]:
    raise TypeError(f"expected an OM component, got {type(item).__name__}")
