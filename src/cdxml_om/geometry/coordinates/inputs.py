"""Typed local controls imported once, independently of the output representation."""

from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
from typing import TypeVar

from cdxml_om.core.models import CDXMLElement

from .bindings import Binding, CoordinateValue

_Slot = TypeVar("_Slot")
_Entry = TypeVar("_Entry")


def store(
    rows: dict[CDXMLElement, dict[_Slot, _Entry]],
    owner: CDXMLElement,
    key: _Slot,
    value: _Entry,
    undo: ExitStack | None,
) -> None:
    """Replace a single entry, preserving its previous binding on a private write."""
    row = rows.get(owner)
    if row is None:
        if undo is not None:
            undo.callback(rows.pop, owner, None)
        rows[owner] = {key: value}
        return
    if undo is not None:
        if key in row:
            undo.callback(row.__setitem__, key, row[key])
        else:
            undo.callback(row.pop, key, None)
    row[key] = value


@dataclass(frozen=True, slots=True)
class Initial:
    """Missing inputs can still have a typed schema default."""

    value: CoordinateValue | None
    explicit: bool


@dataclass(frozen=True, slots=True)
class InitialParameter:
    """A component parameter such as a head width, sweep, pen or mode."""

    value: object
    explicit: bool


@dataclass(frozen=True, slots=True)
class Unreadable:
    """Preserve invalid or ambiguous fields for a lazy diagnostic and typed repair."""


Fact = Initial | InitialParameter | Unreadable


class ComponentKey:
    """An input identity without any dependency on an XML tree or a live OM."""

    __slots__ = ()


class Basis:
    """Unprojected component facts. Only the input adapter knows their source identities."""

    def __init__(self) -> None:
        self.rows: dict[ComponentKey, dict[str, Fact]] = {}

    def attach(self, fields: dict[str, Fact]) -> ComponentKey:
        key = ComponentKey()
        self.rows[key] = fields
        return key

    def get(self, identity: ComponentKey, key: str) -> Fact | None:
        row = self.rows.get(identity)
        return row.get(key) if row else None


class Inputs:
    """The untransformed, authored basis. Never populate it with measured fields."""

    def __init__(self, basis: Basis | None = None) -> None:
        self.basis = basis if basis is not None else Basis()
        self._values: dict[CDXMLElement, dict[Binding, Initial]] = {}

    def get(self, owner: CDXMLElement, slot: Binding) -> Initial | None:
        row = self._values.get(owner)
        return row.get(slot) if row else None

    def import_control(
        self, owner: CDXMLElement, slot: Binding, value: Initial, undo: ExitStack | None = None
    ) -> None:
        store(self._values, owner, slot, value, undo)

    def clear(self) -> None:
        self._values.clear()

    def discard(self, owner: CDXMLElement, undo: ExitStack | None = None) -> None:
        previous = self._values.pop(owner, None)
        if undo is not None and previous is not None:
            undo.callback(self._values.__setitem__, owner, previous)
