"""
Reading and writing the user's provider settings.

Sits between the raw settings row and everything that needs an LLM, so the
chat router never touches JSON blobs or encryption directly.
"""

import json

from backend.db import queries as q
from backend.db.database import vacuum
from backend.services import providers
from backend.services.crypto import decrypt, encrypt, mask
from backend.services.llm import ProviderConfig


class NotConfigured(Exception):
    """No usable provider is set up yet. The UI turns this into a nudge."""


def _load() -> tuple[dict, str | None, str | None]:
    row = q.get_settings()
    try:
        saved = json.loads(row.get("providers") or "{}")
    except ValueError:
        saved = {}
    return saved, row.get("active_provider"), row.get("active_model")


# ==================== READ ====================

def is_offline() -> bool:
    return q.get_offline_mode()


def set_offline(enabled: bool):
    q.save_offline_mode(enabled)


def public_state() -> dict:
    """
    Everything the Settings page needs -- with keys masked.

    The plaintext key never leaves the backend. The UI only ever sees
    something like "nvapi******jEob", which is enough to confirm a key is
    saved and useless to anyone who intercepts it.
    """
    saved, active_provider, active_model = _load()

    configured = {}
    for pid, entry in saved.items():
        plain = decrypt(entry.get("api_key", ""))
        configured[pid] = {
            "base_url": entry.get("base_url") or providers.PROVIDERS.get(pid, {}).get("base_url", ""),
            "has_key": bool(entry.get("api_key")),
            # a key that will not decrypt means the DB came from another machine
            "key_unreadable": bool(entry.get("api_key")) and plain is None,
            "masked_key": mask(plain),
        }

    return {
        "catalog": providers.catalog(),
        "configured": configured,
        "active_provider": active_provider,
        "active_model": active_model,
        "offline_mode": is_offline(),
    }


def provider_config(pid: str) -> ProviderConfig:
    """Build a ready-to-use client config for one provider."""
    try:
        preset = providers.get(pid)
    except KeyError:
        raise NotConfigured(f"Unknown provider: {pid}") from None

    if is_offline() and not providers.is_local(pid):
        raise NotConfigured(
            f"Offline mode is enabled: {preset['label']} is a cloud provider and is blocked. "
            "Switch to Ollama (local) or turn off Offline mode in Settings."
        )

    saved, _, _ = _load()
    entry = saved.get(pid, {})

    base_url = entry.get("base_url") or preset["base_url"]
    api_key = decrypt(entry.get("api_key", "")) if entry.get("api_key") else None

    if preset["needs_key"] and not api_key:
        if entry.get("api_key"):
            raise NotConfigured(
                f"The saved {preset['label']} key cannot be read on this machine. "
                "Please enter it again in Settings."
            )
        raise NotConfigured(f"No API key saved for {preset['label']}.")

    if not base_url:
        raise NotConfigured(f"No base URL set for {preset['label']}.")

    return ProviderConfig(
        id=pid,
        kind=preset["kind"],
        base_url=base_url,
        api_key=api_key,
        extra_body=preset.get("extra_body", {}),
    )


def active_config() -> tuple[ProviderConfig, str]:
    """The provider and model the user chose. Raises NotConfigured if unset."""
    _, pid, model = _load()
    if not pid:
        raise NotConfigured("No provider selected yet. Open Settings to add one.")
    if not model:
        raise NotConfigured("No model selected yet. Open Settings to pick one.")
    return provider_config(pid), model


def is_ready() -> bool:
    try:
        active_config()
        return True
    except NotConfigured:
        return False


# ==================== WRITE ====================

def save_provider(pid: str, api_key: str | None, base_url: str | None):
    """
    Save or update one provider.

    api_key=None means "leave whatever is stored alone" -- that is how the UI
    can save a changed base URL without the user retyping their key.
    """
    if pid not in providers.PROVIDERS:
        raise NotConfigured(f"Unknown provider: {pid}")

    saved, active_provider, active_model = _load()
    entry = saved.get(pid, {})

    if api_key is not None:
        entry["api_key"] = encrypt(api_key.strip()) if api_key.strip() else ""
    if base_url is not None:
        entry["base_url"] = base_url.strip()

    saved[pid] = entry
    q.save_providers(json.dumps(saved))

    # replacing a key leaves the previous ciphertext in the file's free pages
    if api_key is not None:
        vacuum()


def forget_provider(pid: str):
    """Remove a provider and scrub its key from the database file."""
    saved, active_provider, active_model = _load()
    saved.pop(pid, None)
    q.save_providers(json.dumps(saved))
    # if we just deleted the active provider, nothing is active any more
    if active_provider == pid:
        q.save_active(None, None)
    # the row is updated, but the old bytes linger until the file is rebuilt
    vacuum()


def set_active(pid: str, model: str):
    if pid not in providers.PROVIDERS:
        raise NotConfigured(f"Unknown provider: {pid}")
    if is_offline() and not providers.is_local(pid):
        label = providers.PROVIDERS[pid]["label"]
        raise NotConfigured(
            f"Offline mode is enabled: {label} is a cloud provider and cannot be activated. "
            "Use Ollama (local) or turn off Offline mode in Settings."
        )
    q.save_active(pid, model)
