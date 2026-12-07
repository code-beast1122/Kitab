"""
A thin LLM client.

Two shapes cover every provider Kitab supports:

  kind="openai"     POST {base}/chat/completions   Bearer auth
  kind="anthropic"  POST {base}/messages           x-api-key auth

Everything else -- Groq, NIM, OpenRouter, Ollama, LM Studio, vLLM -- is the
OpenAI shape with a different base URL, which is why there is no routing
library here.
"""

import json
from dataclasses import dataclass, field
from typing import AsyncIterator

import httpx

ANTHROPIC_VERSION = "2023-06-01"
TIMEOUT = httpx.Timeout(connect=10.0, read=120.0, write=30.0, pool=10.0)


class LLMError(Exception):
    """Anything that went wrong talking to a provider, phrased for the user."""


@dataclass
class ProviderConfig:
    id: str
    kind: str                 # "openai" | "anthropic"
    base_url: str
    api_key: str | None = None
    extra_body: dict = field(default_factory=dict)


# ==================== SHARED ====================

def _headers(cfg: ProviderConfig) -> dict:
    if cfg.kind == "anthropic":
        return {
            "x-api-key": cfg.api_key or "",
            "anthropic-version": ANTHROPIC_VERSION,
            "content-type": "application/json",
        }
    h = {"content-type": "application/json"}
    if cfg.api_key:
        h["Authorization"] = f"Bearer {cfg.api_key}"
    return h


def _url(cfg: ProviderConfig, path: str) -> str:
    if not cfg.base_url:
        raise LLMError("No base URL is set for this provider.")
    return f"{cfg.base_url.rstrip('/')}/{path.lstrip('/')}"


def _explain_http(status: int, body: str) -> str:
    """Turn a status code into something a user can act on."""
    snippet = body.strip()[:200]
    if status == 401:
        return "The API key was rejected (401). Check that you pasted it correctly."
    if status == 403:
        return "Access denied (403). This key may not have access to that model."
    if status == 404:
        return "Not found (404). The model name or base URL is probably wrong."
    if status == 429:
        return "Rate limited (429). Wait a moment, or try a smaller model."
    if status >= 500:
        return f"The provider had a server error ({status}). Try again shortly."
    return f"Request failed ({status}). {snippet}"


def _check_offline(cfg: ProviderConfig):
    from backend.services import providers, settings_store
    if settings_store.is_offline() and not providers.is_local(cfg.id):
        raise LLMError(
            f"Offline mode is enabled: cloud provider '{cfg.id}' is blocked. "
            "Use Ollama (local) or turn off Offline mode in Settings."
        )


def _explain_connect(e: Exception, cfg: ProviderConfig) -> str:
    if cfg.id == "ollama":
        return ("Could not reach Ollama. Is it running? "
                "Start it with `ollama serve`, then try again.")
    return f"Could not reach {cfg.base_url}. Check the URL and your internet connection."


# ==================== MODELS ====================

async def list_models(cfg: ProviderConfig) -> list[str]:
    """
    Ask the provider which models it actually serves.

    Worth doing live rather than hardcoding: NVIDIA retires model names, and
    a hardcoded dropdown would quietly start returning 404s.
    """
    _check_offline(cfg)
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            r = await client.get(_url(cfg, "models"), headers=_headers(cfg))
    except httpx.RequestError as e:
        raise LLMError(_explain_connect(e, cfg)) from e

    if r.status_code != 200:
        raise LLMError(_explain_http(r.status_code, r.text))

    try:
        data = r.json().get("data", [])
        ids = [m["id"] for m in data if m.get("id")]
    except (ValueError, KeyError, TypeError) as e:
        raise LLMError("The provider returned a model list we could not read.") from e

    return sorted(ids)


# ==================== CHAT ====================

def _openai_body(cfg, model, messages, max_tokens, stream) -> dict:
    body = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.3,     # grounded answers, not creative ones
        "stream": stream,
    }
    body.update(cfg.extra_body)   # e.g. NIM's thinking=False
    return body


