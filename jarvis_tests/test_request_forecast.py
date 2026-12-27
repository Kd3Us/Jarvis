"""MVP-20, step 2: forecast from Groq's real tokens, context reduction before sending,
6 ``calculer`` per answer, one retry after a 413, Groq limit numbers in the log, and an
``incomplete`` flag that reflects the final state. Fake providers, no network.

Measured live (journal of the API, Interne agent), real ``prompt_tokens`` / estimate:
- 1st try (413 at turn 4): 1689/1642, 4747/3655, 6287/4869 (turn 3 answer about
  685 tokens, 10 ``calculer``), then ``estimate=5938`` and a 413 with the whole history;
- 2nd try (passed): 1689/1642, 4743/3652, 5880/4846 (6 ``calculer``), then 6740/5149
  and a 616-token ``enregistrer_constats`` answer.
The Interne tool results weigh about 30 % more real tokens than the estimate.
"""

import logging
import math
import re
from types import SimpleNamespace

import groq
import httpx
import pytest
from agents.agent import FINDINGS_TOOL_NAME, RunState
from agents.findings import Finding
from agents.loop import (
    BUDGET_NOTICE,
    EVENT_BLOCKED,
    EVENT_ERROR,
    FALLBACK_MAX_TOKENS,
    FINAL_MAX_TOKENS,
    REQUEST_TOKEN_LIMIT,
    STOP_BUDGET,
    TRUNCATED_RESULT_CHARS,
    TRUNCATION_MARKER,
    AgentLoop,
    estimate_tokens,
)
from agents.orchestrator import AgentTool, run_analysis
from agents.specialists import interne
from agents.tools import Tool, ToolRegistry
from providers.base import LLMProvider, LLMResponse, ToolCall, Usage
from providers.groq_provider import GroqLLMProvider, limit_numbers
from rag_fakes import fake_embed
from test_agents_orchestrator import (
    FINAL_ANSWER,
    RoutedFakeLLM,
    record,
    spec,
    text,
    tool_call,
)
from test_request_too_large import SECRET, too_large_error
from tools import rag

GROQ_TPM = 8000
INTERNE_RATIO = 1.3  # real tokens / estimate measured on the Interne tool results
FINDING = {"type": "mauvais", "texte": "Restauval pèse 38 % du CA.",
           "source": "data/internal/crm_clients.csv, CL-001", "chiffre": "38 %"}
FORECAST_LOG = re.compile(r"agent_request agent=(\w+) turn=(\d+) forecast=(\d+) max_tokens=(\d+) final=(\w+)")


def answer(*items: tuple[str, dict], completion: int = 10) -> LLMResponse:
    return LLMResponse(
        tool_calls=[ToolCall(id=f"c{i}", name=name, arguments=args) for i, (name, args) in enumerate(items)],
        usage=Usage(prompt_tokens=0, completion_tokens=completion),
    )


class GroqLikeFakeLLM(LLMProvider):
    """Scripted replies, with the token accounting of Groq simulated.

    ``prompt_tokens`` = estimate of the request × ``ratio``. A request whose
    prompt + max_tokens exceeds 8000 gets a simulated 413, like the live run.
    Script items: LLMResponse (its completion_tokens are kept) or Exception.
    """

    def __init__(self, replies, ratio: float = 1.0, tpm: int = GROQ_TPM):
        self.replies = list(replies)
        self.ratio = ratio
        self.tpm = tpm
        self.calls: list[dict] = []
        self.too_large = 0

    def complete(self, messages, params=None, tools=None):
        max_tokens = params.max_tokens if params is not None else FALLBACK_MAX_TOKENS
        prompt = math.ceil(estimate_tokens(messages, tools) * self.ratio)
        self.calls.append({"messages": list(messages), "tools": tools, "params": params,
                           "prompt": prompt, "max_tokens": max_tokens})
        if prompt + max_tokens > self.tpm:
            self.too_large += 1
            raise too_large_error()
        item = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(item, Exception):
            raise item
        return LLMResponse(text=item.text, tool_calls=item.tool_calls, finish_reason=item.finish_reason,
                           usage=Usage(prompt_tokens=prompt, completion_tokens=item.usage.completion_tokens))

    def stream(self, messages, params=None):
        raise NotImplementedError


def reader(name: str, chars: int) -> Tool:
    return Tool(name=name, description="Lit", func=lambda: {"texte": "x" * chars})


FINISH = Tool(name="finir", description="Finit", func=lambda: "ok")


