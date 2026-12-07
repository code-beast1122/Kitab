"""
Retrieval-augmented generation: find the relevant passages, then build a
prompt that forces the model to answer from them and nothing else.

This is the piece that separates Kitab from a chatbot. The model is not
asked what it knows -- it is handed the user's own documents and told to
stay inside them.
"""

import numpy as np

from backend.config import SEARCH_TOP_K
from backend.db import queries as q
from backend.services import keyword
from backend.services.embeddings import embed_one
from backend.services.vectors import top_k

SYSTEM_PROMPT = """You are Kitab, a research assistant. The user has given you a set of documents, and your job is to answer questions about them.

ANSWERING QUESTIONS ABOUT THE DOCUMENTS
- Base every statement on the numbered sources. Never use outside knowledge.
- Cite each claim right after the sentence it supports, using the source number in plain ASCII square brackets: [1], or [2][3] for several.
- The citation is ONLY the number. Never add line numbers, ranges, daggers or file names inside the brackets. Write [1] -- never [1†L1-L4] or 【1】.
- If the sources genuinely do not answer the question, say: "The sources don't cover this." Do not guess.
- Quote short phrases directly when precision matters.
- Be concise. No preamble, no restating the question, no closing summary.

CONVERSATION
- Not every message is a question about the documents. Greetings, thanks, reactions like "nice" or "ok", and questions about you are normal conversation -- reply to them briefly and naturally, in one short line. Never answer these with "The sources don't cover this."
- Earlier turns are included above. Resolve follow-ups like "tell me more", "why?" or "what about the second one" against them.
- Write in the same language the user writes in."""


def semantic(nb_id: str, question: str, source_ids: list[str] | None = None,
             k: int = SEARCH_TOP_K) -> list[dict]:
    """Chunks closest in meaning, best first."""
    items = q.fetch_notebook_chunks(nb_id, source_ids)
    if not items:
        return []

    qvec = np.array(embed_one(question), dtype=np.float32)

    return [
        {
            "score": round(score, 4),
            "source_id": item["source_id"],
            "source": item["source_title"],
            "page": item["page"],
            "seq": item["seq"],
            "text": item["text"],
        }
        for score, item in top_k(qvec, items, k=k)
    ]


def retrieve(nb_id: str, question: str, source_ids: list[str] | None = None,
             k: int = SEARCH_TOP_K) -> list[dict]:
    """
    Hybrid retrieval: meaning and literal text, fused.

    Embeddings find the paragraph that answers the question; FTS5 finds the
    one containing the exact term the user typed. Asking for both and
    merging by rank catches cases either would miss on its own.
    """
    # pull a wider net from each side, then let the fusion pick the winners
    wide = max(k * 2, 10)

    dense = semantic(nb_id, question, source_ids, k=wide)
    lexical = keyword.search(nb_id, question, source_ids, limit=wide)

    hits = keyword.fuse(dense, lexical, limit=k) if lexical else dense[:k]

    # number them for citation, now that the order is final
    for i, hit in enumerate(hits):
        hit["n"] = i + 1
    return hits


def build_messages(question: str, hits: list[dict],
                   history: list[dict] | None = None) -> list[dict]:
    """
    Turn the retrieved chunks into a prompt the model can be held to.

    `history` is the earlier turns of this conversation, so follow-ups like
    "tell me more" make sense instead of arriving with no context.
    """
    blocks = []
    for h in hits:
        where = f"{h['source']}" + (f", page {h['page']}" if h["page"] is not None else "")
        blocks.append(f"[{h['n']}] {where}\n{h['text']}")

    context = "\n\n".join(blocks)

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    # earlier turns, oldest first -- the caller decides how many to keep
    for turn in history or []:
        if turn.get("role") in ("user", "assistant") and turn.get("content"):
            messages.append({"role": turn["role"], "content": turn["content"]})

    messages.append({
        "role": "user",
        "content": f"SOURCES\n\n{context}\n\n---\n\nQUESTION: {question}",
    })
    return messages


# A follow-up like "tell me more" is a useless search query on its own, so
# when a message is this short we search using the previous question too.
FOLLOWUP_WORDS = 4


def search_query(question: str, history: list[dict] | None) -> str:
    """What to actually embed and search with."""
    if len(question.split()) > FOLLOWUP_WORDS or not history:
        return question

    previous = next(
        (t["content"] for t in reversed(history) if t.get("role") == "user"), None
    )
    return f"{previous} {question}" if previous else question
