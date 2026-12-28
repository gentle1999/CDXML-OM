"""Index schema IDs and derive a single read, write and creation contract per field."""

from __future__ import annotations

from dataclasses import dataclass

from tools.schema_compiler.codec_specs import DATATYPE_CODECS, ValueView
from tools.schema_compiler.ir import PropertySpec, Schema


@dataclass(frozen=True, slots=True)
class FieldType:
    """The generated descriptor and its types on each side of the API."""

    descriptor: str
    argument: str
    python_type: str
    write_type: str
    creation_type: str


def _nullable(value: str, nullable: bool) -> str:
    return f"{value} | None" if nullable else value


def _creation(prop: PropertySpec, accepted: str) -> str:
    if prop.name == "id":
        # Omission or None requests allocation, even when a local ID is required.
        return _nullable(accepted, prop.required)
    if prop.required and prop.default is None:
        return f"Required[{accepted}]"
    return accepted


class SchemaIndex:
    """Index a schema once, preserving canonical declaration order."""

    def __init__(self, schema: Schema) -> None:
        self.objects = {obj.id: obj for obj in schema.objects}
        self.properties = {prop.id: prop for prop in schema.properties}
        self.datatypes = {datatype.id: datatype for datatype in schema.datatypes}
        self.enums = {enum.id: enum for enum in schema.enums}

    def value_view(self, prop: PropertySpec) -> ValueView | None:
        datatype = self.datatypes.get(prop.datatype)
        if datatype is None or prop.enum is not None or prop.reference is not None:
            return None
        spec = DATATYPE_CODECS.get(prop.codec or datatype.codec)
        return spec.view if spec is not None else None

    def _scalar(self, prop: PropertySpec) -> tuple[str, tuple[str, ...]]:
        """Pair the decoded type with any extra representations accepted for edits."""
        if prop.enum is not None:
            enum = self.enums[prop.enum]
            if enum.representation == "intflag":
                return enum.python_name, ("float",)
            if any(member.cdx_value is not None for member in enum.values):
                return enum.python_name, ("int",)
            return enum.python_name, ()
        datatype = self.datatypes[prop.datatype]
        spec = DATATYPE_CODECS.get(prop.codec or datatype.codec)
        return datatype.python_type, spec.extra_inputs if spec else ()

    def field_type(self, prop: PropertySpec) -> FieldType:
        ref = prop.reference
        if ref is not None:
            target = ref.target_type
            value = "CDXMLElement" if target == "*" else self.objects[target].python_name
            if ref.many:
                item = _nullable(value, ref.null_sentinel is not None)
                accepted = _nullable(f"InputSequence[{item}]", not prop.required)
                return FieldType(
                    "RequiredRefListField" if prop.required else "RefListField",
                    item,
                    f"tuple[{item}, ...]",
                    accepted,
                    _creation(prop, accepted),
                )
            extra: tuple[str, ...] = ()
        else:
            value, extra = self._scalar(prop)

        # Clearing an optional field restores its default. Its read type may stay non-null.
        optional = not prop.required
        read = _nullable(value, optional and prop.default is None)
        accepted = _nullable(" | ".join((value, *extra)), optional)
        creation = _creation(prop, accepted)
        if prop.name == "id" and all(
            self.objects[key].id_scope == "document" for key in prop.owners
        ):
            return FieldType("ReadOnlyField", read, read, "Never", creation)
        if accepted != read:
            if optional and prop.default is not None:
                extra += ("None",)
            arguments = f"{read}, {' | '.join(extra)}"
            return FieldType("InputField", arguments, read, accepted, creation)
        return FieldType("RefField" if ref else "Field", read, read, accepted, creation)
