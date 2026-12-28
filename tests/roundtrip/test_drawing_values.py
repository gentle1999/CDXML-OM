"""Keep real drawing attributes typed without rewriting their source spellings."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.coverage.feature_recipe_support import (
    XML_TYPE_OVERRIDES_BY_ATTRIBUTE,
    XML_TYPE_OVERRIDES_BY_OWNER_ATTRIBUTE,
)
from tests.paths import FIXTURES, ROOT

from cdxml_om import (
    CDXMLDocument,
    EnhancedStereoGroup,
    LineHeightMode,
    OvalStyle,
    Point2D,
    Point3D,
    PositioningType,
    RectangleStyle,
)
from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om.core.schema.bindings import SPEC_ID_BY_XML_TAG

# The feature recipes independently specify scalar types. These additional
# fields include ChemDraw extensions and names with a legacy integer form.
_SCALARS = {cls.__name__: cls for cls in (int, float, bool, bytes, str, Point3D)}
_TYPES = {
    **{key: (_SCALARS[name],) for key, name in XML_TYPE_OVERRIDES_BY_ATTRIBUTE.items()},
    "ShowPrimeLabels": (bool,),
    "PositioningOffset": (Point2D,),
    "PositioningType": (PositioningType,),
    "LineHeight": (LineHeightMode, int),
    "LabelLineHeight": (LineHeightMode, int),
    "CaptionLineHeight": (LineHeightMode, int),
    "RectangleType": (RectangleStyle, int),
    "OvalType": (OvalStyle, int),
    "EnhancedStereoType": (EnhancedStereoGroup, int),
}
_NAMES = {
    (tag, prop.xml_name): prop.name
    for tag, key in SPEC_ID_BY_XML_TAG.items()
    for prop in OBJECT_METADATA[key].properties.values()
    if prop.storage == "attribute"
}


@pytest.mark.parametrize(
    "directory",
    [FIXTURES / "chemdraw", FIXTURES / "literature", FIXTURES / "corpus", ROOT / "examples"],
    ids=lambda path: path.name,
)
def test_known_drawing_attributes_read_back_as_typed_values(directory: Path) -> None:
    observed = set()
    for path in sorted(directory.rglob("*.cdxml")):
        doc = CDXMLDocument.from_file(path)
        before = doc.to_string()
        for element in doc.tree.iter("*"):
            if element.tag not in SPEC_ID_BY_XML_TAG:
                continue
            for name in element.keys():
                key = element.tag, name
                owner_type = XML_TYPE_OVERRIDES_BY_OWNER_ATTRIBUTE.get(key)
                expected = (_SCALARS[owner_type],) if owner_type else _TYPES.get(name)
                if expected is None:
                    continue
                value = getattr(doc.wrap(element), _NAMES[key])
                assert type(value) in expected, (path, key, type(value))
                observed.add(key)
        assert doc.to_string() == before, path
    assert observed, directory
