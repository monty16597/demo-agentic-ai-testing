"""The only place that knows about LLM provider SDKs. Agents ask for a model, not a vendor.

A model id may carry a provider prefix so the evaluation matrix can mix providers:

    "gemini-2.5-flash-lite"     -> Google GenAI (the default provider)
    "ollama:qwen2.5:0.5b"       -> a local Ollama model (note: Ollama tags use ':' too,
                                   so we split only on the FIRST colon)

This is what lets the determinism report compare a strong hosted model against a tiny
local one in the same run.
"""

from __future__ import annotations

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from atlas.config import settings

# Providers we recognise as a "provider:model" prefix. Anything else is treated as a bare
# Google model name.
_KNOWN_PROVIDERS = {"google_genai", "ollama", "openai", "anthropic"}


def _split_provider(model: str) -> tuple[str, str]:
    """'ollama:qwen2.5:0.5b' -> ('ollama', 'qwen2.5:0.5b'); 'gemini-…' -> ('google_genai', …)."""
    if ":" in model:
        head, rest = model.split(":", 1)
        if head in _KNOWN_PROVIDERS:
            return head, rest
    return "google_genai", model


def get_llm(
    model: str,
    *,
    provider: str | None = None,
    temperature: float = 0.0,
    **kwargs,
) -> BaseChatModel:
    """Return a chat model for `model` (optionally prefixed with a provider).

    `temperature=0.0` by default so evaluations are as reproducible as the provider
    allows. Add a provider by extending this function — nothing else changes.
    """
    if provider is None:
        provider, model = _split_provider(model)

    if provider == "google_genai":
        kwargs.setdefault("api_key", settings.google_api_key or None)
    elif provider == "ollama":
        # Ollama runs locally; no key, just a base URL.
        kwargs.setdefault("base_url", settings.ollama_base_url)

    return init_chat_model(model, model_provider=provider, temperature=temperature, **kwargs)


def resolve_model(model: str | BaseChatModel | None = None) -> BaseChatModel:
    """Accept a model id, a ready chat model, or None → always return a chat model.

    Lets agent factories take `model=` as either a string (the eval matrix passes ids)
    or a pre-built model, without each caller branching on the type.
    """
    if isinstance(model, BaseChatModel):
        return model
    return get_llm(model)
