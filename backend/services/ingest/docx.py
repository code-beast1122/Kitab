"""DOCX -> text, using python-docx."""

import docx as _docx

from backend.services.ingest.base import IngestError


def extract_pages(path: str) -> list[tuple[int | None, str]]:
    """
    Read a Word document.

    Word has no fixed page numbers (they depend on the printer and font), so
    every chunk gets page=None and citations show just the file name. Tables
    are included, since they often carry the actual data.
    """
    try:
        doc = _docx.Document(path)
    except Exception as e:
        raise IngestError(f"Could not open the Word file: {e}") from e

    parts = [p.text for p in doc.paragraphs if p.text.strip()]

    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))

    text = "\n\n".join(parts)
    if not text.strip():
        raise IngestError("This Word file has no readable text")

    return [(None, text)]
