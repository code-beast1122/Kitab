"""
One entry point for every source type.

The router does not need to know which parser handles what -- it hands over
a file or a URL and gets back pages of text.
"""

import os

from backend.services.ingest import docx, pdf, text, web, youtube
from backend.services.ingest.base import IngestError, Pages

# file extension -> (source type stored in the DB, handler)
FILE_HANDLERS = {
    ".pdf":  ("pdf",  pdf),
    ".docx": ("docx", docx),
    ".txt":  ("txt",  text),
    ".md":   ("md",   text),
    ".markdown": ("md", text),
}

SUPPORTED_EXTENSIONS = sorted(FILE_HANDLERS)


def from_file(path: str, filename: str) -> tuple[str, Pages]:
    """
    Read an uploaded file.

    Returns (source_type, pages).
    """
    ext = os.path.splitext(filename or "")[1].lower()
    handler = FILE_HANDLERS.get(ext)

    if handler is None:
        supported = ", ".join(SUPPORTED_EXTENSIONS)
        raise IngestError(
            f"Cannot read {ext or 'files with no extension'}. Supported: {supported}"
        )

    source_type, module = handler
    return source_type, module.extract_pages(path)


def from_url(url: str) -> tuple[str, str, Pages]:
    """
    Read a web page or a YouTube video -- whichever the URL points at.

    Returns (source_type, title, pages).
    """
    url = (url or "").strip()
    if not url:
        raise IngestError("No link given")

    if not url.startswith(("http://", "https://")):
        # people paste "example.com" all the time
        url = "https://" + url

    if youtube.is_youtube(url):
        title, body = youtube.fetch(url)
        return "youtube", title, [(None, body)]

    title, body = web.fetch(url)
    return "url", title, [(None, body)]


def is_youtube(url: str) -> bool:
    """So the router can label a source before the worker fetches it."""
    return youtube.is_youtube(url)


__all__ = ["FILE_HANDLERS", "IngestError", "SUPPORTED_EXTENSIONS",
           "from_file", "from_url", "is_youtube"]
