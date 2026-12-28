"""JAR-02: one model per role (role_modele, llm_for_role, ProgressLLM.wrap, API session, chat)."""

import api
import api_session
import pytest
from agents import chat
from agents.agent import RunState
from agents.orchestrator import (
    MODEL_ROLE_KEY,
    AgentTool,
    model_role,
    run_analysis,
    validate_spec,
)
from agents.specialists import benchmark, bilan, interne, synthese
from analysis_view import ProgressLLM
from fakes import FakeLLMProvider
from providers.base import LLMResponse, ToolCall, Usage
from providers.together_provider import TogetherLLMProvider
from services.params import GenerationParams
from test_agents_orchestrator import FINAL_ANSWER


def tool_call(name, call_id="c1", **arguments):
    return LLMResponse(tool_calls=[ToolCall(call_id, name, arguments)], usage=Usage(10, 5), finish_reason="tool_calls")


def text(answer):
    return LLMResponse(text=answer, usage=Usage(10, 5), finish_reason="stop")


def spec(name, role=None):
    declared = {"name": name, "description": f"agent {name}", "system_prompt": f"prompt {name}", "tools": []}
    if role:
        declared[MODEL_ROLE_KEY] = role
    return declared


# --- SPEC -------------------------------------------------------------------------------------


@pytest.mark.unit
def test_the_specialists_declare_their_model_role():
    assert model_role(interne.SPEC) == "recherche"
    assert model_role(synthese.SPEC) == "synthese"
    assert model_role(bilan.SPEC) == "agents"
    assert model_role(benchmark.SPEC) == "agents"


@pytest.mark.unit
def test_an_unknown_model_role_is_refused():
    validate_spec(spec("ok", "recherche"))
    with pytest.raises(ValueError, match=MODEL_ROLE_KEY):
        validate_spec(spec("ko", "cuisine"))
    with pytest.raises(ValueError, match=MODEL_ROLE_KEY):
        validate_spec(spec("ko", "chat"))   # the chat role is not a specialist role


# --- routing ----------------------------------------------------------------------------------


@pytest.mark.integration
def test_each_agent_runs_on_the_provider_of_its_role():
    providers = {
        "orchestrateur": FakeLLMProvider([tool_call("agent_chercheur", mission="m"),
                                          tool_call("agent_redacteur", call_id="c2", mission="m"),
                                          text(FINAL_ANSWER)]),
        "recherche": FakeLLMProvider([text("Rien trouvé.")]),
        "agents": FakeLLMProvider([text("Rien à dire.")]),
    }
    asked = []

    def llm_for_role(role):
        asked.append(role)
        return providers[role]

    unused = FakeLLMProvider([text("jamais")])
    # QUA-02: silent test specialists (constats_minimum 0) and three sections: no retry nor rewrite
    result = run_analysis("Analyse", unused, specialists=[{**spec("chercheur", "recherche"), "constats_minimum": 0},
                                                          {**spec("redacteur"), "constats_minimum": 0}],
                          llm_for_role=llm_for_role)
    assert result.answer.startswith(FINAL_ANSWER)
    assert unused.calls == []
    assert len(providers["recherche"].calls) == 1
    assert providers["recherche"].calls[0]["messages"][0]["content"] == "prompt chercheur"
    assert providers["agents"].calls[0]["messages"][0]["content"] == "prompt redacteur"
    assert sorted(set(asked)) == ["agents", "orchestrateur", "recherche"]


@pytest.mark.integration
def test_without_llm_for_role_every_agent_uses_the_same_provider():
    llm = FakeLLMProvider([tool_call("agent_chercheur", mission="m"), text("Rien."), text(FINAL_ANSWER)])
    # QUA-02: silence is complete for this specialist, three sections: no retry nor rewrite
    run_analysis("Analyse", llm, specialists=[{**spec("chercheur", "recherche"), "constats_minimum": 0}])
    assert len(llm.calls) == 3


@pytest.mark.unit
def test_agent_tool_picks_its_provider_by_role():
    research = FakeLLMProvider()
    tool = AgentTool(spec("chercheur", "recherche"), FakeLLMProvider(), RunState(),
                     llm_for_role={"recherche": research}.get)
    assert tool.llm is research


# --- progress across roles -----------------------------------------------------------------------


@pytest.mark.unit
def test_wrapped_role_providers_share_one_numbering_and_expose_their_settings():
    seen = []
    first = FakeLLMProvider([text("a")])
    second = FakeLLMProvider([text("b")])
    second.params = GenerationParams.from_request({"max_tokens": 4096})
    second.final_max_tokens = 2048
    progress = ProgressLLM(first, lambda agent, n: seen.append(n), specialists=[])
    wrapped = progress.wrap(second)
    progress.complete([{"role": "user", "content": "x"}])
    wrapped.complete([{"role": "user", "content": "y"}])
    assert seen == [1, 2]
    assert progress.calls == wrapped.calls == 2
    assert wrapped.final_max_tokens == 2048
    assert wrapped.params.max_tokens == 4096
    assert not hasattr(progress, "request_token_limit")


# --- API session ------------------------------------------------------------------------------


@pytest.mark.integration
def test_the_api_session_passes_the_role_providers_to_the_analysis(monkeypatch):
    seen = {}

    def fake_run_analysis(request, llm, documents=None, llm_for_role=None):
        seen["llm"], seen["llm_for_role"] = llm, llm_for_role
        return api_session.AnalysisResult(answer="ok")

    research = FakeLLMProvider()
    monkeypatch.setattr(api_session, "run_analysis", fake_run_analysis)
    session = api_session.AnalysisSession(lambda: FakeLLMProvider(), None, lambda: {"recherche": research}.get)
    llm = session.get_llm()
    session._run("bilan.pdf", b"", llm)
    assert isinstance(seen["llm"], ProgressLLM)
    wrapped = seen["llm_for_role"]("recherche")
    assert isinstance(wrapped, ProgressLLM) and wrapped.llm is research


@pytest.mark.unit
def test_the_api_uses_model_roles_only_with_the_real_providers():
    assert api.create_app().state.session._role_llms_factory is not None
    assert api.create_app(llm_factory=lambda: FakeLLMProvider()).state.session._role_llms_factory is None


# --- chat ----------------------------------------------------------------------------------------


@pytest.mark.unit
def test_the_together_chat_provider_has_two_retries_and_its_max_tokens(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "together")
    monkeypatch.setenv("TOGETHER_API_KEY", "test-key-not-real")
    for variable in ("LLM_MODEL", "LLM_MODEL_CHAT", "LLM_MAX_TOKENS_CHAT"):
        monkeypatch.delenv(variable, raising=False)
    llm = chat.build_chat_llm()
    assert isinstance(llm, TogetherLLMProvider)
    assert (llm.role, llm.model, llm.max_retries) == ("chat", "deepseek-ai/DeepSeek-V4.1-Flash-1017", chat.CHAT_MAX_RETRIES)
    params = chat.chat_params(llm)
    assert params.max_tokens == 2048
    assert params.temperature == chat.CHAT_TEMPERATURE


@pytest.mark.unit
def test_chat_params_are_unchanged_for_groq_and_fakes():
    assert chat.chat_params(FakeLLMProvider()) == chat.CHAT_PARAMS
