"""Tests for SQLite schema initialization, migrations, and FTS5 triggers."""

import json
import sqlite3

from backend.db import database, queries as q
from backend.services import keyword


def test_init_db_creates_schema_and_settings(temp_db):
    with database.get_conn() as conn:
        tables = {
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert {
            "notebooks", "sources", "chunks", "settings",
            "notes", "messages", "study_aids", "audio_overviews", "chunks_fts",
        }.issubset(tables)

        cols = {r["name"] for r in conn.execute("PRAGMA table_info(settings)").fetchall()}
        assert {"embed_model", "offline_mode"}.issubset(cols)

        row = conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
        assert row is not None
        assert row["offline_mode"] == 0


def test_migrate_legacy_database_and_clean_orphans(tmp_path, monkeypatch):
    db_file = str(tmp_path / "legacy.db")
    monkeypatch.setattr(database, "DB_PATH", db_file)

    # Build an older-schema DB without FKs, embedding, url, summary, embed_model, offline_mode, language
    conn = sqlite3.connect(db_file)
    conn.executescript(
        """
        CREATE TABLE notebooks (id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT DEFAULT '', created_at TEXT NOT NULL);
        CREATE TABLE sources (id TEXT PRIMARY KEY, notebook_id TEXT NOT NULL, type TEXT NOT NULL, title TEXT NOT NULL, raw_path TEXT, status TEXT NOT NULL DEFAULT 'ready', meta TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL);
        CREATE TABLE chunks (id TEXT PRIMARY KEY, source_id TEXT NOT NULL, seq INTEGER NOT NULL, text TEXT NOT NULL, page INTEGER);
        CREATE TABLE settings (id INTEGER PRIMARY KEY CHECK (id = 1), providers TEXT NOT NULL DEFAULT '{}', active_provider TEXT, active_model TEXT);
        CREATE TABLE audio_overviews (id TEXT PRIMARY KEY, notebook_id TEXT NOT NULL, title TEXT NOT NULL, script TEXT, file_path TEXT, duration_sec REAL, status TEXT NOT NULL DEFAULT 'pending', progress TEXT NOT NULL DEFAULT '{}', model TEXT, created_at TEXT NOT NULL);
        INSERT INTO settings (id) VALUES (1);
        INSERT INTO notebooks VALUES ('nb1', 'Valid', '', '2026-01-01');
        INSERT INTO sources VALUES ('s_ok', 'nb1', 'txt', 'ok.txt', NULL, 'ready', '{}', '2026-01-01');
        INSERT INTO sources VALUES ('s_orphan', 'missing_nb', 'txt', 'orphan.txt', NULL, 'ready', '{}', '2026-01-01');
        INSERT INTO chunks VALUES ('c_ok', 's_ok', 0, 'hello world', NULL);
        INSERT INTO chunks VALUES ('c_orphan', 'missing_src', 0, 'orphan chunk', NULL);
        """
    )
    conn.commit()
    conn.close()

    # Run migration twice to verify idempotency
    database.init_db()
    database.init_db()

    with database.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == 1
        assert conn.execute("PRAGMA foreign_key_list(sources)").fetchall()
        assert conn.execute("PRAGMA foreign_key_list(chunks)").fetchall()
        assert "offline_mode" in {
            r["name"] for r in conn.execute("PRAGMA table_info(settings)").fetchall()
        }
        assert "language" in {
            r["name"] for r in conn.execute("PRAGMA table_info(audio_overviews)").fetchall()
        }
        assert conn.execute("SELECT COUNT(*) FROM chunks_fts").fetchone()[0] == 1


def test_fts5_triggers_on_insert_update_and_cascade_delete(temp_db):
    q.create_notebook("nb1", "Physics", "", "2026-01-01")
    q.create_source("s1", "nb1", "txt", "notes.txt", None, None, "ready", json.dumps({}), "2026-01-01")
    q.insert_chunks([
        ("c1", "s1", 0, "Quantum entanglement describes correlated particles.", 1, None),
        ("c2", "s1", 1, "Thermodynamics governs heat and entropy.", 2, None),
    ])

    # Insert trigger populated chunks_fts
    hits = keyword.search("nb1", "entanglement")
    assert len(hits) == 1
    assert hits[0]["id"] == "c1"

    # Update trigger updates chunks_fts
    with database.get_conn() as conn:
        conn.execute("UPDATE chunks SET text = ? WHERE id = ?", ("Superconductivity has zero resistance.", "c1"))
    assert keyword.search("nb1", "entanglement") == []
    assert len(keyword.search("nb1", "superconductivity")) == 1

    # Cascade delete fires FTS delete trigger via PRAGMA recursive_triggers = ON
    q.delete_notebook("nb1")
    with database.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM chunks_fts").fetchone()[0] == 0
