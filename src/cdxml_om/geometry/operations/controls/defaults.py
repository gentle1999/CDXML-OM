"""Find default consumers from the declarations of registered components."""

from __future__ import annotations

from collections.abc import Iterator, Mapping

from cdxml_om._generated.models import CDXMLRoot
from cdxml_om.core.models import CDXMLElement

from .dependencies import Dependencies
from .effects import Effect


class DefaultConsumers:
    """Use the same component roles for scheduling, pinning axes and reflow."""

    def __init__(
        self, adapters: Mapping[type[CDXMLElement], type[Dependencies[CDXMLElement]]]
    ) -> None:
        self._families = {kind: cls for kind, cls in adapters.items() if cls.inherited_defaults}

    def incoming(self, kind: type[CDXMLElement], parent: CDXMLElement | None) -> Effect:
        adapter = self._families.get(kind)
        return adapter.defaults_for(kind, parent) if adapter else Effect.NONE

    def members(self, root: CDXMLRoot, effect: Effect) -> Iterator[CDXMLElement]:
        # Do not inspect positions here. A queued command can place a previously
        # unplaced atom before the inherited style reaches that component.
        for kind, adapter in self._families.items():
            if effect & adapter.inherited_defaults:
                for item in root.document.find(kind):
                    if adapter(item).inherits(effect):
                        yield item
