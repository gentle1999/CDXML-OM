"""Independent expected metadata for a canvas export of an otherwise intact source."""

from __future__ import annotations

from cdxml_om import CDXMLDocument, __version__


def marked_cdxml(source: CDXMLDocument | str | bytes) -> str:
    """Require exact serialization, including the one permitted program field."""
    doc = source.copy() if isinstance(source, CDXMLDocument) else CDXMLDocument.from_string(source)
    program = f"CDXML-OM {__version__}"
    if not (doc.root.creation_program or "").strip():
        doc.root.creation_program = program
    elif doc.root.creation_program != program:
        doc.root.modification_program = program
    return doc.to_string()
