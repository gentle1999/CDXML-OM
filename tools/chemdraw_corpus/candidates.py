"""Prepare paired zero-edit and controlled-edit CDXML files for application checks."""

from __future__ import annotations

import hashlib
from pathlib import Path

from cdxml_om import (
    Arrow,
    Bond,
    BoundingBox,
    CDXMLDocument,
    Color,
    Curve,
    EmbeddedObject,
    Font,
    Graphic,
    Group,
    Node,
    Page,
    Point2D,
    Text,
    TLCSpot,
)
from cdxml_om.core.errors import CDXMLError

from .records import Corpus, CorpusError, encoded_json

EDIT_MODES = ("auto", "node-x", "text", "font", "color", "image-x")


def controlled_edit(document: CDXMLDocument, mode: str) -> str:
    """Change one typed value. Keep the original molecular operation reproducible."""
    if mode not in EDIT_MODES:
        raise CorpusError(f"unknown controlled edit: {mode}")
    if mode in {"auto", "node-x"}:
        for node in document.find(Node):
            position = node.position
            if position is not None:
                node.position = Point2D(position.x + 1, position.y)
                return "Move the first node 1.0 CDXML coordinate unit along +x."

    if mode in {"auto", "text", "font"}:
        for text in document.find(Text):
            if not isinstance(text.parent, (Page, Group)) or not text.runs:
                continue
            if mode == "font":
                run = text.runs[0]
                current = run.font_resource
                if current is None:
                    continue
                for font in document.find(Font):
                    if font.name != current.name:
                        run.font_resource = font
                        return (
                            f"Change the first run of text {text.id} from {current.name} "
                            f"to {font.name}."
                        )
            else:
                run = text.runs.all()[-1]
                run.content += "!"
                return f"Append ! to the last run of text {text.id}, preserving styles."

    if mode in {"auto", "image-x"}:
        for image in document.find(EmbeddedObject):
            box = image.bounding_box
            if box is not None:
                image.bounding_box = BoundingBox(box.left + 1, box.top, box.right + 1, box.bottom)
                return (
                    f"Move embedded object {image.id} 1.0 unit along +x without changing its data."
                )

    if mode in {"auto", "color"}:
        # Prefer the real arrow over its superseded compatibility graphic.
        objects: tuple[Bond | Arrow | Curve | Graphic | TLCSpot, ...] = (
            *document.find(Bond),
            *document.find(Arrow),
            *document.find(Curve),
            *document.find(Graphic),
            *document.find(TLCSpot),
        )
        for obj in objects:
            for color in document.find(Color):
                rgb = color.r, color.g, color.b
                if len(set(rgb)) > 1 and color is not obj.color_resource:
                    obj.color_resource = color
                    return (
                        f"Set {obj.xml_tag} {obj.id} to existing color {obj.color} "
                        f"(RGB {color.r:g}, {color.g:g}, {color.b:g})."
                    )
    raise CorpusError(f"selected fixture has no suitable target for controlled edit {mode!r}")


def prepare_candidates(
    corpus: Corpus,
    fixture_id: str,
    output_dir: Path,
    *,
    overwrite: bool = False,
    edit: str = "auto",
) -> tuple[Path, Path, Path]:
    """Write zero-edit and controlled-edit candidates for an application check.

    The generated metadata explicitly labels these as candidates, not evidence.
    """
    fixture = next((item for item in corpus.fixtures if item.fixture_id == fixture_id), None)
    if fixture is None:
        raise CorpusError(f"unknown fixture id: {fixture_id}")
    source_path = corpus.repository_root / fixture.file
    output_dir.mkdir(parents=True, exist_ok=True)
    zero_path = output_dir / f"{fixture_id}.zero-edit.cdxml"
    controlled_path = output_dir / f"{fixture_id}.controlled-edit.cdxml"
    metadata_path = output_dir / f"{fixture_id}.candidates.json"
    targets = (zero_path, controlled_path, metadata_path)
    if not overwrite:
        existing = [str(path) for path in targets if path.exists()]
        if existing:
            raise CorpusError(f"candidate output already exists: {', '.join(existing)}")

    zero_document = CDXMLDocument.from_file(source_path)
    zero_bytes = zero_document.to_string().encode("utf-8")
    controlled_document = CDXMLDocument.from_file(source_path)
    # These application inputs deliberately isolate one field. ChemDraw
    # itself supplies all dependent placements in the saved reference.
    controlled_document.auto_layout = False
    try:
        operation = controlled_edit(controlled_document, edit)
    except CDXMLError as error:
        raise CorpusError(f"could not apply controlled edit {edit!r}: {error}") from error
    controlled_bytes = controlled_document.to_string().encode("utf-8")
    if controlled_bytes == zero_bytes:
        raise CorpusError(f"controlled edit {edit!r} left the document unchanged")

    zero_path.write_bytes(zero_bytes)
    controlled_path.write_bytes(controlled_bytes)
    metadata = {
        "schema_version": 1,
        "fixture_id": fixture_id,
        "source_file": fixture.file,
        "source_sha256": fixture.sha256,
        "application_evidence": False,
        "candidates": [
            {
                "scenario": "zero-edit-save-reopen",
                "file": zero_path.name,
                "sha256": hashlib.sha256(zero_bytes).hexdigest(),
                "operation": "Parse with CDXML-OM and serialize without typed edits.",
            },
            {
                "scenario": "controlled-edit-save-reopen",
                "file": controlled_path.name,
                "sha256": hashlib.sha256(controlled_bytes).hexdigest(),
                "operation": operation,
            },
        ],
    }
    metadata_path.write_bytes(encoded_json(metadata))
    return zero_path, controlled_path, metadata_path
