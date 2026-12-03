"""Provider-agnostic model factory built on Agno's model classes.

Switching provider is one env var (``AYURVAIDYA_LLM_PROVIDER``); no agent code
changes. This mirrors the proposal's "Gemini / OpenAI / Anthropic / Ollama"
decision area.
"""
from __future__ import annotations

from agno.models.base import Model

from ayurvaidya.config import get_settings

_DEFAULTS = {
    "ollama": "llama3.1:latest",
    "openai": "gpt-4.1",
    "anthropic": "claude-sonnet-4-5",
    "gemini": "gemini-2.5-flash",
}


def build_model(model_id: str | None = None, provider: str | None = None) -> Model:
    s = get_settings()
    provider = provider or s.llm_provider
    model_id = model_id or (s.llm_model if provider == s.llm_provider else _DEFAULTS[provider])

    if provider == "ollama":
        from agno.models.ollama import Ollama

        return Ollama(id=model_id, host=s.ollama_host, options={"temperature": s.llm_temperature, "num_ctx": s.ollama_num_ctx})
    if provider == "openai":
        from agno.models.openai import OpenAIChat

        return OpenAIChat(id=model_id, temperature=s.llm_temperature)
    if provider == "anthropic":
        from agno.models.anthropic import Claude

        return Claude(id=model_id, temperature=s.llm_temperature)
    if provider == "gemini":
        from agno.models.google import Gemini

        return Gemini(id=model_id, temperature=s.llm_temperature)
    raise ValueError(f"Unknown LLM provider: {provider}")


def get_model() -> Model:
    """Primary reasoning model."""
    return build_model()


def get_judge_model() -> Model:
    """Model used for Agent-as-Judge / lightweight steps (defaults to primary)."""
    s = get_settings()
    return build_model(s.judge_model or None)
