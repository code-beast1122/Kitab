"""API smoke tests for health, settings/offline mode, and bundled sample notebook."""

import asyncio
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.routers import notebooks as notebooks_router
from backend.services.audio import tts


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


def test_health_endpoint_rich_fields(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()

    assert data["status"] == "ok"
    assert data["app"] == "Kitab"
    assert isinstance(data["offline_mode"], bool)
    assert isinstance(data["ollama"], dict)
    assert isinstance(data["ollama"]["reachable"], bool)
    assert isinstance(data["voices"], dict)
    assert isinstance(data["voices"]["piper_ready"], bool)
    assert isinstance(data["embedding_model"], dict)
    assert "model" in data["embedding_model"]


def test_settings_and_offline_mode_blocking(client):
    res = client.get("/api/settings")
    assert res.status_code == 200
    assert res.json()["offline_mode"] is False

    # Turn offline mode ON
    res = client.put("/api/settings/offline", json={"enabled": True})
    assert res.status_code == 200
    assert res.json()["offline_mode"] is True

    # Cloud provider call must be blocked with a clear message
    res = client.get("/api/settings/providers/groq/models")
    assert res.status_code == 400
    assert "offline" in res.json()["detail"].lower()

    # Online edge-tts must also be blocked when offline mode is on
    with pytest.raises(tts.TTSError, match="(?i)offline"):
        asyncio.run(tts.speak_edge("hello", "A", "ur"))

    # Turn offline mode back OFF
    res = client.put("/api/settings/offline", json={"enabled": False})
    assert res.status_code == 200
    assert res.json()["offline_mode"] is False


def test_load_sample_notebook_endpoint(client, monkeypatch):
    submitted = []
    monkeypatch.setattr(
        notebooks_router.ingest_worker,
        "submit",
        lambda src_id, job, *args: submitted.append((src_id, args)),
    )

    res = client.post("/api/notebooks/sample")
    assert res.status_code == 200
    nb = res.json()
    assert nb["title"] == "Sample Notebook"
    assert len(submitted) == 2

    sources_res = client.get(f"/api/notebooks/{nb['id']}/sources")
    assert sources_res.status_code == 200
    assert len(sources_res.json()) == 2
