"""The only place that knows about LLM provider SDKs. Agents ask for a model, not a vendor."""

from __future__ import annotations

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from atlas.config import settings


def get_llm(
    model: str | None = None,
    *,
    provider: str = "google_genai",
    temperature: float = 0.0,
    **kwargs,
) -> BaseChatModel:
    """Return a chat model.

    `temperature=0.0` by default so the code-based and determinism evaluations are
    as reproducible as the provider allows. Swap providers by changing only this file.
    """
    return init_chat_model(
        model or settings.default_model,
        model_provider=provider,
        temperature=temperature,
        api_key=settings.google_api_key or None,
        **kwargs,
    )


def resolve_model(model: str | BaseChatModel | None = None) -> BaseChatModel:
    """Accept a model id, a ready chat model, or None → always return a chat model.

    Lets agent factories take `model=` as either a string (the eval matrix passes ids)
    or a pre-built model, without each caller branching on the type.
    """
    if isinstance(model, BaseChatModel):
        return model
    return get_llm(model)
