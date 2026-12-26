"""Local-only chat model client; unvalidated models remain disabled by default."""

from __future__ import annotations
import os
from functools import lru_cache


def is_chat_model_enabled() -> bool:
    return os.getenv("LOCAL_LLM_ENABLED", "false").strip().lower() in {"1", "true", "yes"}


def get_chat_model():
    if not is_chat_model_enabled():
        raise RuntimeError("The local language model is disabled pending safety validation.")
    return _cached_chat_model()


@lru_cache(maxsize=1)
def _cached_chat_model():
    provider = os.getenv("AI_PROVIDER", "local").strip().lower()
    if provider != "local":
        raise RuntimeError("Only local inference is supported; set AI_PROVIDER=local.")
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        base_url=os.getenv("LOCAL_LLM_BASE_URL", "http://127.0.0.1:8080/v1"),
        api_key=os.getenv("LOCAL_LLM_API_KEY", "local-not-required"),
        model=os.getenv("LOCAL_LLM_MODEL", "local-model"),
        temperature=0,
        timeout=120,
        max_retries=1,
    )