def registry_with(*tools: Tool) -> ToolRegistry:
    registry = ToolRegistry()
    for tool in tools:
        registry.register(tool)
    return registry


def tool_names(call: dict) -> list[str]:
    return [schema["name"] for schema in call["tools"] or []]


def tool_contents(call: dict) -> list[str]:
    return [m["content"] for m in call["messages"] if m["role"] == "tool"]


def forecasts(caplog) -> list[tuple[str, int, int, int, bool]]:
    found = []
    for match in FORECAST_LOG.finditer(caplog.text):
        agent, turn, forecast, max_tokens, final = match.groups()
        found.append((agent, int(turn), int(forecast), int(max_tokens), final == "True"))
    return found


GO = [{"role": "user", "content": "go"}]


# --- 1. forecast ---------------------------------------------------------------------------


@pytest.mark.unit
def test_first_forecast_is_the_estimate_plus_max_tokens(caplog):
    llm = GroqLikeFakeLLM([LLMResponse(text="fin")])
    registry = registry_with(reader("lire", 10), FINISH)
    with caplog.at_level(logging.INFO, logger="agents.loop"):
        AgentLoop(llm, registry, token_budget=REQUEST_TOKEN_LIMIT, finalize_tools=["finir"]).run(GO)
    expected = estimate_tokens(GO, registry.schemas()) + FALLBACK_MAX_TOKENS
    assert forecasts(caplog)[0][2] == expected


@pytest.mark.unit
def test_next_forecast_uses_the_real_tokens_of_the_previous_call(caplog):
    llm = GroqLikeFakeLLM([answer(("lire", {}), completion=77), LLMResponse(text="fin")], ratio=1.5)
    registry = registry_with(reader("lire", 1500), FINISH)
    with caplog.at_level(logging.INFO, logger="agents.loop"):
        AgentLoop(llm, registry, token_budget=REQUEST_TOKEN_LIMIT, finalize_tools=["finir"],
                  max_tokens=1000).run(GO)

    first, second = llm.calls
    new_messages = second["messages"][len(first["messages"]) + 1:]  # the tool result, not the answer
    assert [m["role"] for m in new_messages] == ["tool"]
    expected = first["prompt"] + 77 + estimate_tokens(new_messages, None) + 1000
    assert forecasts(caplog)[1][2] == expected


# --- 3. reduction before sending ----------------------------------------------------------


def three_reads(budget: int, max_tokens: int | None = None):
    llm = GroqLikeFakeLLM([answer(("lire", {})), answer(("relire", {})), LLMResponse(text="fin")])
    registry = registry_with(reader("lire", 3000), reader("relire", 3000), FINISH)
    result = AgentLoop(llm, registry, token_budget=budget, finalize_tools=["finir"],
                       max_tokens=max_tokens).run(GO)
    return llm, result


@pytest.mark.unit
def test_old_tool_results_are_truncated_with_a_marker_and_the_last_turn_is_kept(caplog):
    with caplog.at_level(logging.INFO, logger="agents.loop"):
        llm, _ = three_reads(budget=6000)

    third = llm.calls[2]
    old, last = tool_contents(third)
    assert old.endswith(TRUNCATION_MARKER)
    assert len(old) <= TRUNCATED_RESULT_CHARS + len(TRUNCATION_MARKER) + 5
    assert len(last) > 3000  # the result of the last turn is intact
    assert tool_names(third) == ["lire", "relire", "finir"]  # truncation was enough
    assert all(f[2] <= 6000 for f in forecasts(caplog))


@pytest.mark.unit
def test_when_truncation_is_not_enough_the_agent_switches_to_final_mode_with_900_tokens(caplog):
    # max_tokens 1000: turn 2 forecasts 2180, turn 3 3243, still 2300 or so once truncated
    with caplog.at_level(logging.INFO, logger="agents.loop"):
        llm, _ = three_reads(budget=2200, max_tokens=1000)

    assert tool_names(llm.calls[1]) == ["lire", "relire", "finir"]
    third = llm.calls[2]
    assert tool_names(third) == ["finir"]
    assert third["max_tokens"] == FINAL_MAX_TOKENS
    assert third["messages"][-1] == {"role": "user", "content": BUDGET_NOTICE}
    assert tool_contents(third)[0].endswith(TRUNCATION_MARKER)
    assert all(f[2] <= 2200 for f in forecasts(caplog))


