"""
SQLite connection, schema and migrations.

Infrastructure only -- the actual queries live in queries.py.
"""

import json
import os
import shutil
import sqlite3
from contextlib import contextmanager

from backend.config import DB_PATH


# ==================== CONNECTION ====================

@contextmanager
def get_conn():
    """
    A fresh connection per request.

    IMPORTANT: sqlite3's own `with conn:` only COMMITS -- it does not CLOSE
    the connection. That is why the earlier code leaked a handle on every
    request. This wrapper closes it too.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row                  # dict-like access to rows
    conn.execute("PRAGMA foreign_keys = ON")        # enable cascade deletes
    # SQLite treats a foreign-key cascade as a nested trigger, and nested
    # triggers are OFF by default. Without this, deleting a notebook removes
    # its chunks but never fires the FTS delete trigger -- leaving stale rows
    # in the search index, which then reports the database as malformed.
    conn.execute("PRAGMA recursive_triggers = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ==================== SCHEMA ====================
# The {name} placeholder lets a migration reuse the same DDL to build a
# temporary table ("sources__new") during a table rebuild.

NOTEBOOKS_DDL = """
CREATE TABLE {name} (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    description TEXT DEFAULT '',
    created_at  TEXT NOT NULL
)
"""

SOURCES_DDL = """
CREATE TABLE {name} (
    id          TEXT PRIMARY KEY,
    notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    type        TEXT NOT NULL,
    title       TEXT NOT NULL,
    raw_path    TEXT,
    url         TEXT,
    summary     TEXT,
    status      TEXT NOT NULL DEFAULT 'ready',   -- processing | ready | failed
    meta        TEXT NOT NULL DEFAULT '{{}}',    -- JSON
    created_at  TEXT NOT NULL
)
"""

CHUNKS_DDL = """
CREATE TABLE {name} (
    id        TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    seq       INTEGER NOT NULL,
    text      TEXT NOT NULL,
    page      INTEGER,
    embedding BLOB
)
"""

SETTINGS_DDL = """
CREATE TABLE {name} (
    id              INTEGER PRIMARY KEY CHECK (id = 1),   -- single row, always
    providers       TEXT NOT NULL DEFAULT '{{}}',         -- JSON, API keys encrypted
    active_provider TEXT,
    active_model    TEXT,
    embed_model     TEXT,                                 -- which model built the vectors
    offline_mode    INTEGER NOT NULL DEFAULT 0            -- 1 = local providers only
)
"""

NOTES_DDL = """
CREATE TABLE {name} (
    id          TEXT PRIMARY KEY,
    notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    title       TEXT NOT NULL DEFAULT '',
    content     TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
)
"""

AUDIO_DDL = """
CREATE TABLE {name} (
    id           TEXT PRIMARY KEY,
    notebook_id  TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    title        TEXT NOT NULL,
    language     TEXT NOT NULL DEFAULT 'en',
    script       TEXT,                      -- JSON [{{"speaker": "A", "line": "..."}}]
    file_path    TEXT,
    duration_sec REAL,
    status       TEXT NOT NULL DEFAULT 'pending',  -- pending|scripting|voicing|done|failed
    progress     TEXT NOT NULL DEFAULT '{{}}',     -- JSON {{stage, done, total, error}}
    model        TEXT,
    created_at   TEXT NOT NULL
)
"""

STUDY_AIDS_DDL = """
CREATE TABLE {name} (
    id          TEXT PRIMARY KEY,
    notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,              -- summary | flashcards | quiz
    title       TEXT NOT NULL,
    format      TEXT NOT NULL,              -- text | json
    content     TEXT NOT NULL,
    model       TEXT,
    created_at  TEXT NOT NULL
)
"""

MESSAGES_DDL = """
CREATE TABLE {name} (
    id          TEXT PRIMARY KEY,
    notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    role        TEXT NOT NULL,              -- user | assistant
    content     TEXT NOT NULL,
    sources     TEXT NOT NULL DEFAULT '[]', -- JSON, the passages an answer used
    model       TEXT,
    created_at  TEXT NOT NULL
)
"""

INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_sources_notebook ON sources(notebook_id)",
    "CREATE INDEX IF NOT EXISTS idx_notes_notebook ON notes(notebook_id)",
    "CREATE INDEX IF NOT EXISTS idx_messages_notebook ON messages(notebook_id)",
    "CREATE INDEX IF NOT EXISTS idx_aids_notebook ON study_aids(notebook_id)",
    "CREATE INDEX IF NOT EXISTS idx_audio_notebook ON audio_overviews(notebook_id)",
    "CREATE INDEX IF NOT EXISTS idx_chunks_source ON chunks(source_id)",
]

TABLES = [
    ("notebooks", NOTEBOOKS_DDL),
    ("sources", SOURCES_DDL),
    ("chunks", CHUNKS_DDL),
    ("settings", SETTINGS_DDL),
    ("notes", NOTES_DDL),
    ("messages", MESSAGES_DDL),
    ("study_aids", STUDY_AIDS_DDL),
    ("audio_overviews", AUDIO_DDL),
]


# ==================== FULL-TEXT SEARCH ====================
# A standalone FTS5 index holding its own copy of the chunk text, keyed by
# chunk id.
#
# The obvious design is an external-content index (content='chunks'), which
# saves the duplicate text. We used that and it broke: an external index is
# keyed by chunks.rowid, and the foreign-key migration rebuilds the chunks
# table, which reassigns every rowid. The index then pointed at rows that had
# moved, and SQLite reported the whole database as malformed on the next
# delete. "integrity-check" does not catch it, because the index is
# internally consistent -- it just describes a table that no longer exists in
# that shape.
#
# Keyed by a stable id, that failure is impossible, and deletes are ordinary
# DELETEs instead of FTS5's fragile 'delete' command. The duplicated text
# costs a few MB. Worth it.

FTS_DDL = """
CREATE VIRTUAL TABLE chunks_fts USING fts5(
    chunk_id UNINDEXED,
    text,
    tokenize="unicode61 remove_diacritics 2"
)
"""

FTS_TRIGGERS = [
    """
    CREATE TRIGGER IF NOT EXISTS chunks_fts_insert AFTER INSERT ON chunks BEGIN
        INSERT INTO chunks_fts(chunk_id, text) VALUES (new.id, new.text);
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS chunks_fts_delete AFTER DELETE ON chunks BEGIN
        DELETE FROM chunks_fts WHERE chunk_id = old.id;
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS chunks_fts_update AFTER UPDATE ON chunks BEGIN
        DELETE FROM chunks_fts WHERE chunk_id = old.id;
        INSERT INTO chunks_fts(chunk_id, text) VALUES (new.id, new.text);
    END
    """,
]


def _fts_is_current(conn) -> bool:
    """Is the existing index the standalone kind, not the old rowid-based one?"""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='chunks_fts'"
    ).fetchone()
    return bool(row) and "chunk_id" in (row["sql"] or "")


def _setup_fts(conn):
    """Create the search index if needed, and make sure it matches the chunks."""
    if not _fts_is_current(conn):
        # either missing, or the old external-content version being replaced
        for name in ("chunks_fts_insert", "chunks_fts_delete", "chunks_fts_update"):
            conn.execute(f"DROP TRIGGER IF EXISTS {name}")
        conn.execute("DROP TABLE IF EXISTS chunks_fts")
        conn.execute(FTS_DDL)
        conn.commit()

    for sql in FTS_TRIGGERS:
        conn.execute(sql)

    total = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    indexed = conn.execute("SELECT COUNT(*) FROM chunks_fts").fetchone()[0]

    if indexed != total:
        conn.execute("DELETE FROM chunks_fts")
        conn.execute("INSERT INTO chunks_fts(chunk_id, text) SELECT id, text FROM chunks")
        if total:
            print(f"[Kitab] Search index built for {total} chunks")

    conn.commit()


def init_db():
    """Create the tables if they are missing, then upgrade an older database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA recursive_triggers = ON")
    try:
        for name, ddl in TABLES:
            if not _table_exists(conn, name):
                conn.execute(ddl.format(name=name))
        for sql in INDEXES:
            conn.execute(sql)
        # the settings row always exists, so the rest of the code never has
        # to worry about whether it has been created yet
        conn.execute("INSERT OR IGNORE INTO settings (id) VALUES (1)")
        conn.commit()
        _migrate(conn)
        _setup_fts(conn)
        err_json = json.dumps({"error": "Interrupted when Kitab closed"})
        conn.execute(
            "UPDATE sources SET status = 'failed', meta = ? WHERE status = 'processing'",
            (err_json,),
        )
        conn.execute(
            "UPDATE audio_overviews SET status = 'failed', progress = ? "
            "WHERE status IN ('pending', 'scripting', 'voicing')",
            (err_json,),
        )
        conn.commit()
    finally:
        conn.close()