def _anthropic_body(cfg, model, messages, max_tokens, stream) -> dict:
    # Anthropic takes the system prompt as its own field, not a message.
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    rest = [m for m in messages if m["role"] != "system"]
    body = {
        "model": model,
        "messages": rest,
        "max_tokens": max_tokens,
        "temperature": 0.3,
        "stream": stream,
    }
    if system:
        body["system"] = system
    body.update(cfg.extra_body)
    return body


def _delta_from_line(cfg: ProviderConfig, payload: str) -> str | None:
    """
    Pull the text out of one SSE data line. Returns None for lines that carry
    no visible text (role headers, pings, reasoning traces).

    Raises LLMError if the provider embedded an error in the stream -- NIM
    does exactly that, replying HTTP 200 and then putting a 503 in the body.
    """
    try:
        event = json.loads(payload)
    except ValueError:
        return None

    if isinstance(event, dict) and "error" in event:
        err = event["error"]
        msg = err.get("message") if isinstance(err, dict) else str(err)
        raise LLMError(msg or "The provider returned an error mid-stream.")

    if cfg.kind == "anthropic":
        if event.get("type") == "content_block_delta":
            return event.get("delta", {}).get("text")
        return None

    choices = event.get("choices") or []
    if not choices:
        return None
    delta = choices[0].get("delta") or {}
    # reasoning_content is the model thinking out loud -- deliberately dropped
    return delta.get("content")


async def stream_chat(
    cfg: ProviderConfig,
    model: str,
    messages: list[dict],
    max_tokens: int = 1024,
) -> AsyncIterator[str]:
    """Yield answer text as it arrives."""
    _check_offline(cfg)
    path = "messages" if cfg.kind == "anthropic" else "chat/completions"
    build = _anthropic_body if cfg.kind == "anthropic" else _openai_body
    body = build(cfg, model, messages, max_tokens, True)

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            async with client.stream("POST", _url(cfg, path),
                                     headers=_headers(cfg), json=body) as r:
                if r.status_code != 200:
                    raise LLMError(_explain_http(r.status_code, (await r.aread()).decode()))

                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    text = _delta_from_line(cfg, payload)
                    if text:
                        yield text
    except httpx.RequestError as e:
        raise LLMError(_explain_connect(e, cfg)) from e


async def complete(
    cfg: ProviderConfig,
    model: str,
    messages: list[dict],
    max_tokens: int = 256,
) -> str:
    """Non-streaming completion. Used by the Settings "Test" button."""
    _check_offline(cfg)
    path = "messages" if cfg.kind == "anthropic" else "chat/completions"
    build = _anthropic_body if cfg.kind == "anthropic" else _openai_body
    body = build(cfg, model, messages, max_tokens, False)

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            r = await client.post(_url(cfg, path), headers=_headers(cfg), json=body)
    except httpx.RequestError as e:
        raise LLMError(_explain_connect(e, cfg)) from e

    if r.status_code != 200:
        raise LLMError(_explain_http(r.status_code, r.text))

    data = r.json()
    if "error" in data:
        err = data["error"]
        raise LLMError(err.get("message") if isinstance(err, dict) else str(err))

    try:
        if cfg.kind == "anthropic":
            text = "".join(b.get("text", "") for b in data.get("content", []))
            finish = data.get("stop_reason")
        else:
            choice = data["choices"][0]
            text = choice["message"].get("content") or ""
            finish = choice.get("finish_reason")
    except (KeyError, IndexError, TypeError) as e:
        raise LLMError("The provider sent a reply we could not read.") from e

    if not text.strip():
        # Reasoning models (gpt-oss, o-series, DeepSeek-R1) think before they
        # write. On a tight budget the thinking uses it all and the visible
        # answer comes back empty -- which used to look like success.
        if finish in ("length", "max_tokens"):
            raise LLMError(
                "The model ran out of room before writing an answer. Reasoning models "
                "need a larger token budget -- try again or pick a different model."
            )
        raise LLMError("The provider returned an empty reply.")

    return text
