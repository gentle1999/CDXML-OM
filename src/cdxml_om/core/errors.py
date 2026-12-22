"""Structured errors raised by document parsing and typed access."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from cdxml_om.core.registry import ObjectReference


class CDXMLError(Exception):
    """Base class for CDXML-OM errors."""


class ParseError(CDXMLError):
    """The input is malformed XML or is not a CDXML document."""


class CodecError(CDXMLError):
    """A known XML value cannot be decoded using its schema codec."""

    def __init__(
        self,
        message: str,
        *,
        property_id: str | None = None,
        raw_value: str | None = None,
        xml_tag: str | None = None,
    ) -> None:
        super().__init__(message)
        self.property_id = property_id
        self.raw_value = raw_value
        self.xml_tag = xml_tag


class ReferenceResolutionError(CDXMLError):
    """A typed object-ID reference is missing, invalid, or ambiguous."""


class ResourceResolutionError(CDXMLError):
    """A typed font/color link is missing, invalid, or ambiguous in its scope."""

    def __init__(
        self,
        message: str,
        *,
        property_id: str,
        resource_value: int | None,
        reason: str,
    ) -> None:
        super().__init__(message)
        self.property_id = property_id
        self.resource_value = resource_value
        self.reason = reason


class MutationError(CDXMLError):
    """A typed edit or child-object operation cannot be applied safely."""

    def __init__(self, message: str, *, property_id: str | None = None) -> None:
        super().__init__(message)
        self.property_id = property_id


class ObjectDeletionError(MutationError):
    """Safe deletion was refused because external references remain."""

    def __init__(
        self,
        message: str,
        *,
        target_id: int | None,
        references: tuple[ObjectReference, ...],
    ) -> None:
        super().__init__(message)
        self.target_id = target_id
        self.references = references


class IDAllocationError(MutationError):
    """No unused positive uint32 object ID remains in the document."""


__all__ = [
    "CDXMLError",
    "CodecError",
    "IDAllocationError",
    "MutationError",
    "ObjectDeletionError",
    "ParseError",
    "ReferenceResolutionError",
    "ResourceResolutionError",
]
