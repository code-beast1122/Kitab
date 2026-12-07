"""Settings: provider keys, model lists, and the connection test."""

import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.services import llm, settings_store
from backend.services.llm import LLMError
from backend.services.settings_store import NotConfigured

router = APIRouter(prefix="/api/settings", tags=["settings"])


class ProviderIn(BaseModel):
    # None means "do not change this field"
    api_key: str | None = None
    base_url: str | None = None


class ActiveIn(BaseModel):
    provider: str
    model: str


class TestIn(BaseModel):
    model: str | None = None


class OfflineIn(BaseModel):
    enabled: bool


@router.get("")
def read_settings():
    """Full settings state. API keys come back masked, never in plaintext."""
    return settings_store.public_state()


@router.put("/providers/{pid}")
def save_provider(pid: str, body: ProviderIn):
    try:
        settings_store.save_provider(pid, body.api_key, body.base_url)
    except NotConfigured as e:
        raise HTTPException(400, str(e)) from e
    return settings_store.public_state()


@router.delete("/providers/{pid}")
def forget_provider(pid: str):
    settings_store.forget_provider(pid)
    return settings_store.public_state()


@router.get("/providers/{pid}/models")
async def list_models(pid: str):
    """
    Ask the provider what it actually serves.

    Fetched live rather than hardcoded: providers retire model names, and a
    stale dropdown would send users straight into a 404.
    """
    try:
        cfg = settings_store.provider_config(pid)
        return {"models": await llm.list_models(cfg)}
    except NotConfigured as e:
        raise HTTPException(400, str(e)) from e
    except LLMError as e:
        raise HTTPException(502, str(e)) from e


@router.post("/providers/{pid}/test")
async def test_provider(pid: str, body: TestIn):
    """
    Send a tiny real request so a bad key fails here, loudly, instead of
    silently on the user's first question.
    """
    try:
        cfg = settings_store.provider_config(pid)
    except NotConfigured as e:
        raise HTTPException(400, str(e)) from e

    model = body.model
    if not model:
        try:
            models = await llm.list_models(cfg)
        except LLMError as e:
            raise HTTPException(502, str(e)) from e
        if not models:
            raise HTTPException(502, "The provider reported no available models.")
        model = models[0]

    started = time.perf_counter()
    try:
        reply = await llm.complete(
            cfg, model,
            [{"role": "user", "content": "Reply with the single word: ready"}],
            max_tokens=2000,   # reasoning models need headroom before they answer
        )
    except LLMError as e:
        raise HTTPException(502, str(e)) from e

    return {
        "ok": True,
        "model": model,
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "reply": reply.strip()[:120],
    }


@router.put("/active")
def set_active(body: ActiveIn):
    try:
        settings_store.set_active(body.provider, body.model)
    except NotConfigured as e:
        raise HTTPException(400, str(e)) from e
    return settings_store.public_state()


@router.put("/offline")
def set_offline(body: OfflineIn):
    settings_store.set_offline(body.enabled)
    return settings_store.public_state()
