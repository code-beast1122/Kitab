"""Audio overviews -- generate, poll, play, delete."""

import json
import os
import re
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from backend.db import queries as q
from backend.services import settings_store
from backend.services.audio import script_gen, tts, worker
from backend.services.settings_store import NotConfigured, active_config

router = APIRouter(tags=["audio"])

CHUNK = 1024 * 512      # half a MB per range request


class AudioIn(BaseModel):
    source_ids: list[str] | None = None
    language: Literal["en", "ur", "hi"] = "en"


def _shape(row: dict) -> dict:
    row = dict(row)
    row["progress"] = json.loads(row.get("progress") or "{}")
    if row.get("script"):
        row["script"] = json.loads(row["script"])
    row.pop("file_path", None)      # internal detail, the UI uses /file
    return row


@router.post("/api/notebooks/{nb_id}/audio")
def create_audio(nb_id: str, body: AudioIn):
    if not q.notebook_exists(nb_id):
        raise HTTPException(404, "Notebook not found")

    if settings_store.is_offline() and not tts.uses_piper(body.language):
        raise HTTPException(
            409,
            "Offline mode is enabled: Urdu/Hindi audio uses online edge-tts and is blocked. "
            "Use English (local Piper TTS) or turn off Offline mode in Settings.",
        )

    # fail before queuing, so the UI can offer the Settings link
    try:
        active_config()
    except NotConfigured as e:
        raise HTTPException(409, str(e)) from e

    audio_id = uuid.uuid4().hex[:8]
    q.create_audio(audio_id, nb_id, "Audio Overview", datetime.now().isoformat(), body.language)
    worker.submit(audio_id, nb_id, body.source_ids, body.language)
    return _shape(q.get_audio(audio_id))


@router.get("/api/notebooks/{nb_id}/audio")
def list_audio(nb_id: str):
    if not q.notebook_exists(nb_id):
        raise HTTPException(404, "Notebook not found")
    return [_shape(a) for a in q.list_audio(nb_id)]


@router.get("/api/audio/{audio_id}")
def get_audio(audio_id: str):
    row = q.get_audio(audio_id)
    if not row:
        raise HTTPException(404, "Not found")
    return _shape(row)


@router.get("/api/audio/{audio_id}/transcript")
def transcript(audio_id: str):
    """The script as readable text, for saving into a note."""
    row = q.get_audio(audio_id)
    if not row or not row.get("script"):
        raise HTTPException(404, "No transcript yet")
    return {
        "title": row["title"],
        "text": script_gen.script_text(json.loads(row["script"]), row.get("language", "en")),
    }


@router.get("/api/audio/{audio_id}/file")
def audio_file(audio_id: str, request: Request):
    """
    Stream the audio.

    Range support matters here: without it the player can play but not seek,
    because the browser cannot ask for a slice of the file.
    """
    row = q.get_audio(audio_id)
    if not row or not row.get("file_path") or not os.path.exists(row["file_path"]):
        raise HTTPException(404, "Audio not ready")

    path = row["file_path"]
    size = os.path.getsize(path)
    range_header = request.headers.get("range")

    if not range_header:
        return FileResponse(path, media_type="audio/wav",
                            headers={"Accept-Ranges": "bytes"})

    match = re.match(r"bytes=(\d*)-(\d*)", range_header)
    if not match:
        raise HTTPException(416, "Bad range")

    start = int(match.group(1) or 0)
    end = int(match.group(2) or min(start + CHUNK, size - 1))
    end = min(end, size - 1)

    if start >= size:
        raise HTTPException(416, "Range beyond end of file")

    with open(path, "rb") as f:
        f.seek(start)
        data = f.read(end - start + 1)

    return Response(
        data, status_code=206, media_type="audio/wav",
        headers={
            "Content-Range": f"bytes {start}-{end}/{size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(len(data)),
        },
    )


@router.delete("/api/audio/{audio_id}")
def delete_audio(audio_id: str):
    from backend.utils.files import remove_files
    try:
        path = q.delete_audio(audio_id)
    except KeyError:
        raise HTTPException(404, "Not found") from None
    remove_files([path])
    return {"ok": True}
