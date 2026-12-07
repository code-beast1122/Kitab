"""
The list of LLM providers Kitab knows about.

Almost every provider speaks the OpenAI /chat/completions format, so they
differ only by base URL. That is why there is no heavyweight routing
library here -- a preset is little more than a URL.

Anthropic is the exception: different endpoint, different request shape,
different auth header. It gets kind="anthropic" and its own adapter in
llm.py.
"""

PROVIDERS: dict[str, dict] = {
    "nvidia": {
        "label": "NVIDIA NIM",
        "kind": "openai",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "needs_key": True,
        "key_hint": "nvapi-...",
        "signup": "https://build.nvidia.com",
        "note": "Generous free tier. Nemotron models included.",
        # NIM's Nemotron models are reasoning models: without this they spend
        # tokens thinking out loud before answering. Harmless elsewhere, but
        # it is NVIDIA-specific so it only goes out to this provider.
        "extra_body": {"chat_template_kwargs": {"thinking": False}},
    },
    "groq": {
        "label": "Groq",
        "kind": "openai",
        "base_url": "https://api.groq.com/openai/v1",
        "needs_key": True,
        "key_hint": "gsk_...",
        "signup": "https://console.groq.com/keys",
        "note": "Free tier, very fast.",
    },
    "openai": {
        "label": "OpenAI",
        "kind": "openai",
        "base_url": "https://api.openai.com/v1",
        "needs_key": True,
        "key_hint": "sk-...",
        "signup": "https://platform.openai.com/api-keys",
        "note": "Paid.",
    },
    "openrouter": {
        "label": "OpenRouter",
        "kind": "openai",
        "base_url": "https://openrouter.ai/api/v1",
        "needs_key": True,
        "key_hint": "sk-or-...",
        "signup": "https://openrouter.ai/keys",
        "note": "One key, many models. Some are free.",
    },
    "anthropic": {
        "label": "Anthropic",
        "kind": "anthropic",
        "base_url": "https://api.anthropic.com/v1",
        "needs_key": True,
        "key_hint": "sk-ant-...",
        "signup": "https://console.anthropic.com/settings/keys",
        "note": "Paid. Claude models.",
    },
    "ollama": {
        "label": "Ollama (local)",
        "kind": "openai",
        "base_url": "http://localhost:11434/v1",
        "needs_key": False,
        "editable_url": True,
        "signup": "https://ollama.com/download",
        "note": "Runs on your own machine. No key, no internet.",
    },
    "custom": {
        "label": "Custom (OpenAI-compatible)",
        "kind": "openai",
        "base_url": "",
        "needs_key": True,
        "editable_url": True,
        "note": "LM Studio, vLLM, llama.cpp, DeepSeek, Together -- anything "
                "that serves /chat/completions.",
    },
}


def get(provider_id: str) -> dict:
    """Look up a preset. Raises KeyError for an unknown id."""
    return PROVIDERS[provider_id]


def is_local(provider_id: str) -> bool:
    """Only Ollama runs locally without cloud calls."""
    return provider_id == "ollama"


def catalog() -> list[dict]:
    """The list the Settings page renders. No secrets in here."""
    return [
        {
            "id": pid,
            "label": p["label"],
            "kind": p["kind"],
            "default_base_url": p["base_url"],
            "needs_key": p["needs_key"],
            "editable_url": p.get("editable_url", False),
            "key_hint": p.get("key_hint", ""),
            "signup": p.get("signup", ""),
            "note": p.get("note", ""),
        }
        for pid, p in PROVIDERS.items()
    ]
