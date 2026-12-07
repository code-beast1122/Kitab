"""
Grounded chat over a notebook, streamed.

Answers arrive token by token over SSE, so a slow model still feels alive.
"""

import json
import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.config import SEARCH_TOP_K
from backend.db import queries as q
from backend.services import llm, rag, settings_store
from backend.services.llm import LLMError
from backend.services.settings_store import NotConfigured

router = APIRouter(prefix="/api/notebooks", tags=["chat"])


# How many earlier messages to send back to the model. Enough for real
# follow-ups, small enough that the context stays cheap.
HISTORY_TURNS = 8


class Turn(BaseModel):
    role: str
    content: str


class ChatIn(BaseModel):
    question: str = Field(min_length=1)
    source_ids: list[str] | None = None
    history: list[Turn] = []
    k: int = SEARCH_TOP_K


def _event(payload: dict) -> str:
    """One SSE frame."""
    return f"data: {json.dumps(payload)}\n\n"


def _save_turn(nb_id: str, question: str, answer: str, hits: list[dict], model: str):
    """Store the question and its answer so the chat survives a restart."""
    now = datetime.now().isoformat()
    q.add_message(uuid.uuid4().hex[:8], nb_id, "user", question, "[]", None, now)
    q.add_message(uuid.uuid4().hex[:8], nb_id, "assistant", answer,
                  json.dumps(hits), model, now)


@router.post("/{nb_id}/chat")
async def chat(nb_id: str, body: ChatIn):
    if not q.notebook_exists(nb_id):
        raise HTTPException(404, "Notebook not found")

    # Fail before the stream opens, so the UI gets a normal error it can act
    # on ("open Settings") instead of an error buried inside a 200 response.
    try:
        cfg, model = settings_store.active_config()
    except NotConfigured as e:
        raise HTTPException(409, str(e)) from e

    history = [t.model_dump() for t in body.history][-HISTORY_TURNS:]

    # a short follow-up gets searched together with the previous question
    query = rag.search_query(body.question, history)

    hits = rag.retrieve(nb_id, query, body.source_ids, body.k)
    if not hits:
        raise HTTPException(400, "This notebook has no embedded sources yet")

    messages = rag.build_messages(body.question, hits, history)

    async def stream():
        # send the sources first so the UI can render citation targets while
        # the answer is still being written
        yield _event({"type": "sources", "sources": hits, "model": model})

        parts: list[str] = []
        try:
            async for piece in llm.stream_chat(cfg, model, messages):
                parts.append(piece)
                yield _event({"type": "delta", "text": piece})
            yield _event({"type": "done"})
        except LLMError as e:
            # headers are already sent, so the error has to travel in-band
            yield _event({"type": "error", "message": str(e)})
        except Exception as e:                      # noqa: BLE001
            yield _event({"type": "error", "message": f"Unexpected error: {e}"})
        finally:
            # Save whatever was produced -- including a partial answer if the
            # user pressed Stop, which is still worth keeping.
            answer = "".join(parts).strip()
            if answer:
                _save_turn(nb_id, body.question, answer, hits, model)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",   # do not let any proxy buffer the stream
        },
    )


@router.get("/{nb_id}/messages")
def get_messages(nb_id: str):
    """The saved conversation, so reopening a notebook picks up where it left off."""
    if not q.notebook_exists(nb_id):
        raise HTTPException(404, "Notebook not found")

    out = []
    for m in q.list_messages(nb_id):
        m["sources"] = json.loads(m["sources"] or "[]")
        out.append(m)
    return out


@router.delete("/{nb_id}/messages")
def clear_chat(nb_id: str):
    if not q.notebook_exists(nb_id):
        raise HTTPException(404, "Notebook not found")
    return {"ok": True, "deleted": q.clear_messages(nb_id)}
