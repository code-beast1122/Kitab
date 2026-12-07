"""Plain text and Markdown -- no parsing needed, just decoding."""

from backend.services.ingest.base import IngestError

# Try these in order. UTF-8 covers almost everything; the rest are common
# fallbacks for files saved by older Windows editors.
ENCODINGS = ("utf-8", "utf-8-sig", "cp1252", "latin-1")


def extract_pages(path: str) -> list[tuple[int | None, str]]:
    for enc in ENCODINGS:
        try:
            with open(path, encoding=enc) as f:
                text = f.read()
            break
        except UnicodeDecodeError:
            continue
    else:
        raise IngestError("Could not decode this text file")

    if not text.strip():
        raise IngestError("This file is empty")

    return [(None, text)]
