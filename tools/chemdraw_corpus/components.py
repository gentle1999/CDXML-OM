"""Compare page contents independently of how Canvas generated the new object IDs."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import isclose

from lxml import etree

from cdxml_om._generated._metadata import OBJECT_METADATA
from cdxml_om.core.markers import Hint

from .records import CorpusError

_FIELDS = {
    model.chemdraw_tag or model.xml_tag: {p.xml_name: p for p in model.properties.values()}
    for model in OBJECT_METADATA.values()
}
_NUMBERS = {
    "float",
    "number",
    "integer",
    "angular_size",
    "bounding_box",
    "point_2d",
    "point_3d",
    "curve_points_2d",
    "curve_points_3d",
    "line_height",
    "caption_line_height",
}


def _index(root: etree.Element) -> dict[str, etree.Element]:
    """Use containment and stable same-kind paint order, including nested cell pages."""
    nodes: dict[str, etree.Element] = {}

    def visit(parent: etree.Element, path: str) -> None:
        counts: Counter[str] = Counter()
        for child in sorted(parent, key=lambda c: int(c.get("Z", "0"))):
            tag = child.tag
            if not isinstance(tag, str) or (not path and tag != "page"):
                continue
            if tag == "annotation" and child.get("Keyword") in tuple(Hint):
                continue
            counts[tag] += 1
            key = f"{path}/{tag}[{counts[tag]}]"
            nodes[key] = child
            visit(child, key)

    visit(root, "")
    return nodes


@dataclass(frozen=True)
class Components:
    rows: dict[str, dict[str, object]]
    counts: Counter[str]
    references: int
    defaults: dict[str, object]

    @classmethod
    def read(cls, data: bytes) -> Components:
        root = etree.fromstring(
            data, parser=etree.XMLParser(resolve_entities=False, no_network=True)
        )
        nodes = _index(root)
        if not nodes:
            raise CorpusError("no page components")
        colors: list[tuple[float, ...]] = [(0, 0, 0), (1, 1, 1)]
        colors.extend(
            tuple(float(row.get(k, "0")) for k in "rgb") for row in root.findall("colortable/color")
        )
        fonts = {row.get("id"): row.get("name") for row in root.findall("fonttable/font")}
        ids: dict[str, list[str]] = defaultdict(list)
        for path, node in nodes.items():
            if key := node.get("id"):
                ids[key].append(path)

        def resolve(key: str, endpoint: bool) -> str:
            candidates = ids[key]
            if endpoint:
                # Some originals reuse a node's number on an object tag.
                candidates = [p for p in candidates if nodes[p].tag != "objecttag"]
                if len(candidates) == 1 and nodes[candidates[0]].tag != "n":
                    raise CorpusError(f"expected a node as bond endpoint {key!r}")
            if len(candidates) != 1:
                raise CorpusError(f"expected one target for {key!r}, found {candidates}")
            return candidates[0]

        rows: dict[str, dict[str, object]] = {}
        counts: Counter[str] = Counter()
        references = 0
        for path, node in nodes.items():
            tag = str(node.tag)
            counts[tag] += 1
            row: dict[str, object] = {}
            if tag == "s":
                row["#text"] = node.text
            for key, raw in node.attrib.items():
                if key == "id":
                    continue
                prop = _FIELDS.get(tag, {}).get(key)
                if prop is None:
                    raise CorpusError(f"unmodelled {path}/@{key}")
                if prop.reference_target:
                    slots = raw.split()
                    references += len(slots)
                    row[key] = tuple(
                        None
                        if str(prop.reference_null_sentinel) == number
                        else resolve(number, tag == "b" and key in {"B", "E"})
                        for number in slots
                    )
                elif prop.resource_reference:
                    row[key] = (
                        fonts[raw] if prop.resource_reference.target == "font" else colors[int(raw)]
                    )
                else:
                    row[key] = raw
            rows[path] = row
        defaults: dict[str, object] = {
            "color": colors[int(root.get("color", "0"))],
            "LineWidth": root.get("LineWidth", "0.6"),
            "BoldWidth": root.get("BoldWidth", "2"),
            "CaptionFace": root.get("CaptionFace", "0"),
        }
        return cls(rows, counts, references, defaults)

    def _implicit(self, tag: str, path: str, field: str) -> object:
        """Only allow an extra explicit field if its value was already implied."""
        if field == "Z":
            return "0"
        if tag == "b" and field in ("BeginAttach", "EndAttach"):
            return "1"
        if tag == "t" and field == "Justification":
            return "Left"
        if tag in ("arrow", "graphic", "t") and field == "color":
            return self.defaults["color"]
        if tag == "s":
            caption = path.rsplit("/", 1)[0]
            parent = self.rows[caption]
            if field == "color":
                first = self.rows[caption + "/s[1]"]
                if "color" in first and first["color"] == parent.get("color"):
                    return self.defaults["color"]
                return parent.get("color", self.defaults["color"])
            if field == "face":
                # The logical text style exposes bold, italic, underline and script bits.
                face = parent.get("CaptionFace", self.defaults["CaptionFace"])
                if face == "65535":
                    face = self.defaults["CaptionFace"]
                return str(int(str(face)) & 0x67)
        if (tag == "arrow" and field in ("LineWidth", "BoldWidth")) or (
            tag == "graphic" and field == "LineWidth"
        ):
            return self.defaults[field]
        # Blank pages take their physical dimensions from the source paper box.
        if path == "/page[1]" and field in ("Width", "Height"):
            if box := self.rows[path].get("BoundingBox"):
                left, top, right, bottom = map(float, str(box).split())
                return right - left if field == "Width" else bottom - top
        raise CorpusError(f"{path} gained {field}")

    def compare(self, result: Components) -> None:
        missing = self.rows.keys() - result.rows.keys()
        added = result.rows.keys() - self.rows.keys()
        if missing or added:
            raise CorpusError(f"missing {sorted(missing)[:3]}, added {sorted(added)[:3]}")
        for path, before in self.rows.items():
            tag = path.rsplit("/", 1)[1].split("[", 1)[0]
            after = result.rows[path]
            for field in before.keys() | after.keys():
                if field not in after:
                    raise CorpusError(f"missing {path}/@{field}")
                expected = before[field] if field in before else self._implicit(tag, path, field)
                actual = after[field]
                if expected == actual:
                    continue
                if field != "#text" and _FIELDS[tag][field].datatype in _NUMBERS:
                    if _same_numbers(str(expected), str(actual)):
                        continue
                raise CorpusError(
                    f"{path}/@{field}: {str(expected)[:100]!r} != {str(actual)[:100]!r}"
                )


def _same_numbers(left: str, right: str) -> bool:
    a, b = left.split(), right.split()
    try:
        return len(a) == len(b) and all(
            isclose(float(x), float(y), rel_tol=0, abs_tol=1e-8) for x, y in zip(a, b, strict=True)
        )
    except ValueError:  # Named line heights must match literally.
        return False
