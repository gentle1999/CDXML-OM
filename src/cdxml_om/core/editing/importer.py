"""Import declared drawing controls without instantiating or measuring the scene."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from contextlib import ExitStack
from dataclasses import dataclass
from types import MappingProxyType
from typing import cast

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA, PROPERTY_METADATA
from cdxml_om._generated._metadata.types import PropertyMetadata
from cdxml_om._generated.models import Annotation, Group, Page, PlasmidMarker, Spectrum
from cdxml_om._generated.schema_registry import OBJECT_BY_SPEC_ID
from cdxml_om.core.codecs import decode_property_value
from cdxml_om.core.errors import CodecError
from cdxml_om.core.markers import LocalAxes, decode_marker
from cdxml_om.core.registry.fields import FieldReader
from cdxml_om.core.schema.annotations import CONTENT
from cdxml_om.core.schema.attributes import property_xml_names, read_property_value
from cdxml_om.core.schema.bindings import spec_id_for
from cdxml_om.core.views import NumericInput
from cdxml_om.geometry.coordinates.bindings import CoordinateValue, binding_on
from cdxml_om.geometry.coordinates.inputs import (
    Basis,
    ComponentKey,
    Fact,
    Initial,
    InitialParameter,
    Unreadable,
)
from cdxml_om.geometry.operations.controls import CONTEXTS, PARAMETERS

_KEYWORD = PROPERTY_METADATA[Annotation.keyword.property_id].xml_name


@dataclass(slots=True, frozen=True)
class _Input:
    key: str
    prop: PropertyMetadata
    coordinate: bool

    def decode(self, text: str | None, element: etree.Element | None = None) -> Fact:
        explicit = bool(text) if self.prop.storage == "text" else text is not None
        if text is None and self.prop.default is not None:
            text = str(self.prop.default)
        if text is None and self.prop.required:
            return Unreadable()
        value = None
        if text is not None:
            value = (
                FieldReader.decode_value(self.key, text, element)
                if element is not None
                else decode_property_value(self.key, text)
            )
        if self.coordinate:
            return Initial(cast(CoordinateValue | None, value), explicit)
        if self.key == CONTENT and element is not None:
            value = decode_marker(element.get(_KEYWORD), text) or value
        elif self.key == Spectrum.data.property_id and isinstance(value, str):
            value = NumericInput(Spectrum.samples.decode(value))
        elif self.key == PlasmidMarker.value.property_id and isinstance(value, str):
            value = NumericInput(PlasmidMarker.numeric_value.decode(value))
        return InitialParameter(value, explicit)

    def read(self, element: etree.Element) -> Fact:
        try:
            return self.decode(read_property_value(element, self.prop, self.key), element)
        except CodecError:
            return Unreadable()


def _inputs(spec: str) -> dict[str, _Input]:
    kind = OBJECT_BY_SPEC_ID[spec]
    parameters = PARAMETERS.get(kind, frozenset())
    result: dict[str, _Input] = {}
    for key, prop in OBJECT_METADATA[spec].properties.items():
        if prop.reference_target or (prop.storage == "text" and prop.datatype != "spectrum_data"):
            continue
        coordinate = binding_on(kind, key) is not None
        if coordinate or key in parameters:
            result[key] = _Input(key, prop, coordinate)
    return result


_BY_KEY = {spec: _inputs(spec) for spec in OBJECT_BY_SPEC_ID}
_CONTEXTS = {
    spec: context for spec, kind in OBJECT_BY_SPEC_ID.items() if (context := CONTEXTS.get(kind))
}
_DEPENDENT = {(spec, key): _BY_KEY[spec][dependent] for spec, (key, dependent) in _CONTEXTS.items()}
_BY_NAME = {
    spec: {
        name: field
        for field in fields.values()
        if field.prop.storage != "text"
        for name in property_xml_names(field.prop)
    }
    for spec, fields in _BY_KEY.items()
}
_BY_TEXT = {
    spec: field
    for spec, fields in _BY_KEY.items()
    for field in fields.values()
    if field.prop.storage == "text"
}
_DEFAULTS = {
    field.key: field.decode(None) for fields in _BY_KEY.values() for field in fields.values()
}


_EMPTY: Mapping[str, Fact] = MappingProxyType({})


def _row(element: etree.Element, spec: str) -> dict[str, Fact]:
    fields = _BY_NAME[spec]
    row = {
        field.key: field.read(element)
        for name in element.keys()
        if (field := fields.get(name)) is not None
    }
    if direct := _BY_TEXT.get(spec):
        row[direct.key] = direct.read(element)
    # Even the default for a missing value can depend on a declared type.
    if context := _CONTEXTS.get(spec):
        key, dependent = context
        if key in row and dependent not in row:
            row[dependent] = _BY_KEY[spec][dependent].read(element)
    return row


class FrameIndex:
    """Locate authored axes by immediate group or by a transported branch."""

    def __init__(self) -> None:
        self._paths: dict[etree.Element, tuple[etree.Element, ...]] = {}
        self._direct: dict[etree.Element, set[etree.Element]] = {}
        self._branches: dict[etree.Element, set[etree.Element]] = {}

    def __bool__(self) -> bool:
        return bool(self._direct)

    def carries(self, scope: etree.Element) -> bool:
        return scope in self._branches

    def has_members(self, group: etree.Element) -> bool:
        return group in self._direct

    def _path(self, row: etree.Element) -> tuple[etree.Element, ...]:
        host = row.getparent()
        if host is None:
            return ()
        path = [host]
        # A top-level host can later join a group. A table cell or private
        # abbreviation starts its own sheet, beyond the outer gesture's reach.
        for parent in host.iterancestors():
            spec = spec_id_for(parent)
            if spec == Group.__spec_id__:
                path.append(parent)
                continue
            if spec == Page.__spec_id__ and len(path) > 1:
                path.append(parent)
            break
        return tuple(path)

    def _set(self, row: etree.Element, path: tuple[etree.Element, ...]) -> None:
        old = self._paths.get(row, ())
        if old == path:
            return
        if old:
            del self._paths[row]
            for branch in old:
                self._branches[branch].remove(row)
                if not self._branches[branch]:
                    del self._branches[branch]
            if len(old) > 1:
                self._direct[old[1]].remove(row)
                if not self._direct[old[1]]:
                    del self._direct[old[1]]
        if path:
            self._paths[row] = path
            for branch in path:
                self._branches.setdefault(branch, set()).add(row)
            if len(path) > 1:
                self._direct.setdefault(path[1], set()).add(row)

    def preserve(self, row: etree.Element, undo: ExitStack) -> None:
        undo.callback(self._set, row, self._paths.get(row, ()))

    def update(self, row: etree.Element, value: Fact | None = None) -> None:
        active = isinstance(value, InitialParameter) and isinstance(value.value, LocalAxes)
        self._set(row, self._path(row) if active else ())

    def reparent(self, branches: Iterable[etree.Element], undo: ExitStack) -> None:
        for branch in branches:
            for row in tuple(self._branches.get(branch, ())):
                self.preserve(row, undo)
                self._set(row, self._path(row))

    def members(
        self, groups: Iterable[etree.Element], branches: Iterable[etree.Element]
    ) -> Iterator[tuple[etree.Element, etree.Element]]:
        rows: set[etree.Element] = set()
        for group in groups:
            rows.update(self._direct.get(group, ()))
        for branch in branches:
            rows.update(self._branches.get(branch, ()))
        for row in rows:
            if len(path := self._paths[row]) > 1:
                yield path[1], path[0]


class Importer:
    """XML owns spelling. The logical basis owns each decoded geometric value."""

    def __init__(self) -> None:
        self.basis = Basis()
        self._keys: dict[etree.Element, ComponentKey] = {}
        self.frames = FrameIndex()

    def clear(self) -> None:
        self._keys.clear()
        self.basis.rows.clear()
        self.frames = FrameIndex()

    def remove(self, element: etree.Element) -> None:
        if spec_id_for(element) == Annotation.__spec_id__:
            self.frames.update(element)
        if identity := self._keys.pop(element, None):
            self.basis.rows.pop(identity, None)

    def preserve(self, element: etree.Element, spec: str, key: str | None, undo: ExitStack) -> None:
        """Keep a detached row or changed fact, including the original component identity."""
        if key is not None and key not in _BY_KEY[spec]:
            return
        if (identity := self._keys.get(element)) is None:
            if key is not None:
                undo.callback(self.remove, element)
            return
        row = self.basis.rows[identity]
        if spec == Annotation.__spec_id__:
            self.frames.preserve(element, undo)
        if key is None:
            undo.callback(self._keys.__setitem__, element, identity)
            undo.callback(self.basis.rows.__setitem__, identity, row)
        else:
            self._preserve(row, key, undo)
            if field := _DEPENDENT.get((spec, key)):
                self._preserve(row, field.key, undo)

    @staticmethod
    def _preserve(row: dict[str, Fact], key: str, undo: ExitStack) -> None:
        if key in row:
            undo.callback(row.__setitem__, key, row[key])
        else:
            undo.callback(row.pop, key, None)

    def imported(self, element: etree.Element, *, live: bool) -> Mapping[str, Fact]:
        """Use the same facts for source eligibility, local controls and field reads."""
        if live:
            # Writable XML can change without notifying the document until reindex().
            spec = spec_id_for(element)
            return MappingProxyType(_row(element, spec)) if spec else _EMPTY
        if identity := self._keys.get(element):
            return MappingProxyType(self.basis.rows[identity])
        return _EMPTY

    def add(self, element: etree.Element, spec: str) -> None:
        if not _BY_KEY[spec]:
            return
        self.remove(element)
        if row := _row(element, spec):
            self._keys[element] = self.basis.attach(row)
            if spec == Annotation.__spec_id__:
                self.frames.update(element, row.get(CONTENT))

    def replace(self, element: etree.Element, spec: str, key: str) -> None:
        if field := _BY_KEY[spec].get(key):
            if (identity := self._keys.get(element)) is None:
                identity = self._keys[element] = self.basis.attach({})
            row = self.basis.rows[identity]
            row[key] = field.read(element)
            if dependent := _DEPENDENT.get((spec, key)):
                row[dependent.key] = dependent.read(element)
            if spec == Annotation.__spec_id__:
                self.frames.update(element, row.get(CONTENT))

    def read(self, element: etree.Element, spec: str, key: str) -> Fact | None:
        if key not in _BY_KEY.get(spec, ()):
            return None
        if identity := self._keys.get(element):
            if fact := self.basis.get(identity, key):
                return fact
        return _DEFAULTS[key]
