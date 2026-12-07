"""
Source upload / add-by-link / paste / list / delete.

Adding a source returns straight away with status "processing". The actual
reading and embedding happens on a background worker, and the UI follows
along by polling the source list.
"""

import json
import os
import uuid
from datetime import datetime

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from backend.config import FILES_DIR
from backend.db import queries as q
from backend.db.database import compact
from backend.services import ingest, ingest_worker
from backend.utils.files import remove_files, safe_filename

router = APIRouter(tags=["sources"])


class UrlIn(BaseModel):
    url: str = Field(min_length=1)


class TextIn(BaseModel):
    title: str = ""
    content: str = Field(min_length=1)


def _queue(nb_id: str, source_type: str, title: str,
           raw_path: str | None, url: str | None) -> dict:
    """Create the placeholder row the worker will fill in."""
    src_id = uuid.uuid4().hex[:8]
    q.create_source(
        src_id, nb_id, source_type, title, raw_path, url,
        "processing", json.dumps({"stage": "queued"}), datetime.now().isoformat(),
    )
    return q.get_source(src_id)


# ==================== ADD ====================

@router.post("/api/notebooks/{nb_id}/sources/upload")
async def upload_source(nb_id: str, file: UploadFile = File(...)):
    if not q.notebook_exists(nb_id):
        raise HTTPException(404, "Notebook not found")

    # Check the extension before writing anything, so an unreadable file is
    # rejected right here instead of failing quietly in the background.
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ingest.FILE_HANDLERS:
        supported = ", ".join(ingest.SUPPORTED_EXTENSIONS)
        raise HTTPException(
            400, f"Cannot read {ext or 'files with no extension'}. Supported: {supported}"
        )

    raw_path = os.path.join(FILES_DIR, f"{uuid.uuid4().hex[:8]}_{safe_filename(file.filename)}")
    with open(raw_path, "wb") as f:
        f.write(await file.read())

    source_type = ingest.FILE_HANDLERS[ext][0]
    source = _queue(nb_id, source_type, file.filename, raw_path, None)
    ingest_worker.submit(source["id"], ingest_worker.process_file, raw_path, file.filename)
    return source


@router.post("/api/notebooks/{nb_id}/sources/url")
def add_url_source(nb_id: str, body: UrlIn):
    """Add a web page or a YouTube video. Nothing is written to disk."""
    if not q.notebook_exists(nb_id):
        raise HTTPException(404, "Notebook not found")

    url = body.url.strip()
    if not url:
        raise HTTPException(400, "No link given")
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    source_type = "youtube" if ingest.is_youtube(url) else "url"
    # the real title only arrives once the page is fetched
    source = _queue(nb_id, source_type, url, None, url)
    ingest_worker.submit(source["id"], ingest_worker.process_url, url)
    return source


@router.post("/api/notebooks/{nb_id}/sources/text")
def add_text_source(nb_id: str, body: TextIn):
    """
    Paste text straight in.

    The escape hatch for anything Kitab cannot read itself -- a video with
    captions turned off, a page behind a login, a scanned PDF typed out.
    """
    if not q.notebook_exists(nb_id):
        raise HTTPException(404, "Notebook not found")

    content = body.content.strip()
    if not content:
        raise HTTPException(400, "Nothing to add -- the text is empty")

    # an untitled paste names itself from its first line
    title = (body.title.strip() or next(
        (ln.strip() for ln in content.splitlines() if ln.strip()), "Pasted text"
    ))[:80]

    source = _queue(nb_id, "text", title, None, None)
    ingest_worker.submit(source["id"], ingest_worker.process_text, content)
    return source


# ==================== READ / DELETE ====================

@router.get("/api/notebooks/{nb_id}/sources")
def list_sources(nb_id: str):
    if not q.notebook_exists(nb_id):
        raise HTTPException(404, "Notebook not found")
    return q.list_sources(nb_id)


@router.get("/api/sources/{src_id}/chunks")
def source_chunks(src_id: str):
    """Clicking a citation pulls the original text from here."""
    if not q.get_source(src_id):
        raise HTTPException(404, "Source not found")
    return q.fetch_source_chunks(src_id)


@router.delete("/api/sources/{src_id}")
def delete_source(src_id: str):
    """
    Deleting a source that is still processing is fine -- the worker notices
    the row is gone at its next progress update and stops.
    """
    try:
        raw_path = q.delete_source(src_id)
    except KeyError:
        raise HTTPException(404, "Source not found") from None
    remove_files([raw_path])
    compact()          # the document's text and index entries go too
    return {"ok": True}


@router.get("/api/sources/supported")
def supported():
    """What the UI should put in the file picker."""
    return {"extensions": ingest.SUPPORTED_EXTENSIONS}
