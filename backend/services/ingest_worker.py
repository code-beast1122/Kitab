"""
Background ingestion.

Reading a PDF and embedding it is CPU work that takes seconds to minutes.
Doing that inside the request handler blocked the whole event loop -- the
window froze, and every other request queued behind it.

Now the router creates the source row, hands the job to this worker and
returns immediately. The UI shows progress and the app stays responsive.
"""

import asyncio
import json
import uuid
from concurrent.futures import ThreadPoolExecutor

from backend.db import queries as q
from backend.services import ingest, study
from backend.services.chunking import chunk_text
from backend.services.embeddings import embed_texts
from backend.services.ingest import IngestError
from backend.services.vectors import to_blob
from backend.utils.files import remove_files

# One worker on purpose. Embedding is CPU-bound, so running several at once
# just makes them all slower and fights the rest of the app for cores.
_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="kitab-ingest")

# Small enough that progress moves visibly, large enough to stay fast.
EMBED_BATCH = 32


def submit(src_id: str, job, *args):
    """Queue a job. Anything it raises is recorded on the source itself."""
    _pool.submit(_run, src_id, job, *args)


def _progress(src_id: str, stage: str, done: int = 0, total: int = 0, **extra) -> bool:
    """
    Write progress onto the source row.

    Returns False if the source has been deleted, which is the worker's
    signal to stop -- the user is not waiting for it any more.
    """
    if not q.source_exists(src_id):
        return False
    q.set_source_status(
        src_id, "processing",
        json.dumps({"stage": stage, "done": done, "total": total, **extra}),
    )
    return True


def _run(src_id: str, job, *args):
    try:
        job(src_id, *args)
    except IngestError as e:
        _fail(src_id, str(e))
    except Exception as e:                                   # noqa: BLE001
        _fail(src_id, f"Unexpected error while reading this source: {e}")


def _fail(src_id: str, message: str):
    if q.source_exists(src_id):
        q.set_source_status(src_id, "failed", json.dumps({"error": message}))


# ==================== THE JOBS ====================

def process_file(src_id: str, raw_path: str, filename: str):
    if not _progress(src_id, "reading"):
        return
    try:
        _source_type, pages = ingest.from_file(raw_path, filename)
    except Exception:
        remove_files([raw_path])      # a file we cannot read is not worth keeping
        raise
    _embed_and_store(src_id, pages)


def process_url(src_id: str, url: str):
    if not _progress(src_id, "fetching"):
        return
    _source_type, title, pages = ingest.from_url(url)
    _embed_and_store(src_id, pages, title=title)


def process_text(src_id: str, content: str):
    if not _progress(src_id, "reading"):
        return
    _embed_and_store(src_id, [(None, content)])


# ==================== SHARED TAIL ====================

def _embed_and_store(src_id: str, pages, title: str | None = None):
    """Chunk, embed in batches, save. Every source type ends up here."""
    if not _progress(src_id, "chunking"):
        return

    chunks: list[tuple[int | None, str]] = []
    for page_no, body in pages:
        for piece in chunk_text(body):
            chunks.append((page_no, piece))

    if not chunks:
        raise IngestError("No readable text found in this source")

    total = len(chunks)
    vectors: list = []

    for start in range(0, total, EMBED_BATCH):
        batch = chunks[start:start + EMBED_BATCH]
        vectors.extend(embed_texts([body for _, body in batch]))
        # stop early if the user deleted the source mid-way
        if not _progress(src_id, "embedding", len(vectors), total):
            return

    if not _progress(src_id, "saving", total, total):
        return

    q.insert_chunks([
        (uuid.uuid4().hex[:8], src_id, seq, body, page_no, to_blob(vec))
        for seq, ((page_no, body), vec) in enumerate(zip(chunks, vectors))
    ])

    meta = {"words": sum(len(body.split()) for _, body in pages), "chunks": total}
    if any(page_no is not None for page_no, _ in pages):
        meta["pages"] = len(pages)

    if not q.source_exists(src_id):
        return

    if title:
        q.rename_source(src_id, title)
    q.set_source_status(src_id, "ready", json.dumps(meta))

    # The source is usable from this point on. A one-line description is a
    # bonus, so it runs afterwards and never blocks or fails the ingest.
    _try_summarise(src_id, [body for _, body in chunks])


def _try_summarise(src_id: str, chunk_texts: list[str]):
    """
    Ask the model to describe the source in a line.

    Skipped without complaint if no provider is set up -- ingestion has to
    work offline, with or without an LLM.
    """
    try:
        summary = asyncio.run(study.summarise_source(chunk_texts))
    except Exception as e:                                   # noqa: BLE001
        print(f"[Kitab] No summary for {src_id}: {e}")
        return

    if summary and q.source_exists(src_id):
        q.set_source_summary(src_id, summary)
