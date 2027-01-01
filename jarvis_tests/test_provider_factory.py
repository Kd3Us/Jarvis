"""JAR-02: provider of a role (backend/providers/factory.py). No network, no real key."""

import config
import pytest
from providers import factory, groq_provider
from providers.together_provider import TogetherLLMProvider


@pytest.fixture
def together(monkeypatch):
    for variable in [*config.MODEL_VARIABLES.values(), "TOGETHER_REQUEST_TOKEN_LIMIT", "TOGETHER_MAX_RETRIES",
                     *(f"LLM_MAX_TOKENS_{r.upper()}" for r in config.MAX_TOKENS_ROLES)]:
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "together")
    monkeypatch.setenv("TOGETHER_API_KEY", "test-key-not-real")
    monkeypatch.delenv("GROQ_KEY", raising=False)
    return monkeypatch


@pytest.mark.unit
def test_together_role_provider_takes_its_settings_from_config(together):
    llm = factory.build_llm("recherche")
    assert isinstance(llm, TogetherLLMProvider)
    assert llm.model == "thinkingmachines/Inkling-2-Small"
    assert llm.role == "recherche"
    assert llm.params.max_tokens == 4096
    assert llm.final_max_tokens == 4096
    assert llm.request_token_limit == 32000
    assert llm.fallback_model == "deepseek-ai/DeepSeek-V4.1-Flash-1017"
    assert llm.max_retries == 3
    assert llm.overrides_spec_max_tokens is True


@pytest.mark.unit
@pytest.mark.parametrize("role", ["agents", "orchestrateur", "synthese", "chat"])
def test_a_model_is_never_its_own_fallback(together, role):
    """QUA-07: the default model is also the fallback one. When it fails, the research model answers, not nobody."""
    llm = factory.build_llm(role)
    assert (llm.model, llm.fallback_model) == ("deepseek-ai/DeepSeek-V4.1-Flash-1017", "thinkingmachines/Inkling-2-Small")
    together.setenv("LLM_MODEL_RECHERCHE", "org/research")
    assert factory.build_llm(role).fallback_model == "org/research"
    together.setenv("LLM_FALLBACK_MODEL", "org/other")
    assert factory.build_llm(role).fallback_model == "org/other"
    together.setenv("LLM_FALLBACK_MODEL", "")
    assert factory.build_llm(role).fallback_model == ""      # disabled: stays disabled


@pytest.mark.unit
def test_together_chat_provider_has_its_own_retries_and_max_tokens(together):
    llm = factory.build_llm("chat", max_retries=2)
    assert llm.max_retries == 2
    assert llm.params.max_tokens == 2048


@pytest.mark.unit
def test_together_needs_only_its_key(together):
    factory.build_llm("agents")   # no GROQ_KEY
    together.delenv("TOGETHER_API_KEY")
    with pytest.raises(ValueError, match="TOGETHER_API_KEY"):
        factory.build_llm("agents")


@pytest.mark.unit
def test_groq_role_provider_keeps_today_settings(monkeypatch):
    calls = []

    class FakeClient:
        def with_options(self, **options):
            calls.append(options)
            return self

    for role in config.MAX_TOKENS_ROLES:      # a .env may set them for Together
        monkeypatch.delenv(f"LLM_MAX_TOKENS_{role.upper()}", raising=False)
    monkeypatch.setattr(groq_provider, "build_groq_client", lambda api_key=None: FakeClient())
    llm = factory.build_llm("orchestrateur")
    assert isinstance(llm, groq_provider.GroqLLMProvider)
    assert llm.model == config.model_for("orchestrateur")
    assert llm.params.max_tokens == groq_provider.AGENT_MAX_TOKENS
    assert llm.final_max_tokens == 900
    assert not hasattr(llm, "request_token_limit")
    assert getattr(llm, "overrides_spec_max_tokens", False) is False
    factory.build_llm("chat", max_retries=2)
    assert calls == [{"max_retries": 2}]


@pytest.mark.unit
def test_role_providers_are_built_once_per_role():
    built = []
    roles = factory.RoleLLMs(lambda role: built.append(role) or object())
    assert roles("recherche") is roles("recherche")
    roles("agents")
    assert built == ["recherche", "agents"]
