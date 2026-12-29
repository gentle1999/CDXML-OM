"""Resolve generated property metadata to XML codecs."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from cdxml_om._generated._metadata import PROPERTY_METADATA
from cdxml_om._generated._metadata.types import PropertyMetadata
from cdxml_om.core.errors import CodecError
from cdxml_om.core.values import EnhancedStereoGroup, LineHeightMode, OvalStyle, RectangleStyle

from .base import Codec, validate_xml_text
from .enums import EnumCodec
from .geometry import BOUNDING_BOX, CURVE_2D, CURVE_3D, POINT_2D, POINT_3D
from .lists import ElementListCodec, GenericListCodec, UInt16ListCodec
from .object_tag import ObjectTagValueCodec
from .scalars import (
    BooleanCodec,
    FloatCodec,
    HexBytesCodec,
    IntegerCodec,
    NumberCodec,
    NumberOrEnumCodec,
    ObjectIDListCodec,
    RepresentAttributeCodec,
    SpectrumDataCodec,
    StringCodec,
)

_CODECS: Mapping[str, Codec[object]] = MappingProxyType(
    {
        "string": StringCodec(),
        "spectrum_data": SpectrumDataCodec(),
        "hex_bytes": HexBytesCodec(),
        "integer": IntegerCodec(),
        "line_height": NumberOrEnumCodec(LineHeightMode.AUTO, fractional=True),
        "caption_line_height": NumberOrEnumCodec(*LineHeightMode, fractional=True),
        "enhanced_stereo_type": NumberOrEnumCodec(*EnhancedStereoGroup),
        "rectangle_type": NumberOrEnumCodec(*RectangleStyle),
        "angular_size": NumberCodec(),
        "number": NumberCodec(),
        "oval_type": NumberOrEnumCodec(*OvalStyle),
        "represent_attribute": RepresentAttributeCodec(),
        "object_id": IntegerCodec(),
        "float": FloatCodec(),
        "bool": BooleanCodec(),
        "object_id_list": ObjectIDListCodec(),
        "enum": EnumCodec(),
        "bond_order": EnumCodec(),
        "point_2d": POINT_2D,
        "point_3d": POINT_3D,
        "bounding_box": BOUNDING_BOX,
        "curve_points2d": CURVE_2D,
        "curve_points3d": CURVE_3D,
        "uint16_list": UInt16ListCodec(),
        "element_list": ElementListCodec(),
        "generic_list": GenericListCodec(),
        "object_tag_value": ObjectTagValueCodec(),
    }
)


def _codec_name(prop: PropertyMetadata) -> str:
    return "enum" if prop.enum is not None else prop.codec


def _resolve(
    property_id: str, raw_value: str | None = None
) -> tuple[PropertyMetadata, Codec[object]]:
    prop = PROPERTY_METADATA[property_id]
    name = _codec_name(prop)
    codec = _CODECS.get(name)
    if codec is None:
        raise CodecError(
            f"unsupported codec {name!r} for property {property_id!r}",
            property_id=property_id,
            raw_value=raw_value,
        )
    return prop, codec


def supports_property_codec(property_id: str) -> bool:
    """Return whether both directions are available for a generated property."""
    return _codec_name(PROPERTY_METADATA[property_id]) in _CODECS


def decode_property_value(
    property_id: str,
    raw_value: str,
    *,
    context_attributes: Mapping[str, str] | None = None,
) -> object:
    """Decode one attribute using its generated property metadata."""
    prop, codec = _resolve(property_id, raw_value)
    return codec.parse_with_context(raw_value, property_id, prop, context_attributes)


def encode_property_value(
    property_id: str,
    value: object,
    *,
    context_attributes: Mapping[str, str] | None = None,
    coerce: bool = False,
) -> str:
    """Format a strict codec value or, for edits, first normalize field inputs."""
    prop, codec = _resolve(property_id)
    if coerce:
        value = codec.coerce_input(value, prop)
    formatted = codec.format_with_context(value, property_id, prop, context_attributes)
    return validate_xml_text(formatted, property_id, prop)


__all__ = ["Codec", "decode_property_value", "encode_property_value", "supports_property_codec"]