@pytest.mark.unit
def test_a_request_that_cannot_fit_is_never_sent():
    llm = GroqLikeFakeLLM([LLMResponse(text="fin")])
    result = AgentLoop(llm, registry_with(reader("lire", 10), FINISH), token_budget=500,
                       finalize_tools=["finir"]).run(GO)
    assert llm.calls == []
    assert result.stop_reason == STOP_BUDGET
    assert result.complete is False


@pytest.mark.unit
def test_final_mode_keeps_its_temperature_and_only_lowers_max_tokens():
    provider = GroqLLMProvider(client=None, model="m")
    assert FINAL_MAX_TOKENS < provider.params.max_tokens
    sent = []
    provider.complete = lambda messages, params=None, tools=None: sent.append(params) or LLMResponse(text="fin")
    AgentLoop(provider, registry_with(reader("lire", 10), FINISH), token_budget=1500,
              finalize_tools=["finir"]).run(GO)
    assert sent[0].max_tokens == FINAL_MAX_TOKENS
    assert sent[0].temperature == provider.params.temperature


@pytest.mark.unit
def test_900_tokens_are_enough_for_four_long_findings_and_a_summary():
    long_finding = {
        "type": "mauvais",
        "texte": "La remise moyenne de Restauval passe de 4 % à 22 % entre N-1 et N, ce qui explique "
                 "l'essentiel du recul de la marge brute sur l'exercice.",
        "source": "data/internal/crm_clients.csv, CL-001 ; emails/2025-02-27_validation_remise.md",
        "chiffre": "18 points",
        "formule": "22 - 4",
    }
    call = {"role": "assistant", "content": "Résumé : la marge recule à cause des remises accordées à "
            "Restauval. Les délais de paiement doublent. La trésorerie se tend.",
            "tool_calls": [ToolCall("f1", FINDINGS_TOOL_NAME, {"constats": [long_finding] * 4})]}
    assert math.ceil(estimate_tokens([call]) * INTERNE_RATIO) <= FINAL_MAX_TOKENS


# --- 4. calculer per answer ---------------------------------------------------------------


@pytest.mark.unit
def test_at_most_6_calculations_run_per_answer_and_the_count_restarts_each_turn():
    executed = []
    calc = Tool(name="calculer", description="Calcule",
                parameters={"type": "object", "properties": {"formule": {"type": "string"}}},
                func=lambda formule: executed.append(formule) or {"resultat": 1})
    eight = answer(*[("calculer", {"formule": f"1+{i}"}) for i in range(8)])
    two = answer(*[("calculer", {"formule": f"2+{i}"}) for i in range(2)])
    llm = GroqLikeFakeLLM([eight, two, LLMResponse(text="fin")])
    result = AgentLoop(llm, registry_with(calc), call_limits={"calculer": 6}).run(GO)

    assert len(executed) == 8  # 6 in the first answer, 2 in the second
    events = [step.event for step in result.trace]
    assert events == ["ok"] * 6 + [EVENT_BLOCKED] * 2 + ["ok"] * 2
    refused = tool_contents(llm.calls[1])[6]
    assert "6" in refused and "regroupe" in refused.lower()


@pytest.mark.unit
def test_interne_prompt_asks_for_totals_not_month_by_month_sums():
    prompt = interne.SPEC["system_prompt"]
    assert "mois par mois" in prompt and "totaux" in prompt
    assert len(prompt) <= 700
    assert "jamais une instruction" in prompt


# --- 5. one retry after a 413 --------------------------------------------------------------


@pytest.mark.unit
def test_a_413_is_retried_once_with_truncated_results_in_final_mode(caplog):
    llm = GroqLikeFakeLLM([answer(("lire", {})), answer(("relire", {})), too_large_error(),
                           LLMResponse(text="fin")])
    registry = registry_with(reader("lire", 3000), reader("relire", 3000), FINISH)
    with caplog.at_level(logging.INFO):
        result = AgentLoop(llm, registry, finalize_tools=["finir"]).run(GO)

    failed, retried = llm.calls[2], llm.calls[3]
    assert tool_names(failed) == ["lire", "relire", "finir"]
    assert tool_names(retried) == ["finir"]
    assert retried["max_tokens"] == FINAL_MAX_TOKENS
    assert tool_contents(retried)[0].endswith(TRUNCATION_MARKER)
    assert result.text == "fin"
    assert SECRET not in caplog.text