# ==================== MIGRATIONS ====================

def _table_exists(conn, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()
    return row is not None


def _columns(conn, table: str) -> list[str]:
    return [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]


def _migrate(conn):
    """Bring an older database up to the current schema. Each step is idempotent."""

    # --- M1: chunks.embedding (did not exist in the first version) ---
    if "embedding" not in _columns(conn, "chunks"):
        conn.execute("ALTER TABLE chunks ADD COLUMN embedding BLOB")
        conn.commit()

    # --- M2: sources.url (for URL and YouTube sources) ---
    if "url" not in _columns(conn, "sources"):
        conn.execute("ALTER TABLE sources ADD COLUMN url TEXT")
        conn.commit()

    # --- M3: sources.summary (one-line description of each source) ---
    if "summary" not in _columns(conn, "sources"):
        conn.execute("ALTER TABLE sources ADD COLUMN summary TEXT")
        conn.commit()

    # --- M4: FOREIGN KEY constraints ---
    # The original tables had no foreign keys, so deleting a notebook left its
    # sources and chunks orphaned in the database. SQLite cannot add a foreign
    # key with ALTER TABLE, so the table has to be rebuilt.
    missing_fk = [
        t for t in ("sources", "chunks")
        if not conn.execute(f"PRAGMA foreign_key_list({t})").fetchall()
    ]
    if missing_fk:
        _rebuild_with_foreign_keys(conn)

    # --- M5: settings.embed_model ---
    # Vectors are only comparable to other vectors from the same model, so we
    # record which one produced them. See services/reembed.py.
    if "embed_model" not in _columns(conn, "settings"):
        conn.execute("ALTER TABLE settings ADD COLUMN embed_model TEXT")
        conn.commit()

    # --- M6: audio_overviews.language ---
    if "language" not in _columns(conn, "audio_overviews"):
        conn.execute(
            "ALTER TABLE audio_overviews ADD COLUMN language TEXT NOT NULL DEFAULT 'en'"
        )
        conn.commit()

    # --- M7: settings.offline_mode ---
    if "offline_mode" not in _columns(conn, "settings"):
        conn.execute(
            "ALTER TABLE settings ADD COLUMN offline_mode INTEGER NOT NULL DEFAULT 0"
        )
        conn.commit()


def _backup_db():
    """Copy the database before a rebuild -- cheap insurance."""
    if os.path.exists(DB_PATH):
        backup = DB_PATH + ".backup"
        shutil.copy2(DB_PATH, backup)
        print(f"[Kitab] Migrating the database. Backup saved to: {backup}")


def _rebuild_with_foreign_keys(conn):
    """
    The standard SQLite table rebuild:
      create the new table -> copy the rows -> drop the old one -> rename.
    """
    _backup_db()

    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("BEGIN")
    try:
        # Clear out rows that are already orphaned, or the new constraints
        # would reject them.
        conn.execute("DELETE FROM chunks WHERE source_id NOT IN (SELECT id FROM sources)")
        conn.execute("DELETE FROM sources WHERE notebook_id NOT IN (SELECT id FROM notebooks)")

        # sources first, then chunks (chunks reference sources)
        for table, ddl in (("sources", SOURCES_DDL), ("chunks", CHUNKS_DDL)):
            tmp = f"{table}__new"
            conn.execute(ddl.format(name=tmp))

            # copy only the columns that exist on both sides
            shared = [c for c in _columns(conn, table) if c in _columns(conn, tmp)]
            cols = ", ".join(shared)
            conn.execute(f"INSERT INTO {tmp} ({cols}) SELECT {cols} FROM {table}")

            conn.execute(f"DROP TABLE {table}")
            conn.execute(f"ALTER TABLE {tmp} RENAME TO {table}")

        # indexes have to be recreated after the rename
        for sql in INDEXES:
            conn.execute(sql)

        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")

    # verify nothing broke
    broken = conn.execute("PRAGMA foreign_key_check").fetchall()
    if broken:
        raise RuntimeError(f"{len(broken)} foreign keys are broken after the migration")
    print("[Kitab] Migration complete -- cascade delete now works.")


def vacuum():
    """
    Rewrite the whole database file.

    Deleting or overwriting a row only marks the old pages as free -- the
    original bytes stay in the file until something happens to reuse them.
    For ordinary data that is harmless, but an old API key sitting in slack
    space is not. VACUUM rebuilds the file so the freed pages are gone.

    Called whenever a key is removed or replaced.
    """
    # isolation_level=None -> autocommit; VACUUM cannot run inside a transaction
    conn = sqlite3.connect(DB_PATH, isolation_level=None)
    try:
        conn.execute("VACUUM")
    finally:
        conn.close()


def compact():
    """
    Erase what a delete left behind, and give the disk space back.

    Deleting a notebook empties the tables but leaves the content in the
    file twice over:

      * SQLite marks the row's pages free without wiping them, so the text
        stays readable in the raw file until something reuses those pages.
      * FTS5 records a deletion as a marker appended to its index rather
        than removing the postings, so the words of a deleted document stay
        in the search index -- which is why the tables can read as empty
        while the file is still full.

    'optimize' merges the index down and drops what is no longer referenced;
    VACUUM then rewrites the file without the free pages. Measured after
    deleting a 510-page book: 17.6 MB -> 0.12 MB, with no trace of the text
    left in the file.
    """
    conn = sqlite3.connect(DB_PATH, isolation_level=None)
    try:
        # Nothing was freed, so there is nothing to scrub. Skipping matters:
        # VACUUM rewrites everything that is being *kept*, so it is not free
        # on a large library.
        if conn.execute("PRAGMA freelist_count").fetchone()[0] == 0:
            return
        conn.execute("INSERT INTO chunks_fts(chunks_fts) VALUES('optimize')")
        conn.execute("VACUUM")
    except Exception as e:                                   # noqa: BLE001
        # Reclaiming space must never fail the delete the user asked for.
        print(f"[Kitab] Could not compact the database: {e}")
    finally:
        conn.close()
