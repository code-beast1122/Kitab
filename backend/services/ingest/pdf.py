"""PDF -> page-by-page text, using PyMuPDF."""

import pymupdf

from backend.services.ingest.base import IngestError


def extract_pages(path: str) -> list[tuple[int, str]]:
    """
    Read every page of a PDF.

    Returns [(page_number, text), ...] with page numbers starting at 1, so a
    citation reading "p.3" matches what the user sees in a PDF reader.
    """
    try:
        doc = pymupdf.open(path)
    except Exception as e:
        raise IngestError(f"Could not open the PDF: {e}") from e

    try:
        return [(pno + 1, doc.load_page(pno).get_text()) for pno in range(doc.page_count)]
    except Exception as e:
        raise IngestError(f"Could not read the PDF: {e}") from e
    finally:
        doc.close()