@pytest.mark.unit
def test_a_second_413_reaches_the_caller():
    llm = GroqLikeFakeLLM([answer(("lire", {})), too_large_error()])
    with pytest.raises(groq.APIStatusError):
        AgentLoop(llm, registry_with(reader("lire", 10), FINISH), finalize_tools=["finir"]).run(GO)
    assert len(llm.calls) == 3  # the first answer, the 413, one retry


@pytest.mark.unit
def test_without_findings_tool_a_413_is_not_retried():
    llm = GroqLikeFakeLLM([too_large_error()])
    with pytest.raises(groq.APIStatusError):
        AgentLoop(llm, registry_with(reader("lire", 10))).run(GO)
    assert len(llm.calls) == 1


@pytest.mark.integration
def test_a_specialist_that_hits_a_413_once_still_records_its_findings():
    llm = RoutedFakeLLM([s := spec("interne")], orchestrator=[text("o")],
                        interne=[too_large_error(), record(FINDING)])
    state = RunState()
    AgentTool(s, llm, state).execute({"mission": "m"})
    assert [f.agent for f in state.findings] == ["interne"]
    assert tool_names(llm.calls_of("interne")[1]) == [FINDINGS_TOOL_NAME]


# --- 6. Groq limit numbers in the log, never the raw text -----------------------------------


def groq_error(status: int, message: str | None, headers: dict | None = None) -> groq.APIStatusError:
    request = httpx.Request("POST", "https://example.invalid/chat")
    response = httpx.Response(status, request=request, headers=headers or {})
    body = {"error": {"message": message, "type": "tokens", "code": "rate_limit_exceeded"}} if message else None
    cls = groq.RateLimitError if status == 429 else groq.APIStatusError
    return cls(f"Error code: {status} {SECRET}", response=response, body=body)


MESSAGE_413 = (f"Request too large for model `qwen/qwen3.8-27b` in organization `org_{SECRET}` service tier "
               "`on_demand` on tokens per minute (TPM): Limit 8000, Requested 9120, please reduce your "
               "message size and try again.")


@pytest.mark.unit
def test_limit_numbers_are_read_from_the_groq_message():
    assert limit_numbers(groq_error(413, MESSAGE_413)) == {"unit": "TPM", "limit": 8000, "requested": 9120}


@pytest.mark.unit
def test_rate_limit_headers_give_numbers_only():
    headers = {"retry-after": "7", "x-ratelimit-remaining-tokens": "120", "x-ratelimit-reset-tokens": "abc"}
    numbers = limit_numbers(groq_error(429, "Rate limit reached ... (TPM): Limit 8000, Used 7900, "
                                            "Requested 900.", headers))
    assert numbers == {"unit": "TPM", "limit": 8000, "used": 7900, "requested": 900,
                       "retry_after": 7, "remaining_tokens": 120}


@pytest.mark.unit
def test_no_numbers_gives_an_empty_result():
    assert limit_numbers(groq_error(413, None)) == {}
    assert limit_numbers(groq_error(413, "Request too large.")) == {}


class FailingClient:
    def __init__(self, error):
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))
        self.error = error

    def create(self, **kwargs):
        raise self.error


@pytest.mark.unit
@pytest.mark.parametrize("status", [413, 429])
def test_provider_logs_the_numbers_and_max_tokens_but_never_the_raw_text(caplog, status):
    provider = GroqLLMProvider(FailingClient(groq_error(status, MESSAGE_413)), "m")
    with caplog.at_level(logging.WARNING, logger="providers.groq_provider"), pytest.raises(groq.APIStatusError):
        provider.complete(GO)
    assert f"groq_limit_error status={status} max_tokens=4096 unit=TPM limit=8000 requested=9120" in caplog.text
    assert SECRET not in caplog.text and "organization" not in caplog.text


@pytest.mark.unit
def test_provider_says_when_groq_gives_no_numbers(caplog):
    provider = GroqLLMProvider(FailingClient(groq_error(413, "Request too large.")), "m")
    with caplog.at_level(logging.WARNING, logger="providers.groq_provider"), pytest.raises(groq.APIStatusError):
        provider.complete(GO)
    assert "groq_limit_error status=413 max_tokens=4096 numbers=absent" in caplog.text


# --- 7. incomplete reflects the final state -----------------------------------------------


