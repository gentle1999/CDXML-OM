"""XML observations for review. Object order and identifiers can change on save."""

from __future__ import annotations

from collections import Counter
from math import isfinite
from pathlib import Path
from typing import Any

from lxml import etree

from cdxml_om import CDXMLDocument
from tools.skydive.plan import CREATE, Task, digest
from tools.skydive.targets import TARGETS


def _short(value: str) -> str:
    if len(value) <= 240:
        return value
    return f"{value[:80]}… ({len(value)} chars, sha256={digest(value.encode())})"


def _fields(document: CDXMLDocument) -> dict[str, str]:
    """Keep child order, expanded names, attributes, non-layout text, comments and PIs."""
    fields: dict[str, str] = {}
    for node in document.tree.getroot().iter():
        path = document.tree.getpath(node)
        if isinstance(node.tag, str):
            fields[path] = node.tag
            for name, value in sorted(node.attrib.items()):
                fields[f"{path}/@{name}"] = _short(value)
            if node.text and (node.text.strip() or node.tag == "s"):
                fields[f"{path}/text()"] = _short(node.text)
        else:
            fields[path] = _short(etree.tostring(node, encoding="unicode", with_tail=False))
        if node.tail and node.tail.strip():
            fields[f"{path}/tail()"] = _short(node.tail)
    return fields


def _counts(document: CDXMLDocument) -> dict[str, int]:
    return dict(Counter(e.tag for e in document.tree.getroot().iter() if isinstance(e.tag, str)))


def _reaction_roles(document: CDXMLDocument) -> list[dict[str, int]]:
    """Count explicit links by role in each step. ChemDraw can reassign object IDs."""
    return [
        {
            name: len(value.split())
            for name, value in step.attrib.items()
            if name.startswith("ReactionStep")
        }
        for step in document.tree.getroot().iter("step")
    ]


def _bond_values(document: CDXMLDocument) -> dict[tuple[str, str, str], dict[str, str]]:
    """Use only unique bond IDs with the same ordered endpoints in both files."""
    bonds = list(document.tree.getroot().iter("b"))
    counts = Counter(b.get("id") for b in bonds)
    values: dict[tuple[str, str, str], dict[str, str]] = {}
    for bond in bonds:
        key, begin, end = bond.get("id"), bond.get("B"), bond.get("E")
        if key and begin and end and counts[key] == 1:
            # ChemDraw omits the ordinary single order and solid display.
            values[key, begin, end] = {
                "Order": bond.get("Order", "1"),
                "Display": bond.get("Display", "Solid"),
            }
    return values


def _coordinate(source: CDXMLDocument, saved: CDXMLDocument) -> dict[str, object]:
    """Compare only an unambiguous match of the original ID, never infer a remapping."""
    node = source.pages[0].fragments[0].nodes[0]
    before = node.position
    assert before is not None
    info: dict[str, object] = {"id": node.id, "input": [before.x, before.y]}
    matches = [e for e in saved.tree.getroot().iter("n") if e.get("id") == str(node.id)]
    if len(matches) == 1:
        coords = matches[0].get("p", "").split()
        if len(coords) == 2:
            x, y = map(float, coords)
            if not isfinite(x) or not isfinite(y):
                raise ValueError("non-finite target node position")
            info["output"] = [x, y]
            info["delta"] = [round(x - before.x, 8), round(y - before.y, 8)]
    return info


def _box_size(value: str | None) -> tuple[float, float] | None:
    if not value:
        return None
    try:
        left, top, right, bottom = map(float, value.split())
    except ValueError:
        return None
    if not all(map(isfinite, (left, top, right, bottom))):
        return None
    return abs(right - left), abs(bottom - top)


def _small_cells(saved: CDXMLDocument) -> list[str]:
    """Flag cells narrower or shorter than their labels, independent of origin."""
    paths: list[str] = []
    for cell in saved.tree.findall(".//table/page"):
        size = _box_size(cell.get("BoundsInParent") or cell.get("BoundingBox"))
        if size is None:
            continue
        for text in cell.findall("t"):
            label = _box_size(text.get("BoundingBox"))
            if label and (label[0] > size[0] or label[1] > size[1]):
                paths.append(saved.tree.getpath(cell))
                break
    return paths


