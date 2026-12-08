"""Notebook CRUD endpoints."""

import json
import os
import shutil
import uuid
from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from backend.config import FILES_DIR, SAMPLES_DIR
from backend.db import queries as q
from backend.db.database import compact
from backend.services import archive, ingest, ingest_worker
from backend.utils.files import remove_files, safe_filename

router = APIRouter(prefix="/api/notebooks", tags=["notebooks"])


class NotebookIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""


@router.post("")
def create_notebook(body: NotebookIn):
    nb_id = uuid.uuid4().hex[:8]
    q.create_notebook(nb_id, body.title.strip(), body.description, datetime.now().isoformat())
    return q.get_notebook(nb_id)


@router.post("/sample")
def load_sample_notebook():
    """Create a fresh notebook pre-populated with the bundled sample sources."""
    if not os.path.isdir(SAMPLES_DIR):
        raise HTTPException(404, "Bundled samples directory not found")

    sample_files = [
        fname for fname in sorted(os.listdir(SAMPLES_DIR))
        if os.path.isfile(os.path.join(SAMPLES_DIR, fname))
        and os.path.splitext(fname)[1].lower() in ingest.FILE_HANDLERS
    ]
    if not sample_files:
        raise HTTPException(404, "No supported sample files found")

    nb_id = uuid.uuid4().hex[:8]
    now = datetime.now().isoformat()
    q.create_notebook(
        nb_id,
        "Sample Notebook",
        "Bundled general-knowledge sources to explore Kitab.",
        now,
    )

    for fname in sample_files:
        src_path = os.path.join(SAMPLES_DIR, fname)
        ext = os.path.splitext(fname)[1].lower()
        source_type = ingest.FILE_HANDLERS[ext][0]
        raw_path = os.path.join(FILES_DIR, f"{uuid.uuid4().hex[:8]}_{safe_filename(fname)}")
        shutil.copy2(src_path, raw_path)

        src_id = uuid.uuid4().hex[:8]
        q.create_source(
            src_id, nb_id, source_type, fname, raw_path, None,
            "processing", json.dumps({"stage": "queued"}), datetime.now().isoformat(),
        )
        ingest_worker.submit(src_id, ingest_worker.process_file, raw_path, fname)

    return q.get_notebook(nb_id)


@router.post("/import")
async def import_notebook(file: UploadFile = File(...)):
    """Restore a notebook from an uploaded .kitab archive."""
    raw = await file.read()
    try:
        return archive.import_notebook(raw)
    except archive.ArchiveError as exc:
        raise HTTPException(400, str(exc))


@router.get("/{nb_id}/export")
def export_notebook(nb_id: str):
    """Download a notebook and all its data/files as a portable .kitab archive."""
    try:
        payload, filename = archive.export_notebook(nb_id)
    except KeyError:
        raise HTTPException(404, "Notebook not found")
    ascii_name = filename.encode("ascii", "ignore").decode("ascii").strip()
    if not ascii_name or ascii_name == ".kitab":
        ascii_name = "notebook.kitab"
    elif not ascii_name.endswith(".kitab"):
        ascii_name = f"{ascii_name}.kitab"
    disp = f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(filename)}'
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": disp},
    )


@router.get("")
def list_notebooks():
    return q.list_notebooks()


@router.get("/{nb_id}")
def get_notebook(nb_id: str):
    nb = q.get_notebook(nb_id)
    if not nb:
        raise HTTPException(404, "Notebook not found")
    return nb


@router.put("/{nb_id}")
def rename_notebook(nb_id: str, body: NotebookIn):
    existing = q.get_notebook(nb_id)
    if not existing:
        raise HTTPException(404, "Notebook not found")

    # description is optional -- renaming should not wipe it
    description = body.description or existing.get("description", "")
    q.rename_notebook(nb_id, body.title.strip(), description)
    return q.get_notebook(nb_id)


@router.delete("/{nb_id}")
def delete_notebook(nb_id: str):
    if not q.notebook_exists(nb_id):
        raise HTTPException(404, "Notebook not found")

    # sources and chunks disappear through the FK cascade;
    # the files on disk we have to remove ourselves
    paths = q.notebook_audio_paths(nb_id) + q.delete_notebook(nb_id)
    remove_files(paths)

    # Emptying the tables is not the same as erasing the content -- see
    # compact(). A deleted notebook should leave nothing behind.
    compact()
    return {"ok": True, "deleted_files": len(paths)}
