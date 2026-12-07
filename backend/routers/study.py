"""Study aids -- generated summaries, flashcards and quizzes."""

import json
import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.db import queries as q
from backend.services import study
from backend.services.llm import LLMError
from backend.services.settings_store import NotConfigured

router = APIRouter(tags=["study"])


class GenerateIn(BaseModel):
    kind: str                              # summary | flashcards | quiz
    source_ids: list[str] | None = None


def _shape(row: dict) -> dict:
    """JSON aids come out of the DB as a string; hand back real data."""
    row = dict(row)
    if row.get("format") == "json":
        row["content"] = json.loads(row["content"])
    return row


@router.post("/api/notebooks/{nb_id}/study")
async def generate_aid(nb_id: str, body: GenerateIn):
    if not q.notebook_exists(nb_id):
        raise HTTPException(404, "Notebook not found")
    if body.kind not in study.KINDS:
        raise HTTPException(400, f"Unknown study aid: {body.kind}")

    try:
        result = await study.generate(body.kind, nb_id, body.source_ids)
    except NotConfigured as e:
        # 409 is what the UI turns into an "Open Settings" link
        raise HTTPException(409, str(e)) from e
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except LLMError as e:
        raise HTTPException(502, str(e)) from e

    aid_id = uuid.uuid4().hex[:8]
    content = result["content"]
    q.create_aid(
        aid_id, nb_id, result["kind"], result["title"], result["format"],
        content if result["format"] == "text" else json.dumps(content),
        result.get("model"), datetime.now().isoformat(),
    )
    return _shape(q.get_aid(aid_id))


@router.get("/api/notebooks/{nb_id}/study")
def list_aids(nb_id: str):
    if not q.notebook_exists(nb_id):
        raise HTTPException(404, "Notebook not found")
    return [_shape(a) for a in q.list_aids(nb_id)]


@router.get("/api/study/{aid_id}")
def get_aid(aid_id: str):
    aid = q.get_aid(aid_id)
    if not aid:
        raise HTTPException(404, "Not found")
    return _shape(aid)


@router.delete("/api/study/{aid_id}")
def delete_aid(aid_id: str):
    if not q.delete_aid(aid_id):
        raise HTTPException(404, "Not found")
    return {"ok": True}
