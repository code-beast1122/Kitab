"""All SQL lives here -- routers never write raw SQL."""

from backend.db.database import get_conn


# ==================== NOTEBOOKS ====================

def create_notebook(nb_id: str, title: str, description: str, created_at: str):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO notebooks (id, title, description, created_at) VALUES (?, ?, ?, ?)",
            (nb_id, title, description, created_at),
        )


def list_notebooks() -> list[dict]:
    """Each notebook plus its source count (the UI shows it)."""
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT n.*, COUNT(s.id) AS source_count
            FROM notebooks n
            LEFT JOIN sources s ON s.notebook_id = n.id
            GROUP BY n.id
            ORDER BY n.created_at DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def get_notebook(nb_id: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM notebooks WHERE id = ?", (nb_id,)).fetchone()
    return dict(row) if row else None


def delete_notebook(nb_id: str) -> list[str]:
    """
    Delete a notebook. Its sources and chunks go away through the FK cascade,
    but the files on disk do not -- so we hand their paths back for the caller
    to clean up.
    """
    with get_conn() as conn:
        paths = [
            r["raw_path"]
            for r in conn.execute(
                "SELECT raw_path FROM sources WHERE notebook_id = ?", (nb_id,)
            ).fetchall()
            if r["raw_path"]
        ]
        cur = conn.execute("DELETE FROM notebooks WHERE id = ?", (nb_id,))
        if cur.rowcount == 0:
            return []
    return paths


def rename_notebook(nb_id: str, title: str, description: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE notebooks SET title = ?, description = ? WHERE id = ?",
            (title, description, nb_id),
        )
    return cur.rowcount > 0


def notebook_exists(nb_id: str) -> bool:
    with get_conn() as conn:
        return conn.execute(
            "SELECT 1 FROM notebooks WHERE id = ?", (nb_id,)
        ).fetchone() is not None


# ==================== SOURCES ====================

def create_source(
    src_id: str, nb_id: str, type_: str, title: str,
    raw_path: str | None, url: str | None, status: str, meta_json: str, created_at: str,
):
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO sources
                (id, notebook_id, type, title, raw_path, url, status, meta, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (src_id, nb_id, type_, title, raw_path, url, status, meta_json, created_at),
        )


def list_sources(nb_id: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT s.id, s.type, s.title, s.url, s.status, s.meta, s.summary, s.created_at,
                   COUNT(c.id) AS chunk_count
            FROM sources s
            LEFT JOIN chunks c ON c.source_id = s.id
            WHERE s.notebook_id = ?
            GROUP BY s.id
            ORDER BY s.created_at
            """,
            (nb_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def list_sources_full(nb_id: str) -> list[dict]:
    """Every source row in a notebook with all columns (used for export)."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM sources WHERE notebook_id = ? ORDER BY created_at",
            (nb_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_source(src_id: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM sources WHERE id = ?", (src_id,)).fetchone()
    return dict(row) if row else None


def delete_source(src_id: str) -> str | None:
    """Chunks are removed by the cascade. Returns the raw file path."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT raw_path FROM sources WHERE id = ?", (src_id,)
        ).fetchone()
        if row is None:
            raise KeyError(src_id)
        conn.execute("DELETE FROM sources WHERE id = ?", (src_id,))
    return row["raw_path"]


def set_source_status(src_id: str, status: str, meta_json: str | None = None):
    """Move a source between processing / ready / failed, and record progress."""
    with get_conn() as conn:
        if meta_json is None:
            conn.execute("UPDATE sources SET status = ? WHERE id = ?", (status, src_id))
        else:
            conn.execute(
                "UPDATE sources SET status = ?, meta = ? WHERE id = ?",
                (status, meta_json, src_id),
            )


def rename_source(src_id: str, title: str):
    """A URL source only learns its real title after the page is fetched."""
    with get_conn() as conn:
        conn.execute("UPDATE sources SET title = ? WHERE id = ?", (title, src_id))


def source_exists(src_id: str) -> bool:
    """The worker checks this -- a source can be deleted while it is being read."""
    with get_conn() as conn:
        return conn.execute(
            "SELECT 1 FROM sources WHERE id = ?", (src_id,)
        ).fetchone() is not None


# ==================== CHUNKS ====================

def insert_chunks(rows: list[tuple]):
    """
    Bulk insert of (id, source_id, seq, text, page, embedding) tuples.

    This used to open a separate connection per chunk (100 chunks = 100
    connections). Now they all go in through one transaction.
    """
    with get_conn() as conn:
        conn.executemany(
            "INSERT INTO chunks (id, source_id, seq, text, page, embedding) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )


def fetch_notebook_chunks(nb_id: str, source_ids: list[str] | None = None):
    """
    Every embedded chunk in a notebook, for search.

    source_id comes back too, so clicking a citation in the UI can jump to
    the original source.
    """
    sql = """
        SELECT c.id, c.source_id, c.seq, c.text, c.page, c.embedding,
               s.title AS source_title
        FROM chunks c
        JOIN sources s ON s.id = c.source_id
        WHERE s.notebook_id = ? AND c.embedding IS NOT NULL
    """
    params: list = [nb_id]

    # did the user select specific sources? then search only inside those
    if source_ids:
        placeholders = ", ".join("?" for _ in source_ids)
        sql += f" AND c.source_id IN ({placeholders})"
        params.extend(source_ids)

    with get_conn() as conn:
        return conn.execute(sql, params).fetchall()


def fetch_source_chunks(src_id: str) -> list[dict]:
    """All chunks of one source, in order -- the citation jump target."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, seq, text, page FROM chunks WHERE source_id = ? ORDER BY seq",
            (src_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def fetch_source_chunks_full(src_id: str) -> list[dict]:
    """All chunks of one source including raw embedding BLOBs (used for export)."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, seq, text, page, embedding FROM chunks WHERE source_id = ? ORDER BY seq",
            (src_id,),
        ).fetchall()
    return [dict(r) for r in rows]


# ==================== SETTINGS ====================
# One row, id = 1. `providers` is JSON: {provider_id: {api_key, base_url}}
# where api_key is already encrypted by services.crypto.

def get_settings() -> dict:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
    return dict(row) if row else {"providers": "{}", "active_provider": None, "active_model": None}


def save_providers(providers_json: str):
    with get_conn() as conn:
        conn.execute("UPDATE settings SET providers = ? WHERE id = 1", (providers_json,))


def get_embed_model() -> str | None:
    """Which embedding model built the vectors currently in the database."""
    with get_conn() as conn:
        row = conn.execute("SELECT embed_model FROM settings WHERE id = 1").fetchone()
    return row["embed_model"] if row else None


def save_embed_model(name: str):
    with get_conn() as conn:
        conn.execute("UPDATE settings SET embed_model = ? WHERE id = 1", (name,))


def count_chunks() -> int:
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]


def fetch_chunk_texts(after_rowid: int, limit: int) -> list[dict]:
    """
    The next page of (rowid, id, text) for re-embedding.

    Paged by rowid rather than OFFSET on purpose: a rebuild takes minutes,
    and if the user deletes a source while it runs, OFFSET would slide the
    window forward and skip chunks that were never re-embedded.
    """
    with get_conn() as conn:
        return conn.execute(
            "SELECT rowid AS rid, id, text FROM chunks "
            "WHERE rowid > ? ORDER BY rowid LIMIT ?",
            (after_rowid, limit),
        ).fetchall()


def update_embeddings(rows: list[tuple]):
    """Bulk update of (embedding, chunk_id) pairs, in one transaction."""
    with get_conn() as conn:
        conn.executemany("UPDATE chunks SET embedding = ? WHERE id = ?", rows)


def save_active(provider: str | None, model: str | None):
    with get_conn() as conn:
        conn.execute(
            "UPDATE settings SET active_provider = ?, active_model = ? WHERE id = 1",
            (provider, model),
        )


def get_offline_mode() -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT offline_mode FROM settings WHERE id = 1").fetchone()
    return bool(row["offline_mode"]) if row else False


def save_offline_mode(enabled: bool):
    with get_conn() as conn:
        conn.execute(
            "UPDATE settings SET offline_mode = ? WHERE id = 1",
            (1 if enabled else 0,),
        )


# ==================== NOTES ====================

def create_note(note_id: str, nb_id: str, title: str, content: str, now: str,
                updated_at: str | None = None):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO notes (id, notebook_id, title, content, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (note_id, nb_id, title, content, now, updated_at or now),
        )


def list_notes(nb_id: str) -> list[dict]:
    """Newest first. Content comes along -- notes are short."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM notes WHERE notebook_id = ? ORDER BY updated_at DESC",
            (nb_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_note(note_id: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    return dict(row) if row else None


def update_note(note_id: str, title: str, content: str, now: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE notes SET title = ?, content = ?, updated_at = ? WHERE id = ?",
            (title, content, now, note_id),
        )
    return cur.rowcount > 0


def delete_note(note_id: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    return cur.rowcount > 0


# ==================== CHAT MESSAGES ====================

def add_message(msg_id: str, nb_id: str, role: str, content: str,
                sources_json: str, model: str | None, now: str):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO messages (id, notebook_id, role, content, sources, model, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (msg_id, nb_id, role, content, sources_json, model, now),
        )


def list_messages(nb_id: str) -> list[dict]:
    """The whole conversation, oldest first."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE notebook_id = ? ORDER BY created_at, rowid",
            (nb_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def clear_messages(nb_id: str) -> int:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM messages WHERE notebook_id = ?", (nb_id,))
    return cur.rowcount


def set_source_summary(src_id: str, summary: str):
    with get_conn() as conn:
        conn.execute("UPDATE sources SET summary = ? WHERE id = ?", (summary, src_id))


# ==================== STUDY AIDS ====================

def create_aid(aid_id: str, nb_id: str, kind: str, title: str,
               fmt: str, content: str, model: str | None, now: str):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO study_aids (id, notebook_id, kind, title, format, content, model, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (aid_id, nb_id, kind, title, fmt, content, model, now),
        )


def list_aids(nb_id: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM study_aids WHERE notebook_id = ? ORDER BY created_at DESC",
            (nb_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_aid(aid_id: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM study_aids WHERE id = ?", (aid_id,)).fetchone()
    return dict(row) if row else None


def delete_aid(aid_id: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM study_aids WHERE id = ?", (aid_id,))
    return cur.rowcount > 0


# ==================== AUDIO OVERVIEWS ====================

def create_audio(aid: str, nb_id: str, title: str, now: str, language: str = "en"):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO audio_overviews (id, notebook_id, title, language, status, progress, created_at) "
            "VALUES (?, ?, ?, ?, 'pending', '{}', ?)",
            (aid, nb_id, title, language, now),
        )


def list_audio(nb_id: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, notebook_id, title, language, file_path, duration_sec, status, progress, "
            "model, created_at FROM audio_overviews WHERE notebook_id = ? "
            "ORDER BY created_at DESC",
            (nb_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def list_audio_full(nb_id: str) -> list[dict]:
    """Every audio overview row in a notebook with all columns (used for export)."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM audio_overviews WHERE notebook_id = ? ORDER BY created_at",
            (nb_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def import_audio_overview(
    aid: str, nb_id: str, title: str, language: str, script: str | None,
    file_path: str | None, duration_sec: float | None, status: str,
    progress: str, model: str | None, created_at: str,
):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO audio_overviews "
            "(id, notebook_id, title, language, script, file_path, duration_sec, "
            "status, progress, model, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (aid, nb_id, title, language, script, file_path, duration_sec,
             status, progress, model, created_at),
        )


def get_audio(aid: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM audio_overviews WHERE id = ?", (aid,)).fetchone()
    return dict(row) if row else None


def audio_exists(aid: str) -> bool:
    with get_conn() as conn:
        return conn.execute(
            "SELECT 1 FROM audio_overviews WHERE id = ?", (aid,)
        ).fetchone() is not None


def set_audio_progress(aid: str, status: str, progress_json: str):
    with get_conn() as conn:
        conn.execute(
            "UPDATE audio_overviews SET status = ?, progress = ? WHERE id = ?",
            (status, progress_json, aid),
        )


def set_audio_script(aid: str, script_json: str, model: str):
    with get_conn() as conn:
        conn.execute(
            "UPDATE audio_overviews SET script = ?, model = ? WHERE id = ?",
            (script_json, model, aid),
        )


def finish_audio(aid: str, file_path: str, duration: float, title: str):
    with get_conn() as conn:
        conn.execute(
            "UPDATE audio_overviews SET status = 'done', file_path = ?, duration_sec = ?, "
            "title = ?, progress = '{}' WHERE id = ?",
            (file_path, duration, title, aid),
        )


def delete_audio(aid: str) -> str | None:
    """Returns the audio file path so the caller can remove it from disk."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT file_path FROM audio_overviews WHERE id = ?", (aid,)
        ).fetchone()
        if row is None:
            raise KeyError(aid)
        conn.execute("DELETE FROM audio_overviews WHERE id = ?", (aid,))
    return row["file_path"]


def notebook_audio_paths(nb_id: str) -> list[str]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT file_path FROM audio_overviews WHERE notebook_id = ? AND file_path IS NOT NULL",
            (nb_id,),
        ).fetchall()
    return [r["file_path"] for r in rows]
