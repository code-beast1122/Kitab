"""Round-trip and validation tests for .kitab notebook export and import."""

import io
import json
import os
import zipfile

import numpy as np
import pytest
from fastapi.testclient import TestClient

import backend.config as config
import backend.db.database as database
from backend.db import queries as q
from backend.main import app
from backend.services import vectors


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


def test_export_import_round_trip(tmp_path, monkeypatch):
    """Export a full notebook to a temp .kitab file, import into a fresh temp DB, and verify."""
    # --- 1. Populate source database ---
    src_db = str(tmp_path / "source.db")
    src_files = str(tmp_path / "src_files")
    os.makedirs(src_files, exist_ok=True)
    monkeypatch.setattr(config, "DB_PATH", src_db)
    monkeypatch.setattr(database, "DB_PATH", src_db)
    monkeypatch.setattr(config, "FILES_DIR", src_files)
    database.init_db()

    client = TestClient(app)
    nb = client.post("/api/notebooks", json={"title": "Physics Notes", "description": "Ch 1-3"}).json()
    nb_id = nb["id"]

    # Create a real raw file on disk for the source
    raw_file = os.path.join(src_files, "abc12345_notes.txt")
    raw_content = b"Newton's laws describe motion and forces.\n"
    with open(raw_file, "wb") as f:
        f.write(raw_content)

    src_id = "src11111"
    q.create_source(
        src_id, nb_id, "txt", "notes.txt", raw_file, None,
        "ready", json.dumps({"chars": len(raw_content)}), "2026-01-01T10:00:00",
    )
    q.set_source_summary(src_id, "Summary of Newton's laws.")

    emb1 = vectors.to_blob([0.1, 0.2, 0.3, 0.4])
    emb2 = vectors.to_blob([0.5, 0.6, 0.7, 0.8])
    q.insert_chunks([
        ("chk11111", src_id, 0, "Newton's first law is inertia.", 1, emb1),
        ("chk22222", src_id, 1, "F equals m times a.", 2, emb2),
    ])

    q.create_note("note1111", nb_id, "Key Formula", "F = m * a", "2026-01-01T10:05:00")
    q.add_message("msg11111", nb_id, "user", "What is the second law?", "[]", None, "2026-01-01T10:06:00")
    q.add_message(
        "msg22222", nb_id, "assistant", "Force equals mass times acceleration [1].",
        json.dumps([{"source_id": src_id, "source_title": "notes.txt", "seq": 1}]),
        "llama3.2", "2026-01-01T10:06:05",
    )
    q.create_aid(
        "aid11111", nb_id, "summary", "Quick Summary", "text",
        "Covers Newton's first and second laws.", "llama3.2", "2026-01-01T10:07:00",
    )
    q.import_audio_overview(
        "aud11111", nb_id, "Physics Overview", "en",
        json.dumps([{"speaker": "A", "line": "Welcome to physics."}]),
        None, 12.5, "done", "{}", "llama3.2", "2026-01-01T10:08:00",
    )

    # --- 2. Export to a temp .kitab file ---
    export_res = client.get(f"/api/notebooks/{nb_id}/export")
    assert export_res.status_code == 200
    kitab_file = tmp_path / "physics.kitab"
    kitab_file.write_bytes(export_res.content)

    with zipfile.ZipFile(kitab_file, "r") as zf:
        names = set(zf.namelist())
        assert "manifest.json" in names
        assert "data.json" in names
        manifest = json.loads(zf.read("manifest.json"))
        assert manifest["format"] == "kitab"
        assert manifest["version"] == 1
        assert manifest["notebook"]["title"] == "Physics Notes"
        assert "exported_at" in manifest

    # --- 3. Import into a fresh, separate temp database ---
    dst_db = str(tmp_path / "dest.db")
    dst_files = str(tmp_path / "dst_files")
    os.makedirs(dst_files, exist_ok=True)
    monkeypatch.setattr(config, "DB_PATH", dst_db)
    monkeypatch.setattr(database, "DB_PATH", dst_db)
    monkeypatch.setattr(config, "FILES_DIR", dst_files)
    database.init_db()

    with open(kitab_file, "rb") as f:
        import_res = client.post(
            "/api/notebooks/import",
            files={"file": ("physics.kitab", f, "application/zip")},
        )
    assert import_res.status_code == 200
    restored = import_res.json()
    new_nb_id = restored["id"]
    assert restored["title"] == "Physics Notes"
    assert restored["description"] == "Ch 1-3"

    # Verify sources & restored raw file
    sources = q.list_sources_full(new_nb_id)
    assert len(sources) == 1
    r_src = sources[0]
    assert r_src["title"] == "notes.txt"
    assert r_src["type"] == "txt"
    assert r_src["summary"] == "Summary of Newton's laws."
    assert r_src["raw_path"] and os.path.isfile(r_src["raw_path"])
    assert open(r_src["raw_path"], "rb").read() == raw_content

    # Verify chunks & exact embeddings (no re-embedding needed)
    chunks = q.fetch_source_chunks_full(r_src["id"])
    assert len(chunks) == 2
    assert [c["text"] for c in chunks] == [
        "Newton's first law is inertia.",
        "F equals m times a.",
    ]
    assert [c["page"] for c in chunks] == [1, 2]
    assert chunks[0]["embedding"] == emb1
    assert chunks[1]["embedding"] == emb2
    assert np.allclose(vectors.from_blob(chunks[0]["embedding"]), [0.1, 0.2, 0.3, 0.4])

    # Verify notes
    notes = q.list_notes(new_nb_id)
    assert len(notes) == 1
    assert notes[0]["title"] == "Key Formula"
    assert notes[0]["content"] == "F = m * a"

    # Verify chat messages & remapped citation source_id
    messages = q.list_messages(new_nb_id)
    assert len(messages) == 2
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[0]["content"] == "What is the second law?"
    assert messages[1]["content"] == "Force equals mass times acceleration [1]."
    cites = json.loads(messages[1]["sources"])
    assert cites[0]["source_id"] == r_src["id"]

    # Verify study aids & audio overviews
    aids = q.list_aids(new_nb_id)
    assert len(aids) == 1
    assert aids[0]["kind"] == "summary"
    assert aids[0]["title"] == "Quick Summary"

    audios = q.list_audio_full(new_nb_id)
    assert len(audios) == 1
    assert audios[0]["title"] == "Physics Overview"
    assert audios[0]["duration_sec"] == 12.5


