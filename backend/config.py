"""Echo settings: LLM provider, model roles, max_tokens per role and API keys (JAR-02).

The only place that names a model. Every value can be overridden by an environment
variable (repo ``.env``); the functions read the environment at call time, so a ``.env``
loaded late (``api.py`` loads it on the first analysis) is taken into account.

- ``provider()``: ``LLM_PROVIDER`` = ``together`` (default) or ``groq``.
- ``model_for(role)``: model of a role (``MODEL_ROLES``), default depending on the provider.
- ``max_tokens_for(role)``: max_tokens of a role (``MAX_TOKENS_ROLES``), same principle.
- ``request_token_limit()``: forecast limit (prompt + max_tokens) of a budgeted agent on Together.
- ``required_api_key()`` / ``check_api_keys()``: only the key of the active provider is required.

``LLM_MODEL`` and ``LLM_REASONING_EFFORT`` (module constants) are kept for the Groq
provider built with an explicit client (``build_agent_llm(client)``, ``build_chat_llm(client)``).
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[1]

PROVIDER_TOGETHER, PROVIDER_GROQ = "together", "groq"
PROVIDERS: tuple[str, ...] = (PROVIDER_TOGETHER, PROVIDER_GROQ)
DEFAULT_PROVIDER = PROVIDER_TOGETHER
API_KEY_VARIABLES: dict[str, str] = {PROVIDER_TOGETHER: "TOGETHER_API_KEY", PROVIDER_GROQ: "GROQ_KEY"}

GROQ_DEFAULT_MODEL = "qwen/qwen3.8-27b"
# Agents, orchestrator, synthesis and chat. The account of the project is refused Qwen/Qwen4-Max, the former default, probably
# because it does not let the provider keep the prompts (docs/decisions/D64-default-model.md)
TOGETHER_AGENTS_MODEL = "deepseek-ai/DeepSeek-V4.1-Flash-1017"
TOGETHER_RESEARCH_MODEL = "thinkingmachines/Inkling-2-Small"
TOGETHER_IMAGE_MODEL = "deepseek-ai/DeepSeek-V4.1-Flash-1017"
TOGETHER_FALLBACK_MODEL = "deepseek-ai/DeepSeek-V4.1-Flash-1017"

# Roles of the chat-completion models. "agents": bilan, benchmark (and the default of a SPEC).
ROLE_AGENTS, ROLE_ORCHESTRATOR, ROLE_SYNTHESIS = "agents", "orchestrateur", "synthese"
ROLE_CHAT, ROLE_RESEARCH, ROLE_IMAGE, ROLE_FALLBACK = "chat", "recherche", "image", "repli"
# Speech roles, used by backend/voice/ (always on Together)
ROLE_SPEECH, ROLE_DICTATION = "voix", "dictee"
MODEL_ROLES: tuple[str, ...] = (ROLE_AGENTS, ROLE_ORCHESTRATOR, ROLE_SYNTHESIS, ROLE_CHAT, ROLE_RESEARCH,
                                ROLE_IMAGE, ROLE_FALLBACK, ROLE_SPEECH, ROLE_DICTATION)
# Roles a specialist SPEC may choose with its "role_modele" key
SPEC_MODEL_ROLES: tuple[str, ...] = (ROLE_AGENTS, ROLE_SYNTHESIS, ROLE_RESEARCH)
# Roles whose model is the "agents" one when nothing else is set
_INHERITS_AGENTS = frozenset({ROLE_ORCHESTRATOR, ROLE_SYNTHESIS, ROLE_CHAT})

MODEL_VARIABLES: dict[str, str] = {
    ROLE_AGENTS: "LLM_MODEL",
    ROLE_ORCHESTRATOR: "LLM_MODEL_ORCHESTRATEUR",
    ROLE_SYNTHESIS: "LLM_MODEL_SYNTHESE",
    ROLE_CHAT: "LLM_MODEL_CHAT",
    ROLE_RESEARCH: "LLM_MODEL_RECHERCHE",
    ROLE_IMAGE: "LLM_MODEL_IMAGE",
    ROLE_FALLBACK: "LLM_FALLBACK_MODEL",
    ROLE_SPEECH: "TTS_MODEL",
    ROLE_DICTATION: "STT_MODEL",
}
DEFAULT_MODELS: dict[str, dict[str, str]] = {
    PROVIDER_TOGETHER: {
        ROLE_AGENTS: TOGETHER_AGENTS_MODEL,
        ROLE_RESEARCH: TOGETHER_RESEARCH_MODEL,
        ROLE_IMAGE: TOGETHER_IMAGE_MODEL,
        ROLE_FALLBACK: TOGETHER_FALLBACK_MODEL,
        ROLE_SPEECH: "hexgrad/Kokoro-82M",
        ROLE_DICTATION: "openai/whisper-large-v3",
    },
    PROVIDER_GROQ: {
        ROLE_AGENTS: GROQ_DEFAULT_MODEL,
        ROLE_RESEARCH: GROQ_DEFAULT_MODEL,
        ROLE_IMAGE: GROQ_DEFAULT_MODEL,   # reads images (REV-02)
        ROLE_FALLBACK: "",       # no fallback on Groq
        ROLE_SPEECH: "",
        ROLE_DICTATION: "",
    },
}
DEFAULT_TTS_VOICE = "ff_siwis"
DEFAULT_STT_LANGUAGE = "fr"

# max_tokens per role. "final": the last call of an agent in final mode (only enregistrer_constats). On Together, as many as the
# other calls: with 2 048, the findings of the Interne agent were cut (docs/decisions/D65-last-answer-limit.md).
# Together: a model may spend max_tokens on its reasoning (seen with Qwen4 Max), so the Groq values would cut the findings.
# Groq: today's values (agents = providers.groq_provider.AGENT_MAX_TOKENS, final =
# agents.request_budget.FINAL_MAX_TOKENS, chat = agents.chat.CHAT_MAX_TOKENS, recherche = interne SPEC).
# On Groq the max_tokens of a SPEC (interne 1500, benchmark 1000) stay in force.
MAX_TOKENS_ROLES: tuple[str, ...] = (ROLE_AGENTS, ROLE_ORCHESTRATOR, ROLE_RESEARCH, ROLE_SYNTHESIS,
                                     ROLE_CHAT, "final")
DEFAULT_MAX_TOKENS: dict[str, dict[str, int]] = {
    PROVIDER_TOGETHER: {ROLE_AGENTS: 4096, ROLE_ORCHESTRATOR: 4096, ROLE_RESEARCH: 4096,
                        ROLE_SYNTHESIS: 4096, ROLE_CHAT: 2048, "final": 4096},
    PROVIDER_GROQ: {ROLE_AGENTS: 4096, ROLE_ORCHESTRATOR: 4096, ROLE_RESEARCH: 1500,
                    ROLE_SYNTHESIS: 4096, ROLE_CHAT: 1024, "final": 900},
}

# Together: forecast (prompt + max_tokens) that a request of a budgeted agent never exceeds.
# The context is 1 000 000 tokens; 32 000 keeps the guard against a runaway history while
# almost never cutting a normal analysis (cost and time to first token grow with the prompt).
DEFAULT_TOGETHER_REQUEST_TOKEN_LIMIT = 32000
# Together HTTP: retries of a failed call (agents; the chat uses agents.chat.CHAT_MAX_RETRIES)
DEFAULT_TOGETHER_MAX_RETRIES = 3
# Requests per minute to the provider account, all roles together (providers/rate_limiter.py). A choice of the team, not
# a limit published by Together, which only says that it may answer 429 in case of high demand.
DEFAULT_REQUESTS_PER_MINUTE = 60
DEFAULT_TOGETHER_CONNECT_TIMEOUT_S = 10.0
DEFAULT_TOGETHER_READ_TIMEOUT_S = 60.0     # between two fragments, and before the first one
DEFAULT_TOGETHER_TOTAL_TIMEOUT_S = 180.0   # whole streamed answer

# Groq provider built with an explicit client (kept for the scripts and the existing tests)
LLM_MODEL = os.getenv("LLM_MODEL", GROQ_DEFAULT_MODEL)
# Groq reasoning for agent calls: "none" (no reasoning tokens), "low", "default"...
# Empty value = parameter not sent (for a model that does not support it). Never sent to Together.
LLM_REASONING_EFFORT = os.getenv("LLM_REASONING_EFFORT", "none")


def _env(name: str) -> str:
    return (os.getenv(name) or "").strip()


def provider() -> str:
    """Active provider: ``LLM_PROVIDER`` (``together`` by default). ValueError if unknown."""
    value = _env("LLM_PROVIDER").lower() or DEFAULT_PROVIDER
    if value not in PROVIDERS:
        raise ValueError(f"LLM_PROVIDER inconnu : {value!r} (valeurs possibles : {', '.join(PROVIDERS)})")
    return value


def model_for(role: str, provider_name: str | None = None) -> str:
    """Model of ``role``: its variable, else the agents model (orchestrateur, synthese, chat),
    else the default of the provider. ``LLM_FALLBACK_MODEL`` set but empty disables the fallback."""
    if role not in MODEL_ROLES:
        raise ValueError(f"rôle de modèle inconnu : {role!r}")
    name = provider_name or provider()
    variable = MODEL_VARIABLES[role]
    if role == ROLE_FALLBACK and variable in os.environ:
        return _env(variable)
    value = _env(variable)
    if value:
        return value
    if role in _INHERITS_AGENTS:
        return model_for(ROLE_AGENTS, name)
    return DEFAULT_MODELS[name][role]


def tts_voice() -> str:
    return _env("TTS_VOICE") or DEFAULT_TTS_VOICE


def tts_fallback() -> tuple[str, str] | None:
    """``(model, voice)`` tried when the speech model fails (VOI-03). None by default: both variables are
    needed, because a voice belongs to its model."""
    model, voice = _env("TTS_FALLBACK_MODEL"), _env("TTS_FALLBACK_VOICE")
    return (model, voice) if model and voice else None


def stt_language() -> str:
    return _env("STT_LANGUAGE") or DEFAULT_STT_LANGUAGE


def voice_stub_enabled() -> bool:
    """CTR-04: ``VOICE_STUB=1`` (exactly) serves the fixed voice answers; any other value does not."""
    return _env("VOICE_STUB") == "1"


def _int_env(name: str, default: int) -> int:
    raw = _env(name)
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} doit être un entier positif (valeur actuelle : {raw!r})") from None
    if value <= 0:
        raise ValueError(f"{name} doit être un entier positif (valeur actuelle : {raw!r})")
    return value


def _float_env(name: str, default: float) -> float:
    raw = _env(name)
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"{name} doit être un nombre positif (valeur actuelle : {raw!r})") from None
    if value <= 0:
        raise ValueError(f"{name} doit être un nombre positif (valeur actuelle : {raw!r})")
    return value


def max_tokens_for(role: str, provider_name: str | None = None) -> int:
    """max_tokens of ``role``: ``LLM_MAX_TOKENS_<ROLE>``, else the default of the provider.

    A question about an image (REV-02) has the default of the chat."""
    if role not in (*MAX_TOKENS_ROLES, ROLE_IMAGE):
        raise ValueError(f"rôle sans max_tokens : {role!r}")
    default = DEFAULT_MAX_TOKENS[provider_name or provider()][ROLE_CHAT if role == ROLE_IMAGE else role]
    return _int_env(f"LLM_MAX_TOKENS_{role.upper()}", default)


def request_token_limit() -> int:
    """Together: ``TOGETHER_REQUEST_TOKEN_LIMIT`` (32 000 by default). Groq keeps
    ``agents.request_budget.REQUEST_TOKEN_LIMIT`` (7000, its tokens-per-minute limit)."""
    return _int_env("TOGETHER_REQUEST_TOKEN_LIMIT", DEFAULT_TOGETHER_REQUEST_TOKEN_LIMIT)


def together_max_retries() -> int:
    return _int_env("TOGETHER_MAX_RETRIES", DEFAULT_TOGETHER_MAX_RETRIES)


def requests_per_minute() -> int:
    return _int_env("LLM_REQUESTS_PER_MINUTE", DEFAULT_REQUESTS_PER_MINUTE)


def together_timeouts() -> tuple[float, float, float]:
    """``(connect, between fragments, total)`` in seconds."""
    return (_float_env("TOGETHER_CONNECT_TIMEOUT_S", DEFAULT_TOGETHER_CONNECT_TIMEOUT_S),
            _float_env("TOGETHER_READ_TIMEOUT_S", DEFAULT_TOGETHER_READ_TIMEOUT_S),
            _float_env("TOGETHER_TOTAL_TIMEOUT_S", DEFAULT_TOGETHER_TOTAL_TIMEOUT_S))


def required_api_key(provider_name: str | None = None) -> str:
    """Name of the only key the active provider needs."""
    return API_KEY_VARIABLES[provider_name or provider()]


def check_api_keys() -> None:
    """Load the repo ``.env`` and check the key of the active provider (and only that one)."""
    load_dotenv(REPO_ROOT / ".env")
    key = required_api_key()
    if not _env(key):
        raise ValueError(f"Clé API absente ou vide dans le fichier .env : {key}")


if __name__ == "__main__":
    check_api_keys()
    print(f"Fournisseur : {provider()} | clé {required_api_key()} présente")
