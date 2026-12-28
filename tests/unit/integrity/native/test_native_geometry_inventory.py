"""Exercise the typed input and its projected output for every declared owner of every slot."""

from itertools import permutations

import pytest

from cdxml_om import CDXMLDocument
from cdxml_om._generated._metadata import OBJECT_METADATA, PROPERTY_METADATA
from cdxml_om.core.codecs import decode_property_value
from cdxml_om.core.models import unwrap
from cdxml_om.core.registry.fields import FieldReader
from cdxml_om.geometry.coordinates.bindings import COORDINATES, DIMENSIONS, MODES
from cdxml_om.geometry.coordinates.inputs import Initial
from cdxml_om.layout.logical import LogicalGeometry

_SAMPLES = {
    "point_2d": ("01.0 2", "4 5"),
    "point_3d": ("01.0 2 3", "4 5 6"),
    "bounding_box": ("01.0 2 3 4", "4 5 6 7"),
    "float": ("2.5", "3.5"),
    "curve_points2d": ("01.0 2 3 4 5 6 7 8", "3 4 5 6 7 8 9 10"),
    "curve_points3d": ("01.0 2 3 4 5 6 7 8 9 10 11 12", "3 4 5 6 7 8 9 10 11 12 13 14"),
    "bool": ("yes", "no"),
    "Side": ("left", "top"),
    "PositioningType": ("auto", "offset"),
}

# Give each kind a valid parent and the required children/references. A field
# round trip should not depend on whether its whole object can be drawn in SVG.
_ATTRIBUTES = {
    "b": {"B": "3", "E": "4"},
    "plasmidmarker": {"Name": "tick"},
    "objecttag": {"Name": "label"},
    "n": {"p": "12 30"},
}
_CONTENT = {"s": "L", "altgroup": "<fragment/>", "t": "<s>L</s>", "CDXML": "<page/>"}
_PARENTS = {
    "n": "<fragment>{}</fragment>",
    "b": '<fragment><n id="3" p="2 3"/><n id="4" p="20 3"/>{}</fragment>',
    "plasmidmarker": "<plasmidmap>{}</plasmidmap>",
    "plasmidregion": "<plasmidmap>{}</plasmidmap>",
    "gepband": "<gepplate><geplane>{}</geplane></gepplate>",
    "sgcomponent": "<stoichiometrygrid>{}</stoichiometrygrid>",
    "s": "<t>{}</t>",
    "tlcspot": "<tlcplate><tlclane>{}</tlclane></tlcplate>",
}


def _xml(kind, name, spelling, **companion):
    tag = OBJECT_METADATA[kind.__spec_id__].xml_tag
    fields = {**_ATTRIBUTES.get(tag, {}), name: spelling, **companion}
    attrs = " ".join(f'{k}="{v}"' for k, v in fields.items())
    member = f"<{tag} {attrs}>{_CONTENT.get(tag, '')}</{tag}>"
    if tag == "CDXML":
        return member
    if tag == "templategrid":
        member = "<page/>" + member
    elif tag != "page":
        member = "<page>" + _PARENTS.get(tag, "{}").format(member) + "</page>"
    return "<CDXML>" + member + "</CDXML>"


def _owner(doc, kind):
    return doc.root if isinstance(doc.root, kind) else next(iter(doc.find(kind)))


@pytest.mark.parametrize(
    ("slot", "kind"),
    [
        pytest.param(slot, kind, id=f"{kind.__name__}.{slot.name}")
        for slot in (*COORDINATES, *DIMENSIONS, *MODES)
        for kind in slot.owners
    ],
)
def test_native_control_survives_projection_and_rollback(slot, kind, monkeypatch):
    key = slot.property_id
    prop = PROPERTY_METADATA[key]
    source, replacement = _SAMPLES.get(prop.xml_name) or _SAMPLES[prop.codec]
    doc = CDXMLDocument.from_string(_xml(kind, prop.xml_name, source))
    assert doc.validate().is_valid
    original = doc.to_string()
    owner = _owner(doc, kind)
    raw = unwrap(owner)
    basis = doc._fields.layout._controls
    initial = basis.read(raw, kind.__spec_id__, key)
    assert initial == Initial(decode_property_value(key, source), explicit=True)
    target = decode_property_value(key, replacement)
    assert target != initial.value

    read = FieldReader.read_field

    def guarded(reader, element, property_id, **kw):
        assert element is not raw or property_id != key
        return read(reader, element, property_id, **kw)

    monkeypatch.setattr(FieldReader, "read_field", guarded)
    assert slot.read(owner) == initial.value
    with doc.transaction() as tx:
        setattr(owner, prop.name, target)
        tx.flush()
        assert slot.read(owner) == target
        doc.clear_geometry_cache()
        assert getattr(owner, prop.name) == target
        assert raw.get(prop.xml_name) == source
        assert basis.read(raw, kind.__spec_id__, key) is initial
        reopened = CDXMLDocument.from_string(doc.to_string())
        assert reopened.validate().is_valid
        assert slot.read(_owner(reopened, kind)) == target
        tx.rollback()
    assert doc.to_string() == original
    assert slot.read(owner) == initial.value


# With these fixtures only the following owners have potentially dependent frames.
# The empty document has no consumers of style defaults, and there are no captions.
# The same BoundingBox on an embedded image stores its unrotated placement.
_MEASURED_FRAMES = {
    "Arrow",
    "BioShape",
    "Curve",
    "Graphic",
    "PlasmidMap",
    "TLCPlate",
    "Table",
    "Text",
}
_SLOTS = (*COORDINATES, *DIMENSIONS, *MODES)
_PAIRS = {
    kind: tuple(permutations([slot for slot in _SLOTS if kind in slot.owners], 2))
    for kind in dict.fromkeys(kind for slot in _SLOTS for kind in slot.owners)
}


@pytest.mark.parametrize("kind", [kind for kind, pairs in _PAIRS.items() if pairs])
def test_cross_field_reads_wait_only_for_possible_followers(kind, monkeypatch):
    """Compare every ordered pair against an unconditional flush of the same edit."""
    for changed, observed in _PAIRS[kind]:
        a, b = PROPERTY_METADATA[changed.property_id], PROPERTY_METADATA[observed.property_id]
        initial, target = _SAMPLES.get(a.xml_name) or _SAMPLES[a.codec]
        other, _ = _SAMPLES.get(b.xml_name) or _SAMPLES[b.codec]
        source = _xml(kind, a.xml_name, initial, **{b.xml_name: other})
        direct = CDXMLDocument.from_string(source)
        lazy = CDXMLDocument.from_string(source)
        assert direct.validate().is_valid
        for doc in (direct, lazy):
            setattr(_owner(doc, kind), a.name, decode_property_value(changed.property_id, target))
        expected = direct.to_string()
        expected_value = observed.read(_owner(direct, kind))
        owner = _owner(lazy, kind)
        label = f"{kind.__name__}.{a.name} -> {b.name}"

        def unexpected_solve(*_args, label=label, **_kwargs):
            pytest.fail(f"read of an independent control executed a pending operation: {label}")

        with monkeypatch.context() as check:
            if b.name != "bounding_box" or kind.__name__ not in _MEASURED_FRAMES:
                check.setattr(LogicalGeometry, "apply", unexpected_solve)
            assert observed.read(owner) == expected_value, label
            assert observed.explicit(owner), label
        lazy.clear_geometry_cache()
        assert lazy.to_string() == expected, label
