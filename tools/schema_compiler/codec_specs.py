"""The compiler's contract with runtime codecs. Safe to load before generation."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal


@dataclass(frozen=True, slots=True)
class ValueView:
    """An additional typed accessor over one existing storage field."""

    name: str
    descriptor: str


@dataclass(frozen=True, slots=True)
class CodecSpec:
    """One decoded value shape and any additional accepted input types."""

    kind: str
    python_type: str
    extra_inputs: tuple[str, ...] = ()
    module: Literal["geometry", "values"] | None = None
    view: ValueView | None = None
    symbols: str | None = None

    @property
    def runtime_names(self) -> tuple[str, ...]:
        if self.symbols:
            return self.python_type, self.symbols
        return (self.python_type,)


def _geometry(name: str, dimensions: int) -> CodecSpec:
    coordinates = ", ".join(["float"] * dimensions)
    return CodecSpec("geometry", name, (f"tuple[{coordinates}]", "list[float]"), "geometry")


def _integer_or_enum(name: str, symbols: str) -> CodecSpec:
    return CodecSpec("integer", name, module="values", symbols=symbols)


DATATYPE_CODECS = MappingProxyType(
    {
        "object_id": CodecSpec("integer", "int"),
        "integer": CodecSpec("integer", "int"),
        "line_height": CodecSpec("float", "LineHeight", module="values", symbols="LineHeightMode"),
        "caption_line_height": CodecSpec(
            "float", "CaptionLineHeight", module="values", symbols="LineHeightMode"
        ),
        "enhanced_stereo_type": _integer_or_enum("EnhancedStereoType", "EnhancedStereoGroup"),
        "rectangle_type": _integer_or_enum("RectangleType", "RectangleStyle"),
        "oval_type": _integer_or_enum("OvalType", "OvalStyle"),
        "represent_attribute": CodecSpec("integer", "RepresentAttribute", module="values"),
        "number": CodecSpec("float", "int | float"),
        "angular_size": CodecSpec("float", "int | float"),
        "string": CodecSpec("string", "str"),
        "hex_bytes": CodecSpec("structured", "bytes"),
        "spectrum_data": CodecSpec(
            "string",
            "str",
            ("tuple[float, ...]", "list[float]"),
            view=ValueView("samples", "SpectrumSamples"),
        ),
        "float": CodecSpec("float", "float"),
        "bool": CodecSpec("boolean", "bool"),
        "point_2d": _geometry("Point2D", 2),
        "point_3d": _geometry("Point3D", 3),
        "bounding_box": _geometry("BoundingBox", 4),
        "curve_points2d": CodecSpec("geometry", "tuple[Point2D, ...]"),
        "curve_points3d": CodecSpec("geometry", "tuple[Point3D, ...]"),
        "uint16_list": CodecSpec("sequence", "tuple[int, ...]"),
        "element_list": CodecSpec("structured", "ElementList", module="values"),
        "generic_list": CodecSpec("structured", "GenericList", module="values"),
        "object_tag_value": CodecSpec(
            "structured", "int | float | str", view=ValueView("numeric_value", "NumericValue")
        ),
    }
)
# These depend on the property's enum or reference metadata.
PROPERTY_CODECS = frozenset({"enum", "bond_order", "object_id_list"})
SUPPORTED_CODECS = frozenset(DATATYPE_CODECS) | PROPERTY_CODECS
VIEW_TYPES = tuple(sorted(spec.view.descriptor for spec in DATATYPE_CODECS.values() if spec.view))


# Keep imports and reserved names aligned with the supported value types.
RUNTIME_TYPES = MappingProxyType(
    {
        module: tuple(
            sorted(
                {
                    name
                    for spec in DATATYPE_CODECS.values()
                    if spec.module == module
                    for name in spec.runtime_names
                }
            )
        )
        for module in ("geometry", "values")
    }
)
