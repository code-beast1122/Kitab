"""
Keyword search over chunk text, using SQLite's FTS5.

Semantic search is good at meaning and bad at exact strings. Ask for a
function name, an error code or a rare proper noun and the embedding will
happily return a paragraph that is merely about the same topic. Literal
matching covers that gap, and the two together beat either alone.
"""

import re

from backend.db.database import get_conn

# FTS5 treats these as operators. A user typing them means them literally.
_SPECIAL = re.compile(r'[":()*^\-]')


def to_match_query(text: str) -> str:
    """
    Turn what the user typed into a safe FTS5 MATCH expression.

    Quoted phrases are kept as phrases; everything else becomes a set of
    quoted terms that must all appear. Quoting is what stops a stray
    bracket or hyphen from becoming a syntax error.
    """
    text = (text or "").strip()
    if not text:
        return ""

    terms: list[str] = []

    # "exact phrases in quotes" stay together
    for phrase in re.findall(r'"([^"]+)"', text):
        cleaned = _SPECIAL.sub(" ", phrase).strip()
        if cleaned:
            terms.append(f'"{cleaned}"')

    rest = re.sub(r'"[^"]*"', " ", text)
    for word in _SPECIAL.sub(" ", rest).split():
        if len(word) > 1 or word.isalnum():
            terms.append(f'"{word}"')

    return " ".join(terms)


def search(nb_id: str, query: str, source_ids: list[str] | None = None,
           limit: int = 20) -> list[dict]:
    """
    Literal matches, best first.

    bm25() ranks by term rarity and density; it returns negative numbers
    where lower is better, so we sort ascending and flip the sign for
    display.
    """
    match = to_match_query(query)
    if not match:
        return []

    sql = """
        SELECT c.id, c.source_id, c.seq, c.text, c.page,
               s.title AS source_title,
               bm25(chunks_fts) AS rank,
               snippet(chunks_fts, 1, '[[', ']]', ' ... ', 14) AS snippet
        FROM chunks_fts
        JOIN chunks c  ON c.id = chunks_fts.chunk_id
        JOIN sources s ON s.id = c.source_id
        WHERE chunks_fts MATCH ? AND s.notebook_id = ?
    """
    params: list = [match, nb_id]

    if source_ids:
        placeholders = ", ".join("?" for _ in source_ids)
        sql += f" AND c.source_id IN ({placeholders})"
        params.extend(source_ids)

    sql += " ORDER BY rank LIMIT ?"
    params.append(limit)

    with get_conn() as conn:
        try:
            rows = conn.execute(sql, params).fetchall()
        except Exception as e:                               # noqa: BLE001
            # A malformed query should return nothing, not blow up the request.
            print(f"[Kitab] keyword search failed for {match!r}: {e}")
            return []

    return [
        {
            "id": r["id"],
            "source_id": r["source_id"],
            "source": r["source_title"],
            "seq": r["seq"],
            "page": r["page"],
            "text": r["text"],
            "snippet": r["snippet"],
            "score": round(-r["rank"], 4),
        }
        for r in rows
    ]


# ==================== HYBRID ====================

RRF_K = 60      # the usual constant; damps the influence of top ranks


def fuse(semantic: list[dict], lexical: list[dict], limit: int) -> list[dict]:
    """
    Reciprocal Rank Fusion.

    Cosine similarity and bm25 are on completely different scales, so their
    scores cannot be added. Their *ranks* can: each list votes for a chunk
    with 1/(k + rank), and the votes are summed. Simple, and it beats trying
    to normalise two incomparable numbers.
    """
    merged: dict[str, dict] = {}

    for results, label in ((semantic, "semantic"), (lexical, "keyword")):
        for rank, hit in enumerate(results):
            key = f"{hit['source_id']}:{hit['seq']}"
            entry = merged.setdefault(key, {**hit, "rrf": 0.0, "found_by": []})
            entry["rrf"] += 1 / (RRF_K + rank + 1)
            entry["found_by"].append(label)
            # keep the snippet if the keyword side produced one
            if hit.get("snippet"):
                entry["snippet"] = hit["snippet"]

    ranked = sorted(merged.values(), key=lambda h: -h["rrf"])
    return ranked[:limit]