def inspect_output(
    task: Task, original: bytes | None, output: bytes, warnings: list[str]
) -> dict[str, Any]:
    saved = CDXMLDocument.from_string(output)
    report = saved.validate()
    result: dict[str, Any] = {
        "counts": _counts(saved),
        "creation_program": saved.tree.getroot().get("CreationProgram"),
        "errors": [issue.code for issue in report.errors],
        "warnings": [issue.code for issue in report.warnings],
        "application_warnings": {
            saved.tree.getpath(node): node.get("Warning")
            for node in saved.tree.getroot().iter()
            if isinstance(node.tag, str) and node.get("Warning")
        },
    }
    if result["application_warnings"]:
        warnings.append("chemdraw_warning")
    if report.errors or report.warnings:
        warnings.append("xml_validation")
    if not saved.pages:
        warnings.append("no_page")

    after = _fields(saved)
    if task.scenario == CREATE:
        # A source file must survive the same two parse/serialize cycles as corpus entries.
        doc = saved
        for cycle in (1, 2):
            doc = CDXMLDocument.from_string(doc.to_string())
            if list(_fields(doc).items()) != list(after.items()):
                warnings.append(f"roundtrip_{cycle}_changed")
        result["xml_fields"] = after
        stem = Path(task.output).stem
        target = TARGETS[stem]
        result["target_xpath"] = target
        result["target_hint_found"] = bool(saved.tree.xpath(f"boolean({target})"))
        if not result["target_hint_found"]:
            warnings.append("target_indicator_missing")
        if stem == "bond-three-center" and saved.tree.xpath("//n[@NodeType='MultiAttachment']"):
            # An attachment point joined by a single bond is a separate representation.
            result["multi_attachment_nodes"] = saved.tree.xpath(
                "//n[@NodeType='MultiAttachment']/@id"
            )
            warnings.append("multi_attachment_present")
        if stem == "document-tables":
            if small := _small_cells(saved):
                result["undersized_cells"] = small
                warnings.append("table_cell_smaller_than_text")
            if labels := saved.tree.xpath("//table/page//n/t"):
                result["table_cell_atom_labels"] = [saved.tree.getpath(label) for label in labels]
                warnings.append("table_cell_atom_labels")
        if "chemdraw" not in (result["creation_program"] or "").casefold():
            warnings.append("check_export_origin")
        return result

    assert original is not None
    source = CDXMLDocument.from_string(original)
    before = _fields(source)
    result["input_counts"] = _counts(source)
    if len(source.pages) != len(saved.pages):
        warnings.append("page_count_changed")
    roles = _reaction_roles(source)
    saved_roles = _reaction_roles(saved)
    if roles != saved_roles:
        result["reaction_roles"] = {"input": roles, "output": saved_roles}
        warnings.append("reaction_role_counts_changed")
    original_bonds, saved_bonds = _bond_values(source), _bond_values(saved)
    for attribute in ("Order", "Display"):
        changed = {
            key[0]: [original_bonds[key][attribute], saved_bonds[key][attribute]]
            for key in sorted(original_bonds.keys() & saved_bonds.keys())
            if original_bonds[key][attribute] != saved_bonds[key][attribute]
        }
        if changed:
            result.setdefault("bond_changes", {})[attribute] = changed
            warnings.append(f"bond_{attribute.lower()}_changed")
    if len(source.tree.findall("page/t")) > len(saved.tree.findall("page/t")) and (
        len(source.tree.findall(".//n/t")) < len(saved.tree.findall(".//n/t"))
    ):
        warnings.append("check_text_converted_to_atom_label")
    changes = {
        field: [before.get(field), after.get(field)]
        for field in sorted(before.keys() | after.keys())
        if before.get(field) != after.get(field)
    }
    result["changes"] = changes
    if any(
        path.startswith(("/CDXML/page", "/CDXML/fonttable", "/CDXML/colortable"))
        for path in changes
    ):
        warnings.append("content_or_resources_changed")
    if result["counts"] != result["input_counts"]:
        warnings.append("object_counts_changed")
    if task.id.startswith(("B", "C")):
        position = result["first_node"] = _coordinate(source, saved)
        if position.get("delta") != [0, 0]:
            warnings.append("position_changed_or_id_unmatched")
    if task.id.startswith("H"):
        marker = "retain-" + task.id
        result["marker_found"] = any(marker in value for value in after.values())
        if not result["marker_found"]:
            warnings.append("extension_marker_missing")
    return result
