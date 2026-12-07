"""FastAPI app -- wiring only; the real work lives in routers/ and services/."""

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
import httpx

from backend.config import APP_NAME, ROOT_DIR
from backend.db.database import init_db
from backend.routers import audio, chat, notebooks, notes, search, settings, sources, study
from backend.services import embeddings, providers, reembed, settings_store
from backend.services.audio import tts

app = FastAPI(title=f"{APP_NAME} API")

# the desktop window is same-origin, but in dev Vite runs on its own port
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()

# If the embedding model changed since last run, the stored vectors are
# stale. This checks in milliseconds and rebuilds in the background.
reembed.check_and_start()

app.include_router(notebooks.router)
app.include_router(chat.router)
app.include_router(notes.router)
app.include_router(study.router)
app.include_router(audio.router)
app.include_router(sources.router)
app.include_router(search.router)
app.include_router(settings.router)


async def _check_ollama() -> dict:
    try:
        base_url = settings_store.provider_config("ollama").base_url
    except Exception:                                       # noqa: BLE001
        base_url = providers.PROVIDERS["ollama"]["base_url"]

    url = f"{base_url.rstrip('/')}/models"
    try:
        async with httpx.AsyncClient(timeout=0.6) as client:
            r = await client.get(url)
        if r.status_code == 200:
            models = r.json().get("data", [])
            return {"reachable": True, "base_url": base_url, "models_count": len(models)}
        return {"reachable": False, "base_url": base_url, "status_code": r.status_code}
    except Exception:                                       # noqa: BLE001
        return {"reachable": False, "base_url": base_url}


@app.get("/api/health")
async def health():
    body = {
        "status": "ok",
        "app": APP_NAME,
        "offline_mode": settings_store.is_offline(),
        "ollama": await _check_ollama(),
        "voices": {
            "piper_ready": len(tts.missing_voices("en")) == 0,
            "installed": [n for n in tts.PIPER_VOICES.values() if tts.is_installed(n)],
            "missing": tts.missing_voices("en"),
        },
        "embedding_model": embeddings.cache_status(),
    }
    if reembed.status["running"]:
        body["reindexing"] = reembed.status
    return body


# ---------- React UI ----------
# Serve the built files. This mount must come LAST, otherwise it would
# swallow the /api/* routes as well.
UI_DIR = os.path.join(ROOT_DIR, "frontend", "dist")

if os.path.isdir(UI_DIR):
    app.mount("/", StaticFiles(directory=UI_DIR, html=True), name="ui")
else:
    @app.get("/", response_class=HTMLResponse)
    def missing_ui():
        return (
            "<h1 style='font-family:sans-serif'>Kitab</h1>"
            "<p>No UI build found. Run <code>cd frontend &amp;&amp; npm install &amp;&amp; npm run build</code></p>"
        )