def test_import_rejects_corrupt_and_wrong_version_archives(client):
    # Not a ZIP at all
    res = client.post(
        "/api/notebooks/import",
        files={"file": ("bad.kitab", b"not-a-zip", "application/zip")},
    )
    assert res.status_code == 400
    assert "zip" in res.json()["detail"].lower()

    # ZIP missing manifest.json
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("data.json", "{}")
    res = client.post(
        "/api/notebooks/import",
        files={"file": ("missing.kitab", buf.getvalue(), "application/zip")},
    )
    assert res.status_code == 400
    assert "manifest.json" in res.json()["detail"].lower()

    # Wrong manifest version
    buf2 = io.BytesIO()
    with zipfile.ZipFile(buf2, "w") as zf:
        zf.writestr("manifest.json", json.dumps({"format": "kitab", "version": 99}))
        zf.writestr("data.json", json.dumps({"sources": [], "notes": [], "messages": [], "study_aids": []}))
    res = client.post(
        "/api/notebooks/import",
        files={"file": ("v99.kitab", buf2.getvalue(), "application/zip")},
    )
    assert res.status_code == 400
    assert "version" in res.json()["detail"].lower()


def test_export_missing_notebook_returns_404(client):
    res = client.get("/api/notebooks/nonexistent/export")
    assert res.status_code == 404