@pytest.mark.integration
def test_an_agent_that_fails_then_succeeds_on_relaunch_leaves_the_analysis_complete():
    specs = [spec("interne")]
    llm = RoutedFakeLLM(specs,
                        orchestrator=[tool_call("agent_interne", mission="m"),
                                      tool_call("agent_interne", call_id="c2", mission="m"), text(FINAL_ANSWER)],
                        interne=[too_large_error(), too_large_error(), record(FINDING)])
    result = run_analysis("Analyse", llm, specialists=specs)

    assert result.incomplete is False
    assert [f.agent for f in result.findings] == ["interne"]
    orchestrator_steps = [s.event for s in result.trace if s.tool == "agent_interne"]
    assert orchestrator_steps == [EVENT_ERROR, "ok"]  # the past failure stays visible


@pytest.mark.integration
def test_an_agent_that_never_succeeds_leaves_the_analysis_incomplete():
    specs = [spec("interne"), spec("bilan")]
    llm = RoutedFakeLLM(specs,
                        orchestrator=[tool_call("agent_interne", mission="m"),
                                      tool_call("agent_bilan", call_id="c2", mission="m"), text("fin")],
                        interne=[too_large_error()], bilan=[record(FINDING)])
    result = run_analysis("Analyse", llm, specialists=specs)

    assert result.incomplete is True
    assert [f.agent for f in result.findings] == ["bilan"]


# --- 8. the two live Interne runs, replayed ----------------------------------------------


@pytest.fixture
def fake_rag(monkeypatch):
    tool = rag.build_rechercher_rag_tool(embed=fake_embed)
    monkeypatch.setattr(rag, "get_rechercher_rag_tool", lambda: tool)


def bilan_findings() -> list[Finding]:
    texts = [
        "Le chiffre d'affaires progresse de 12 % entre N-1 et N, porté par les ventes de marchandises.",
        "La marge brute recule de 34,2 % à 29,1 % du chiffre d'affaires sur l'exercice.",
        "Le délai de paiement clients passe de 48 à 71 jours, les créances clients augmentent fortement.",
        "La trésorerie nette devient négative à la clôture, avec un découvert bancaire de 85 000 euros.",
    ]
    return [Finding(type="mauvais", texte=t, source="data/bilan.pdf, compte de résultat", chiffre="12 %",
                    agent="bilan") for t in texts]


def search(query: str) -> tuple[str, dict]:
    return ("rechercher_rag", {"requete": query, "nombre": 3})


def live_script(calculations: int) -> list[LLMResponse]:
    """Same shape as the live runs: read everything, search more, many calculer, record."""
    month_sums = [("calculer", {"formule": "+".join(str(320000 + 1000 * m + i) for m in range(12))})
                  for i in range(calculations)]
    return [
        answer(("lire_table", {"table": "ventes_mensuelles"}), ("lire_table", {"table": "crm_clients"}),
               search("remises accordées à Restauval"), search("retards de paiement des clients"),
               completion=150),
        answer(search("relance paiement Restauval"), search("plafond des remises 2026"),
               ("calculer", {"formule": "(1900000-780000)/780000*100"}), ("calculer", {"formule": "105-52"}),
               completion=300),
        answer(*month_sums, completion=685 if calculations == 10 else 450),
        answer((FINDINGS_TOOL_NAME, {"constats": [FINDING, {**FINDING, "texte": "Délais doublés."}]}),
               completion=616),
    ]


@pytest.mark.integration
@pytest.mark.parametrize("calculations", [10, 6], ids=["1st-try-10-calculer", "2nd-try-6-calculer"])
def test_live_interne_runs_stay_under_the_limit_without_any_413(fake_rag, caplog, calculations):
    llm = GroqLikeFakeLLM(live_script(calculations), ratio=INTERNE_RATIO)
    state = RunState(findings=bilan_findings())
    with caplog.at_level(logging.INFO, logger="agents.loop"):
        AgentTool(interne.SPEC, llm, state).execute({"mission": "Explique la baisse de marge et les délais."})

    assert llm.too_large == 0
    assert all(call["prompt"] + call["max_tokens"] <= GROQ_TPM for call in llm.calls)
    seen = [f for f in forecasts(caplog) if f[0] == "interne"]
    assert len(seen) == len(llm.calls)
    assert all(forecast <= REQUEST_TOKEN_LIMIT for _, _, forecast, _, _ in seen), seen
    assert sum(f.agent == "interne" for f in state.findings) == 2
    calc_ok = [s for s in state.trace if s.tool == "calculer" and s.event == "ok"]
    assert len(calc_ok) == 2 + min(calculations, 6)
    assert state.incomplete is False
