"""Notes -- freeform text saved per notebook."""

import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.db import queries as q

router = APIRouter(tags=["notes"])

MAX_TITLE = 200


class NoteIn(BaseModel):
    title: str = ""
    content: str = ""


def _now() -> str:
    return datetime.now().isoformat()


def _auto_title(title: str, content: str) -> str:
    """
    An untitled note takes its name from its first line, the way a sticky
    note does. Beats a list of notes all called "Untitled".
    """
    title = title.strip()[:MAX_TITLE]
    if title:
        return title

    first_line = next((ln.strip() for ln in content.splitlines() if ln.strip()), "")
    return first_line[:60] or "Untitled note"


@router.post("/api/notebooks/{nb_id}/notes")
def create_note(nb_id: str, body: NoteIn):
    if not q.notebook_exists(nb_id):
        raise HTTPException(404, "Notebook not found")

    note_id = uuid.uuid4().hex[:8]
    q.create_note(note_id, nb_id, _auto_title(body.title, body.content),
                  body.content, _now())
    return q.get_note(note_id)


@router.get("/api/notebooks/{nb_id}/notes")
def list_notes(nb_id: str):
    if not q.notebook_exists(nb_id):
        raise HTTPException(404, "Notebook not found")
    return q.list_notes(nb_id)


@router.get("/api/notes/{note_id}")
def get_note(note_id: str):
    note = q.get_note(note_id)
    if not note:
        raise HTTPException(404, "Note not found")
    return note


@router.put("/api/notes/{note_id}")
def update_note(note_id: str, body: NoteIn):
    if not q.update_note(note_id, _auto_title(body.title, body.content),
                         body.content, _now()):
        raise HTTPException(404, "Note not found")
    return q.get_note(note_id)


@router.delete("/api/notes/{note_id}")
def delete_note(note_id: str):
    if not q.delete_note(note_id):
        raise HTTPException(404, "Note not found")
    return {"ok": True}
