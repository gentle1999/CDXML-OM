"""Additional typed views of mixed or application-defined CDXML values."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Generic, Never, Self, TypeVar, cast, overload

from cdxml_om.core.errors import CodecError, MutationError
from cdxml_om.core.fields import FieldDescriptor
from cdxml_om.core.models import CDXMLElement

Stored = TypeVar("Stored")
Value = TypeVar("Value")
Input = TypeVar("Input")


@dataclass(frozen=True, slots=True)
class NumericInput:
    """An imported measurement whose public CDXML field is a literal string."""

    value: float | tuple[float, ...]


class _View(ABC, Generic[Stored, Value, Input]):
    """Use the imported measurement or decode an unmanaged or malformed field lazily."""

    def __init__(self, field: FieldDescriptor[Stored]) -> None:
        self._field = field

    @overload
    def __get__(self, instance: None, owner: type[CDXMLElement] | None = None) -> Self: ...

    @overload
    def __get__(self, instance: CDXMLElement, owner: type[CDXMLElement] | None = None) -> Value: ...

    def __get__(
        self, instance: CDXMLElement | None, owner: type[CDXMLElement] | None = None
    ) -> Value | Self:
        if instance is None:
            return self
        if source := instance.document.__cdxml_numeric__(instance, self._field.property_id):
            return cast(Value, source.value)
        return self.decode(self._field.__get__(instance))

    def __set__(self, instance: CDXMLElement, value: Input) -> None:
        # Keep asymmetric accessors on one class, as for InputField.
        self._check_input(value)
        instance.__cdxml_write_field__(self._field, value)

    def _check_input(self, value: object) -> None:
        raise MutationError("this view is read-only", property_id=self._field.property_id)

    @abstractmethod
    def decode(self, value: Stored) -> Value: ...

    def _number(self, token: str, source: str) -> float:
        try:
            number = float(token)
        except ValueError:
            number = math.nan
        if "_" in token or not math.isfinite(number):
            raise CodecError(
                f"{self._field.property_id} expected a finite number, got {token!r}",
                property_id=self._field.property_id,
                raw_value=source,
            )
        return number


class NumericValue(_View[int | float | str, int | float, Never]):
    """Read a numeric tag without changing its declared type or original spelling."""

    def decode(self, value: int | float | str) -> int | float:
        return self._number(value, value) if isinstance(value, str) else value


class SpectrumSamples(_View[str, tuple[float, ...], tuple[float, ...] | list[float]]):
    """Read and replace a series of whitespace-separated numeric spectrum samples."""

    def decode(self, value: str) -> tuple[float, ...]:
        return tuple(self._number(token, value) for token in value.split())

    def _check_input(self, value: object) -> None:
        if not isinstance(value, (tuple, list)):
            raise MutationError(
                "expected a list or tuple of samples", property_id=self._field.property_id
            )
