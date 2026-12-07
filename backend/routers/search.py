"""
Search across a notebook.

Three modes, all over the same chunks:
  semantic  -- closest in meaning (embeddings)
  keyword   -- literal matches (SQLite FTS5)
  hybrid    -- both, merged by rank; the default, and what chat uses
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.config import SEARCH_TOP_K
from backend.db import queries as q
from backend.services import keyword, rag

router = APIRouter(prefix="/api/notebooks", tags=["search"])


class SearchIn(BaseModel):
    question: str = Field(min_length=1)
    source_ids: list[str] | None = None       # empty = the whole notebook
    mode: str = "hybrid"                      # hybrid | semantic | keyword
    k: int = SEARCH_TOP_K


@router.post("/{nb_id}/search")
def search(nb_id: str, body: SearchIn):
    if not q.notebook_exists(nb_id):
        raise HTTPException(404, "Notebook not found")

    if body.mode == "keyword":
        hits = keyword.search(nb_id, body.question, body.source_ids, limit=body.k)
    elif body.mode == "semantic":
        hits = rag.semantic(nb_id, body.question, body.source_ids, k=body.k)
    elif body.mode == "hybrid":
        hits = rag.retrieve(nb_id, body.question, body.source_ids, k=body.k)
    else:
        raise HTTPException(400, f"Unknown search mode: {body.mode}")

    if not hits and not q.fetch_notebook_chunks(nb_id, body.source_ids):
        raise HTTPException(400, "This notebook has no embedded sources yet")

    return hits
