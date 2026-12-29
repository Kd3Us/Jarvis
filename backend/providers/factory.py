"""Builds the provider of a model role for the active provider (JAR-02).

- ``build_llm(role)``: ``LLM_PROVIDER`` = together -> ``TogetherLLMProvider`` (only
  ``TOGETHER_API_KEY`` required), groq -> ``GroqLLMProvider`` (only ``GROQ_KEY``).
  Model, max_tokens, fallback, retries and time limits come from ``config``. Every request goes
  through the token bucket of the account (``providers/rate_limiter.py``, QUA-03).
- ``RoleLLMs``: one provider per role, built once, for ``run_analysis(llm_for_role=...)``.

Load the ``.env`` before calling (``api.py`` and ``app.py`` do it).
"""

from __future__ import annotations

import os
import threading
from collections.abc import Callable

import config
from services.params import GenerationParams

from providers import groq_provider
from providers.base import LLMProvider
from providers.rate_limiter import limited, limiter_for
from providers.together_provider import (
    StreamTimeouts,
    TogetherLLMProvider,
    Transport,
    http_transport,
)


def _params(role: str, provider_name: str) -> GenerationParams:
    return GenerationParams.from_request({"max_tokens": config.max_tokens_for(role, provider_name)})


def build_together_llm(role: str, max_retries: int | None = None,
                       transport: Transport | None = None) -> TogetherLLMProvider:
    key = (os.getenv("TOGETHER_API_KEY") or "").strip()
    if not key:
        raise ValueError("TOGETHER_API_KEY absente : ajoute-la dans le fichier .env")
    name = config.PROVIDER_TOGETHER
    llm = TogetherLLMProvider(
        key,
        config.model_for(role, name),
        _params(role, name),
        role=role,
        # REV-02: another model may only read text, and would answer without seeing the image
        fallback_model="" if role == config.ROLE_IMAGE else config.model_for(config.ROLE_FALLBACK, name),
        max_retries=config.together_max_retries() if max_retries is None else max_retries,
        final_max_tokens=config.max_tokens_for("final", name),
        request_token_limit=config.request_token_limit(),
        timeouts=StreamTimeouts(*config.together_timeouts()),
        transport=transport or limited(http_transport, limiter_for(name)),
    )
    if llm.fallback_model == llm.model:   # it would fail again: the research model answers instead (D64)
        llm.fallback_model = config.model_for(config.ROLE_RESEARCH, name)
    return llm


def build_groq_llm(role: str, max_retries: int | None = None) -> groq_provider.GroqLLMProvider:
    """Same settings as ``build_agent_llm`` (5 SDK retries, ``LLM_REASONING_EFFORT``), per role.

    ``request_token_limit`` is not set: the agents keep ``REQUEST_TOKEN_LIMIT`` (7000).
    """
    name = config.PROVIDER_GROQ
    client = groq_provider.build_groq_client()
    if max_retries is not None:
        client = client.with_options(max_retries=max_retries)
    llm = groq_provider.GroqLLMProvider(
        client,
        config.model_for(role, name),
        params=_params(role, name),
        reasoning_effort=config.LLM_REASONING_EFFORT or None,
        role=role,
    )
    llm.final_max_tokens = config.max_tokens_for("final", name)
    return llm


def build_llm(role: str, max_retries: int | None = None) -> LLMProvider:
    """Provider of ``role`` for ``config.provider()``. ValueError (readable) if its key is missing."""
    if config.provider() == config.PROVIDER_TOGETHER:
        return build_together_llm(role, max_retries)
    return build_groq_llm(role, max_retries)


class RoleLLMs:
    """``role -> provider``, each built once (thread-safe). Pass it as ``llm_for_role``."""

    def __init__(self, build: Callable[[str], LLMProvider] = build_llm) -> None:
        self._build = build
        self._cache: dict[str, LLMProvider] = {}
        self._lock = threading.Lock()

    def __call__(self, role: str) -> LLMProvider:
        with self._lock:
            if role not in self._cache:
                self._cache[role] = self._build(role)
            return self._cache[role]
