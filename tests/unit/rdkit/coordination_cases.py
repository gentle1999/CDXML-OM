"""Reference local ligand identities shared by the ChemDraw save experiments."""

import csv
from collections import defaultdict
from itertools import count, groupby
from xml.etree import ElementTree as ET

from tests.paths import FIXTURES

TAGS = {"SP": "CHI_SQUAREPLANAR", "TB": "CHI_TRIGONALBIPYRAMIDAL", "OH": "CHI_OCTAHEDRAL"}
PERSPECTIVE = FIXTURES / "rdkit" / "dative-perspective.zip"
DATIVE_GRAPHS = {
    "TB": "N->[Fe+2](<-O)(<-[Cl-])(<-[Br-])<-[I-]",
    "OH": "N->[Co+3](<-O)(<-[Cl-])(<-[Br-])(<-[I-])<-[F-]",
}
DATIVE_SHEETS = {
    f"Assay-Dative-{kind}-{k // 12 + 1}.cdxml": (kind, range(k + 1, min(k + 12, n) + 1))
    for kind, n in (("TB", 20), ("OH", 30))
    for k in range(0, n, 12)
}


def _references():
    # Each group is one fragment. The two platinum centres in one of the
    # disconnected drawings must be evaluated independently.
    groups = defaultdict(list)
    with (FIXTURES / "rdkit" / "native-coordination.tsv").open(encoding="utf-8") as source:
        rows = csv.DictReader(source, delimiter="\t")
        for (name, _), centers in groupby(rows, key=lambda r: (r["file"], r["fragment"])):
            groups[name].append(list(centers))
    return groups


REFERENCES = _references()


def bare_drawing(data, *, hydrogens=True, spatial=False):
    """Discard even Geometry, BondOrdering, text, AtomID, document metadata and Z order."""
    index = count(32000, -1)
    result = ET.fromstring('<CDXML><page BoundingBox="0 0 1400 1400"/></CDXML>')
    keep = ("Element", "NumHydrogens") if hydrogens else ("Element",)
    for source in ET.fromstring(data).iter("fragment"):
        fragment = ET.SubElement(result[0], "fragment", id=str(next(index)))
        ids = {}
        for node in source.findall("n"):
            values = {k: v for k, v in node.items() if k in keep}
            ids[node.get("id")] = str(next(index))
            # Rotate, translate, scale and round back to ChemDraw precision.
            x, y = map(float, node.get("p").split())
            point = f"{750 + 0.9 * x - 1.2 * y:.2f} {40 + 1.2 * x + 0.9 * y:.2f}"
            if spatial and node.get("xyz"):
                values["xyz"] = point + " " + node.get("xyz").split()[2]
            ET.SubElement(fragment, "n", values, id=ids[node.get("id")], p=point)
        for edge in reversed(source.findall("b")):
            start, end = ids[edge.get("B")], ids[edge.get("E")]
            style = edge.get("Display", "Solid")
            if style.endswith("Begin"):
                start, end = end, start
                style = style.removesuffix("Begin") + "End"
            ET.SubElement(
                fragment,
                "b",
                B=start,
                E=end,
                Order=edge.get("Order", "1"),
                Display=style,
                id=str(next(index)),
            )
    return ET.tostring(result)


def reference_tag(center, original, local, hydrogens):
    order = tuple(original.index(ligand) for ligand in local)
    mapped = center.remap((*order, *range(len(local), center.capacity)))
    return mapped.normalized(hydrogens).tag
