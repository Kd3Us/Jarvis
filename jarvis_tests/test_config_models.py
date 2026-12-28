"""JAR-02: provider choice, model roles, max_tokens per role and API keys (backend/config.py).

Read at call time from the environment; no network, no real key.
"""

import re
from pathlib import Path

import config
import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
ROLE_VARIABLES = [*config.MODEL_VARIABLES.values(), "TTS_VOICE", "STT_LANGUAGE",
                  *(f"LLM_MAX_TOKENS_{role.upper()}" for role in config.MAX_TOKENS_ROLES),
                  "TOGETHER_REQUEST_TOKEN_LIMIT", "TOGETHER_MAX_RETRIES", "TOGETHER_CONNECT_TIMEOUT_S",
                  "TOGETHER_READ_TIMEOUT_S", "TOGETHER_TOTAL_TIMEOUT_S"]


@pytest.fixture
def clean_env(monkeypatch):
    for name in ROLE_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


@pytest.fixture
def together(clean_env):
    clean_env.setenv("LLM_PROVIDER", "together")
    return clean_env


# --- provider ----------------------------------------------------------------------------------


@pytest.mark.unit
def test_together_is_the_default_provider(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert config.provider() == "together"


@pytest.mark.unit
@pytest.mark.parametrize("value", ["groq", "GROQ", " groq "])
def test_groq_is_still_possible(monkeypatch, value):
    monkeypatch.setenv("LLM_PROVIDER", value)
    assert config.provider() == "groq"


@pytest.mark.unit
def test_an_unknown_provider_is_refused_clearly(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(ValueError, match="LLM_PROVIDER"):
        config.provider()


# --- model roles -------------------------------------------------------------------------------


@pytest.mark.unit
def test_together_default_models(together):
    assert config.model_for("agents") == "deepseek-ai/DeepSeek-V4.1-Flash-1017"      # QUA-07 (D64)
    assert config.model_for("orchestrateur") == "deepseek-ai/DeepSeek-V4.1-Flash-1017"
    assert config.model_for("synthese") == "deepseek-ai/DeepSeek-V4.1-Flash-1017"
    assert config.model_for("chat") == "deepseek-ai/DeepSeek-V4.1-Flash-1017"
    assert config.model_for("recherche") == "thinkingmachines/Inkling-2-Small"
    assert config.model_for("image") == "deepseek-ai/DeepSeek-V4.1-Flash-1017"
    assert config.model_for("repli") == "deepseek-ai/DeepSeek-V4.1-Flash-1017"
    assert config.model_for("voix") == "hexgrad/Kokoro-82M"
    assert config.model_for("dictee") == "openai/whisper-large-v3"
    assert config.tts_voice() == "ff_siwis"
    assert config.stt_language() == "fr"


@pytest.mark.unit
def test_groq_default_models_have_no_fallback(clean_env):
    assert config.model_for("agents") == config.GROQ_DEFAULT_MODEL
    assert config.model_for("recherche") == config.GROQ_DEFAULT_MODEL
    assert config.model_for("repli") == ""


@pytest.mark.unit
def test_every_role_is_overridden_by_its_variable(together):
    for role, variable in config.MODEL_VARIABLES.items():
        together.setenv(variable, f"org/model-{role}")
        assert config.model_for(role) == f"org/model-{role}"


@pytest.mark.unit
def test_orchestrator_synthesis_and_chat_follow_llm_model(together):
    together.setenv("LLM_MODEL", "org/other")
    assert {config.model_for(r) for r in ("orchestrateur", "synthese", "chat")} == {"org/other"}
    assert config.model_for("recherche") == "thinkingmachines/Inkling-2-Small"


@pytest.mark.unit
def test_the_environment_is_read_at_call_time(together):
    assert config.model_for("recherche") == "thinkingmachines/Inkling-2-Small"
    together.setenv("LLM_MODEL_RECHERCHE", "org/late")
    assert config.model_for("recherche") == "org/late"


@pytest.mark.unit
def test_an_empty_fallback_variable_disables_the_fallback(together):
    together.setenv("LLM_FALLBACK_MODEL", "")
    assert config.model_for("repli") == ""


@pytest.mark.unit
def test_an_unknown_role_is_refused(together):
    with pytest.raises(ValueError, match="rôle"):
        config.model_for("cuisine")


# --- max_tokens per role -----------------------------------------------------------------------


@pytest.mark.unit
def test_together_default_max_tokens(together):
    assert {role: config.max_tokens_for(role) for role in config.MAX_TOKENS_ROLES} == {
        "agents": 4096, "orchestrateur": 4096, "recherche": 4096, "synthese": 4096, "chat": 2048, "image": 2048,
        "final": 2048,
    }


@pytest.mark.unit
def test_groq_max_tokens_are_today_values(clean_env):
    from agents.chat import CHAT_MAX_TOKENS
    from agents.request_budget import FINAL_MAX_TOKENS
    from agents.specialists.interne import INTERNE_MAX_TOKENS
    from providers.groq_provider import AGENT_MAX_TOKENS

    assert config.max_tokens_for("agents") == AGENT_MAX_TOKENS
    assert config.max_tokens_for("orchestrateur") == AGENT_MAX_TOKENS
    assert config.max_tokens_for("final") == FINAL_MAX_TOKENS
    assert config.max_tokens_for("chat") == CHAT_MAX_TOKENS
    assert config.max_tokens_for("recherche") == INTERNE_MAX_TOKENS


@pytest.mark.unit
def test_max_tokens_are_overridden_by_their_variable(together):
    together.setenv("LLM_MAX_TOKENS_FINAL", "3000")
    assert config.max_tokens_for("final") == 3000


@pytest.mark.unit
@pytest.mark.parametrize("value", ["beaucoup", "0", "-5"])
def test_an_invalid_max_tokens_is_refused_clearly(together, value):
    together.setenv("LLM_MAX_TOKENS_CHAT", value)
    with pytest.raises(ValueError, match="LLM_MAX_TOKENS_CHAT"):
        config.max_tokens_for("chat")


@pytest.mark.unit
def test_together_request_limit_and_http_settings(together):
    assert config.request_token_limit() == 32000
    assert config.together_max_retries() == 3
    assert config.together_timeouts() == (10.0, 60.0, 180.0)
    together.setenv("TOGETHER_REQUEST_TOKEN_LIMIT", "16000")
    assert config.request_token_limit() == 16000


# --- keys ---------------------------------------------------------------------------------------


@pytest.mark.unit
def test_only_the_key_of_the_active_provider_is_required(monkeypatch):
    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setenv("LLM_PROVIDER", "together")
    monkeypatch.delenv("GROQ_KEY", raising=False)
    monkeypatch.setenv("TOGETHER_API_KEY", "test-key-not-real")
    config.check_api_keys()   # no GROQ_KEY needed
    monkeypatch.delenv("TOGETHER_API_KEY")
    with pytest.raises(ValueError, match="TOGETHER_API_KEY"):
        config.check_api_keys()


@pytest.mark.unit
def test_groq_needs_only_groq_key(monkeypatch):
    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setenv("GROQ_KEY", "test-key-not-real")
    config.check_api_keys()   # LLM_PROVIDER=groq (conftest), no TOGETHER_API_KEY
    assert config.required_api_key() == "GROQ_KEY"


# --- no model name outside config ----------------------------------------------------------------


@pytest.mark.unit
def test_no_together_model_id_is_hard_coded_outside_config():
    ids = [config.TOGETHER_AGENTS_MODEL, config.TOGETHER_RESEARCH_MODEL, config.TOGETHER_IMAGE_MODEL,
           "hexgrad/Kokoro-82M", "openai/whisper-large-v3"]
    pattern = re.compile("|".join(re.escape(i) for i in ids))
    skipped = {"config.py", "try_together.py"}   # try_together.py: JAR-02 measuring script
    offenders = [str(p.relative_to(BACKEND)) for p in BACKEND.rglob("*.py")
                 if p.name not in skipped and pattern.search(p.read_text(encoding="utf-8"))]
    assert offenders == []
