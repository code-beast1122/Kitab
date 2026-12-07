"""Splitting long text into small overlapping pieces."""

from backend.config import CHUNK_SIZE, CHUNK_OVERLAP


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """
    Split text into ~size character chunks with a little overlap.

    The overlap matters: if a sentence falls across a boundary, it still
    appears whole in at least one chunk, so retrieval can find it.
    """
    text = (text or "").strip()
    if not text:
        return []

    chunks: list[str] = []
    start = 0

    while start < len(text):
        end = min(start + size, len(text))

        # If we cut mid-word, back up to the last space
        if end < len(text):
            last_space = text.rfind(" ", start, end)
            # ...but only if that does not leave a tiny chunk
            if last_space > start + size // 2:
                end = last_space

        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= len(text):
            break

        # Step forward with overlap, but always make progress
        # (otherwise this loops forever).
        start = max(end - overlap, start + 1)

    return chunks
