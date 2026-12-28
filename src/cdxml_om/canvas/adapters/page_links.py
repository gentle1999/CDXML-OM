"""Directed page dependencies of an independent drawing projection."""

from __future__ import annotations

from cdxml_om._generated.models import Page as Sheet
from cdxml_om.core.models import CDXMLElement

from ..drawing import Page
from .context import Projection


def capture(ctx: Projection, pages: list[Page]) -> dict[int, tuple[int, ...]]:
    """Convert resolved targets to page numbers once, including nested table cells."""
    if len(pages) < 2:
        return {}
    owners: dict[CDXMLElement, int] = {
        ctx.native(page, Sheet): number for number, page in enumerate(pages, 1)
    }

    def number_of(item: CDXMLElement) -> int:
        path: list[CDXMLElement] = []
        while item not in owners:
            if (parent := item.parent) is None:
                return 0
            path.append(item)
            item = parent
        number = owners[item]
        for member in path:
            owners[member] = number
        return number

    edges: dict[int, set[int]] = {}
    for source, target in ctx.doc.objects.__cdxml_reference_pairs__():
        start, end = number_of(source), number_of(target)
        if start and end and start != end:
            edges.setdefault(start, set()).add(end)
    return {start: tuple(sorted(targets)) for start, targets in edges.items()}


def dependencies(pages: tuple[Page, ...], requested: int) -> tuple[int, ...]:
    """A blank document needs identities for outgoing references, including cycles."""
    style = pages[requested - 1].units.presentation
    if not style or requested not in style.linked_pages:
        return (requested,)
    pending = [requested]
    seen = {requested}
    while pending:
        for target in style.linked_pages.get(pending.pop(), ()):
            if target not in seen:
                seen.add(target)
                pending.append(target)
    return tuple(sorted(seen))
