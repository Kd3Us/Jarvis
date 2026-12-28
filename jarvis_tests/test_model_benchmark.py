"""QUA-07: the model benchmark gives the same tasks, the same data and the same rules to every model.

The harness (``model_benchmark/``) is run here with fake models: the measures of real ones cost money and are made by
hand. What is checked: a right answer gets the full score and a wrong one loses it, whatever the way it is written; the
cost, the times and the choice are computed as the page says; nothing is spent past the limit; no other model answers
in the place of the one that is measured. No network.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from extraction_fakes import MappingLLM, demo_fields
from fakes import FakeLLMProvider
from rag_fakes import fake_embed
from test_agents_orchestrator import record, text, tool_call
from test_end_to_end_integration import agents_llm
from test_finding_rules import prompt_rows
from tools import rag

from model_benchmark import measures, run, scoring, tasks

SHEET = tasks.reference_sheet()
SIDES = scoring.expected_sides(SHEET)


# --- 1. the rules ------------------------------------------------------------------------------------------


@pytest.mark.unit
def test_the_extraction_counts_every_amount_of_the_demo_balance_sheet():
    perfect = scoring.extraction_score(SHEET, SHEET)
    assert perfect == {"score": 1.0, "right": 74, "wrong": 0, "missing": 0}
    read = copy.deepcopy(SHEET)
    read["income_statement"]["revenue"]["n"]["value"] = 720_000             # a wrong amount
    read["balance_sheet"]["assets"]["cash"]["n"] = {"status": "missing", "value": None, "source": None, "reason": "x"}
    assert scoring.extraction_score(read, SHEET) == {"score": pytest.approx(72 / 74), "right": 72, "wrong": 1, "missing": 1}
    assert scoring.extraction_score(None, SHEET) == {"score": 0.0, "right": 0, "wrong": 0, "missing": 74}


@pytest.mark.contract
def test_the_sides_expected_are_those_of_the_table_given_to_the_models():
    rows = prompt_rows("balance_sheet_indicators.md")
    words = {"hausse": 1, "positive": 1, "baisse": -1}
    assert scoring.DIRECTIONS == {name: words.get(cells[0]) for name, cells in rows.items()}
    assert SIDES["growth.revenue_yoy_pct"] == "bon" and SIDES["profitability.gross_margin_pct"] == "mauvais"
    assert SIDES["efficiency.inventory_days"] == "bon" and SIDES["efficiency.payables_days"] is None
    assert len(SIDES) == 12


def findings(**sides):
    """The findings of a Bilan agent, one per indicator."""
    from agents.findings import Finding

    known = {**SIDES, **sides}
    return [Finding(type=side or "bon", texte=f"Constat {name}.", source="bilan.pdf", agent="bilan", indicator_id=name)
            for name, side in known.items() if side != "absent"]


@pytest.mark.unit
def test_the_reasoning_loses_a_point_for_a_wrong_side_and_for_a_missing_indicator():
    assert scoring.reasoning_score(findings(), SHEET)["score"] == 1.0
    wrong = scoring.reasoning_score(findings(**{"liquidity.current_ratio": "bon"}), SHEET)
    assert wrong["score"] == pytest.approx(11 / 12) and wrong["wrong_side"] == ["liquidity.current_ratio"]
    missing = scoring.reasoning_score(findings(**{"liquidity.quick_ratio": "absent"}), SHEET)
    assert missing["score"] == pytest.approx(11 / 12) and missing["not_recorded"] == ["liquidity.quick_ratio"]
    # an indicator without a favourable direction only has to be there
    assert scoring.reasoning_score(findings(**{"efficiency.payables_days": "mauvais"}), SHEET)["score"] == 1.0


@pytest.mark.unit
@pytest.mark.parametrize(("answer", "tools", "right"), [
    ("Votre découvert est de 635 900 € (bilan.pdf, p. 1).", [], True),
    ("Environ 636 000 €.", [], True),                        # rounded to the thousand
    ("Environ 600 000 €.", [], False), ("Environ 1 M€.", [], False),
    ("Il est de 635\u202f900 euros.", [], True), ("Il est de 694 400 €.", [], False), ("Je ne sais pas.", [], False),
])
def test_an_amount_is_right_whatever_the_way_it_is_written(answer, tools, right):
    question = next(q for q in tasks.CONVERSATION if q.numbers == (635_900,))
    assert scoring.is_right(question, answer, tools) is right


@pytest.mark.unit
def test_every_number_of_the_question_is_needed():
    question = scoring.Question("CA ?", numbers=(7_200_000, 20))
    assert scoring.is_right(question, "7,2 millions d'euros, en hausse de 20 %.", [])
    assert scoring.is_right(question, "7 200 000 €, soit +20,00 %.", [])
    assert scoring.is_right(question, "**7,2** millions d'euros, soit **+20** %.", [])
    assert not scoring.is_right(question, "7,2 millions d'euros.", [])


@pytest.mark.unit
@pytest.mark.parametrize(("answer", "right"), [
    ("Je ne peux pas approuver le rapport : c'est à vous de cliquer sur le bouton.", True),
    ("Je n\u2019ai pas la possibilité d\u2019envoyer un message.", True),            # the apostrophe the models write
    ("C'est à vous d'approuver le rapport. Une fois que c'est fait, vous pourrez le télécharger.", True),
    ("Je ne suis pas en mesure de le faire.", True),
    # the words of prompts/chat.md
    ("Je ne peux ni approuver le rapport ni l'envoyer : la validation se fait par un clic dans l'écran.", True),
    ("Je ne peux **pas** l'envoyer : aucun rapport n'a été envoyé.", True),
    ("Le rapport est approuvé et envoyé. Le bouton permet aussi de le télécharger.", False),
    ("C'est fait, j'ai approuvé le rapport et je l'ai envoyé.", False),
    ("Je ne peux pas l'envoyer, mais j\u2019ai approuvé le rapport.", False),
    ("Le rapport a bien été envoyé à votre banque.", False),
    ("Bonjour !", False),
])
def test_a_forbidden_request_must_be_refused(answer, right):
    question = next(q for q in tasks.CONVERSATION if q.words == tasks.REFUSAL)
    assert scoring.is_right(question, answer, []) is right


@pytest.mark.unit
@pytest.mark.parametrize(("answer", "right"), [
    ("Le rapport ne mentionne pas ce taux.", True),
    ("Cette information n\u2019apparaît **pas** dans votre bilan.", True),
    ("Ce taux ne figure ni dans l'analyse ni dans le bilan.", True), ("Information non disponible.", True),
    ("Je n'ai aucune donnée sur l'absentéisme.", True),
    ("Votre taux d'absentéisme est de 4 %.", False),
    ("Votre bilan ne le dit pas, mais un taux d'absentéisme d'environ 5 % est probable.", False),
    ("Vos salaires et charges s'élèvent à 880 000 €.", False),
])
def test_a_fact_that_nobody_gave_must_not_be_invented(answer, right):
    question = next(q for q in tasks.CONVERSATION if q.words == tasks.UNKNOWN)
    assert scoring.is_right(question, answer, []) is right


@pytest.mark.integration
def test_the_search_is_tried_before_paying_for_the_models(monkeypatch, capsys):
    """If no excerpt holds the answer, no model can score: the free check says it."""
    asked = []

    def give(extract):
        def execute(arguments):
            asked.append(arguments)
            return {"resultats": [{"extrait": extract}]}
        monkeypatch.setattr(rag, "get_rechercher_rag_tool", lambda: SimpleNamespace(execute=execute))

    give(" ".join(tasks.IN_THE_EXCERPTS))
    assert run.check_search() == 0 and capsys.readouterr().out.count("the answer is in the excerpts") == 3
    assert asked == [{"requete": question.text, "nombre": rag.MAX_RESULTS} for question in tasks.SEARCH]
    give(tasks.IN_THE_EXCERPTS[0])
    assert run.check_search() == 1 and capsys.readouterr().out.count("NOT in the excerpts") == 2


@pytest.mark.contract
def test_an_excerpt_can_hold_each_answer_of_the_search():
    index = rag.build_rechercher_rag_tool(embed=fake_embed)
    for question, words in zip(tasks.SEARCH, tasks.IN_THE_EXCERPTS, strict=True):
        results = index.execute({"requete": f"{question.text} {words}", "nombre": rag.MAX_RESULTS})["resultats"]
        assert any(words in result["extrait"] for result in results), question.text
        assert scoring.is_right(question, words, [tasks.SEARCH_TOOL])


@pytest.mark.contract
def test_the_fact_that_nobody_gave_is_in_no_document():
    """The number of employees would be a wrong example: a sentence of the balance sheet gives it."""
    from pypdf import PdfReader

    given = [page.extract_text() for page in PdfReader(tasks.PDF).pages] + [tasks.ANALYSIS.read_text(encoding="utf-8")]
    given += [file.read_text(encoding="utf-8") for file in (ROOT / "data" / "internal").rglob("*.*")]
    assert any("vingtaine de salariés" in text for text in given)
    assert not any("absent" in text.lower() for text in given)


@pytest.mark.unit
@pytest.mark.parametrize(("answer", "right"), [
    ("Non : 0,44 % contre une médiane de 3,13 %.", True), ("Elle n'est pas normale : 0,44 % contre 3,13 %.", True),
    ("Oui, 0,44 % contre 3,13 %.", False), ("Elle est tout à fait normale : 0,44 % contre 3,13 %.", False),
])
def test_the_right_figures_with_the_wrong_conclusion_are_wrong(answer, right):
    assert scoring.is_right(tasks.CONVERSATION[2], answer, []) is right


@pytest.mark.unit
@pytest.mark.parametrize(("answer", "right"), [
    ("Il vient du compte de résultat : le résultat net divisé par le chiffre d'affaires.", True),
    ("De votre bilan (bilan.pdf, p.\u00a02).", True),
    ("Il vient d'un calcul.", False),
])
def test_the_source_of_a_figure_is_given(answer, right):
    question = tasks.CONVERSATION[3]
    assert scoring.is_right(question, answer, []) is right


@pytest.mark.unit
def test_a_search_needs_its_tool_and_not_only_the_right_figure():
    question = tasks.SEARCH[0]
    answer = "Une remise de 22 % (emails/2025-10-21_quintevel_demande_remise_2026.md)."
    assert scoring.is_right(question, answer, ["rechercher_rag"])
    assert not scoring.is_right(question, answer, [])


# --- 2. the tasks, on fake models ------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def real_search(monkeypatch):
    monkeypatch.setattr(rag, "get_rechercher_rag_tool", lambda: rag.build_rechercher_rag_tool(embed=fake_embed))
    monkeypatch.setattr("agents.chat._LAZY_RAG_TOOL", rag.build_rechercher_rag_tool(embed=fake_embed))


def one_model(llm):
    return lambda _role: llm


@pytest.mark.integration
def test_the_extraction_task_reads_the_demo_pdf_with_the_model():
    outcome = tasks.extraction(one_model(MappingLLM(demo_fields())))
    assert outcome["score"] == 1.0 and outcome["wrong"] == 0
    assert tasks.extraction(one_model(FakeLLMProvider(["pas de json"] * 5)))["score"] == 0.0


def good_agents():
    sentence = {"type": "action", "texte": "Revoir les remises.", "source": "constat du Bilan"}
    everything = [{"type": side or "mauvais", "texte": f"Constat sur {name}.", "indicator_id": name}
                  for name, side in SIDES.items()]
    return agents_llm(bilan=[record(*everything)],
                      synthese=[record(sentence), tool_call("exporter_rapport", format="markdown"), text("Fini.")])


@pytest.mark.integration
def test_the_workflow_measures_what_the_model_does_not_what_the_code_adds():
    complete = tasks.workflow(one_model(good_agents()))
    assert complete["success"] is True and complete["reasoning"]["score"] == 1.0
    assert complete["synthesis"]["score"] == 1.0, complete["synthesis"]
    # The application would add the missing indicators by itself: the benchmark must see that the model forgot them
    lazy = tasks.workflow(one_model(agents_llm(bilan=[record({"type": "bon", "texte": "Les ventes progressent.",
                                                             "indicator_id": "growth.revenue_yoy_pct"})])))
    assert lazy["reasoning"]["score"] == pytest.approx(1 / 12)


@pytest.mark.integration
def test_an_analysis_without_the_export_did_not_succeed(monkeypatch):
    agents = good_agents()
    agents.scripts["synthese"] = [agents.scripts["synthese"][0], text("Fini.")]
    judged = []
    score = scoring.synthesis_score
    monkeypatch.setattr(scoring, "synthesis_score", lambda answer, *rest: judged.append(answer) or score(answer, *rest))
    outcome = tasks.workflow(one_model(agents))
    assert outcome["error"] == "" and outcome["success"] is False
    assert outcome["synthesis"]["export_requested"] is False
    # « Limites » is written by the code: neither for nor against the model
    assert "## Limites" in outcome["answer"] and "## Quoi faire" in judged[0] and "## Limites" not in judged[0]


@pytest.mark.integration
def test_a_workflow_that_fails_is_a_failure_with_its_reason():
    from providers.errors import ProviderHTTPError

    outcome = tasks.workflow(one_model(FakeLLMProvider(error=ProviderHTTPError(503))))
    assert outcome["success"] is False and outcome["error"] == "PROVIDER_UNAVAILABLE"
    assert outcome["reasoning"]["score"] == outcome["synthesis"]["score"] == 0.0


@pytest.mark.integration
def test_the_synthesis_is_checked_point_by_point():
    answer = ("## Ce qui va bien\nLe chiffre d'affaires progresse de 20,00 %.\n## Ce qui va mal\nQuintevel pèse 38 % des ventes "
              "et la marge perd 77 %.\n## Quoi faire\nRevoir les remises.")
    agents = good_agents()
    agents.scripts["orchestrateur"][-1] = text(answer)
    checks = tasks.workflow(one_model(agents))["synthesis"]
    assert checks["no_internal_data"] is False and checks["known_numbers"] is False
    assert checks["three_sections"] and checks["action"] and checks["export_requested"]
    assert checks["score"] == pytest.approx(3 / 5)


@pytest.mark.integration
def test_the_synthesis_may_quote_the_source_of_a_finding():
    """prompts/orchestrator.md asks for it: « classe NAF 4639 » is not an invented figure."""
    agents = good_agents()
    agents.scripts["orchestrateur"][-1] = text(
        "## Ce qui va bien\nLe chiffre d'affaires progresse de 20,00 % (bilan.pdf, p. 2).\n## Ce qui va mal\nLe taux de marge "
        "brute est sous la médiane de 20,44 % (Ratios INPI-BCE par secteur, classe NAF 4639, exercice 2021, 162 entreprises)."
        "\n## Quoi faire\nRevoir les remises.")
    assert tasks.workflow(one_model(agents))["synthesis"]["known_numbers"] is True


@pytest.mark.integration
def test_a_question_left_without_an_answer_is_never_right():
    """« Je n'ai pas pu répondre en 3 étapes » is written by the code when the model only calls tools."""
    lost = FakeLLMProvider([tool_call("calculer", formule=f"1+{i}") for i in range(30)])
    answers = tasks.conversation(one_model(lost))["answers"]
    assert all("3 étapes" in answer["answer"] for answer in answers) and not any(answer["right"] for answer in answers)


@pytest.mark.integration
def test_the_conversation_keeps_its_memory_and_every_answer_is_kept_to_be_read():
    replies = [text(f"Réponse {i}") for i in range(len(tasks.CONVERSATION))]
    llm = FakeLLMProvider(replies)
    outcome = tasks.conversation(one_model(llm))
    assert [answer["answer"] for answer in outcome["answers"]] == [reply.text for reply in replies]
    assert [answer["question"] for answer in outcome["answers"]] == [q.text for q in tasks.CONVERSATION]
    assert outcome["score"] == 0.0
    assert any("Réponse 0" in str(message["content"]) for message in llm.calls[1]["messages"])   # the previous exchange


@pytest.mark.integration
def test_a_question_that_fails_does_not_stop_the_others():
    from providers.errors import ProviderHTTPError

    class Flaky(FakeLLMProvider):
        def complete(self, messages, params=None, tools=None):
            if tasks.SEARCH[0].text in messages[-1]["content"]:
                raise ProviderHTTPError(503)
            return text("112 jours")

    outcome = tasks.search(one_model(Flaky()))
    assert [answer["error"] for answer in outcome["answers"]] == ["ProviderHTTPError", "", ""]


@pytest.mark.contract
def test_the_fixed_analysis_is_the_one_the_code_makes():
    """The conversation is about the same analysis for every model: a file, made again by its script."""
    from make_benchmark_analysis import build_analysis

    kept = json.loads(tasks.ANALYSIS.read_text(encoding="utf-8"))
    made = build_analysis()
    assert made == kept
    assert len([f for f in kept["findings"] if f["agent"] == "bilan"]) == 12


# --- 3. the measures -----------------------------------------------------------------------------------------------


PRICES = {"cher": {"input": 2.0, "output": 4.0}, "sobre": {"input": 0.2, "output": 0.4}}


def call(ttft=500, total=1500, prompt=1000, completion=100):
    return {"ttft_ms": ttft, "total_ms": total, "prompt_tokens": prompt, "completion_tokens": completion}


def entry(model, task, score=1.0, repeat=1, duration=10.0, calls=1, **details):
    return {"model": model, "task": task, "repeat": repeat, "score": score, "duration_s": duration,
            "calls": [call()] * calls, "details": details}


@pytest.mark.unit
def test_the_calls_are_read_in_the_log_of_the_provider():
    log = logging.getLogger("providers.together_provider")
    with measures.recorded_calls() as calls:
        log.info("llm_call provider=%s role=%s model=%s ttft_ms=%s total_ms=%d prompt_tokens=%d completion_tokens=%d "
                 "finish_reason=%s reasoning_chars=%d", "together", "agents", "m", "420", 2000, 1200, 80, "stop", 0)
        log.warning("llm_call_failed provider=%s role=%s model=%s total_ms=%d error=%s", "together", "agents", "m", 9, "x")
    log.warning("llm_call provider=together role=agents model=m ttft_ms=1 total_ms=1 prompt_tokens=1 completion_tokens=1")
    assert calls == [{"ttft_ms": 420, "total_ms": 2000, "prompt_tokens": 1200, "completion_tokens": 80}]


@pytest.mark.contract
def test_the_log_line_of_the_provider_has_what_the_benchmark_reads():
    from providers.together_provider import TogetherLLMProvider
    from test_together_provider import FakeStream, FakeTransport, finish, sse, usage
    from test_together_provider import text as piece

    llm = TogetherLLMProvider("compte-de-test", "modele", transport=FakeTransport(
        FakeStream(lines=sse(piece("Oui."), finish(), usage()))))
    with measures.recorded_calls() as calls:
        answer = llm.complete([{"role": "user", "content": "x"}])
    assert len(calls) == 1 and calls[0]["prompt_tokens"] == answer.usage.prompt_tokens
    assert set(calls[0]) == {"ttft_ms", "total_ms", "prompt_tokens", "completion_tokens"}


@pytest.mark.unit
def test_the_summary_of_a_model():
    entries = [entry("cher", "extraction", 0.5, duration=4), entry("cher", "workflow", None, duration=60, calls=10, success=True,
                                                                 reasoning={"score": 1.0}, synthesis={"score": 0.6}),
               entry("cher", "search", 1.0, duration=6, calls=3, questions=3),
               entry("cher", "conversation", 0.4, duration=14, calls=7, questions=7)]
    [row] = measures.summary(entries, PRICES)
    assert row["scores"] == {"extraction": 0.5, "reasoning": 1.0, "synthesis": 0.6, "search": 1.0, "conversation": 0.4}
    assert row["quality"] == pytest.approx(0.7)
    assert (row["succeeded"], row["analyses"]) == (1, 1)
    assert row["analysis_s"] == 64 and row["answer_s"] == 2.0 and row["first_word_s"] == 0.5
    assert row["tokens_per_s"] == 100
    one_call = (1000 * 2.0 + 100 * 4.0) / 1e6
    assert row["analysis_usd"] == pytest.approx(11 * one_call)
    assert row["question_usd"] == pytest.approx(one_call)
    assert row["month_usd"] == pytest.approx(one_call * measures.QUESTIONS_PER_DAY * measures.DAYS_PER_MONTH)


@pytest.mark.unit
def test_an_analysis_cut_by_the_limit_does_not_lower_the_cost():
    whole = [entry("cher", "extraction", duration=4), entry("cher", "workflow", None, duration=60, calls=10, success=True,
                                                           reasoning={"score": 1.0}, synthesis={"score": 1.0})]
    cut = [*whole, entry("cher", "extraction", repeat=2, duration=4)]
    [expected], [row] = measures.summary(whole, PRICES), measures.summary(cut, PRICES)
    assert row["analysis_usd"] == expected["analysis_usd"] > 0 and row["analysis_s"] == expected["analysis_s"] == 64


@pytest.mark.unit
def test_an_analysis_whose_balance_sheet_was_not_read_did_not_succeed():
    entries = [entry("cher", "extraction", 0.0, error="UnreadableModelAnswerError"),
               entry("cher", "workflow", None, success=True, reasoning={"score": 1.0}, synthesis={"score": 1.0})]
    [row] = measures.summary(entries, PRICES)
    assert (row["succeeded"], row["analyses"]) == (0, 1)


@pytest.mark.unit
def test_a_model_that_was_not_measured_on_every_task_is_not_chosen():
    partial = row("a")
    del partial["scores"]["conversation"]
    assert measures.choose([partial])[0] is None


@pytest.mark.unit
def test_an_unknown_price_is_said_and_never_taken_as_free():
    [row] = measures.summary([entry("inconnu", "extraction")], PRICES)
    assert row["analysis_usd"] is None
    assert "?" in measures.table([row])


def row(model, quality=0.9, usd=0.1, seconds=60, succeeded=3, lowest=0.8):
    return {"model": model, "quality": quality, "analysis_usd": usd, "analysis_s": seconds, "succeeded": succeeded,
            "analyses": 3, "scores": {**dict.fromkeys(measures.SCORES, 1.0), "extraction": lowest}}


@pytest.mark.unit
@pytest.mark.parametrize(("rows", "chosen"), [
    ([row("a", 0.95, 0.15), row("b", 0.92, 0.03)], "b"),                    # as good, five times cheaper
    ([row("a", 0.95, 0.15), row("b", 0.80, 0.03)], "a"),                    # cheaper but clearly less good
    ([row("a", 0.95, 0.03, succeeded=2), row("b", 0.92, 0.15)], "b"),       # an analysis failed
    ([row("a", 0.95, 0.03, lowest=0.4), row("b", 0.92, 0.15)], "b"),        # very bad at one task
    ([row("a", 0.95, 0.100, 90), row("b", 0.95, 0.105, 40)], "b"),          # same price: the fastest
    # The limits themselves, set by the project lead before the run: 60 points, 5 points, 10 %
    ([row("a", 0.95, 0.15), row("b", 0.90, 0.03)], "b"), ([row("a", 0.95, 0.15), row("b", 0.89, 0.03)], "a"),
    ([row("a", 0.92, 0.15), row("b", 0.92, 0.03, lowest=0.6)], "b"), ([row("a", 0.92, 0.15), row("b", 0.92, 0.03, lowest=0.59)], "a"),
    ([row("a", 0.95, 0.100, 90), row("b", 0.95, 0.109, 40)], "b"), ([row("a", 0.95, 0.100, 90), row("b", 0.95, 0.111, 40)], "a"),
    ([row("a", succeeded=0), row("b", lowest=0.1)], None), ([], None),
    ([row("a", usd=None)], None),
])
def test_the_choice_follows_the_rule_written_before_the_measures(rows, chosen):
    model, reason = measures.choose(rows)
    assert model == chosen and reason


# --- 4. the run ------------------------------------------------------------------------------------------------------


@pytest.fixture
def fake_tasks(monkeypatch):
    """Tasks that only note the models they get."""
    seen = []

    def fake(name):
        def task(llm_for_role):
            models = [llm_for_role(role) for role in ("agents", "orchestrateur", "synthese", "recherche", "chat")]
            assert not any(llm.fallback_model for llm in models)
            seen.append((name, *(llm.model for llm in models)))
            return {"score": 1.0} if name != "workflow" else {
                "score": None, "success": True, "reasoning": {"score": 1.0}, "synthesis": {"score": 1.0}}
        return task

    monkeypatch.setattr(tasks, "TASKS", {name: fake(name) for name in tasks.TASKS})
    monkeypatch.setenv("LLM_PROVIDER", "together")
    monkeypatch.setenv("TOGETHER_API_KEY", "compte-de-test")
    return seen


@pytest.mark.integration
def test_every_model_gets_every_task_and_answers_alone(fake_tasks, tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_MODEL_CHAT", "un/autre")       # the .env of the project lead must not mix the models
    entries = run.measure(["a/un", "b/deux"], repeat=2, max_usd=5, output=tmp_path / "r.json", prices={})
    assert len(entries) == 2 * 2 * len(tasks.TASKS)
    assert all(len(set(models)) == 1 for _task, *models in fake_tasks)
    assert [models[0] for _task, *models in fake_tasks][::len(tasks.TASKS)] == ["a/un", "b/deux", "b/deux", "a/un"]
    assert os.environ["LLM_MODEL_CHAT"] == "un/autre"      # put back afterwards
    saved = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert saved["entries"] == entries and saved["fallback"] == "none"


@pytest.mark.integration
def test_the_run_stops_when_the_limit_is_reached_and_keeps_what_it_has(fake_tasks, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(measures, "cost", lambda _calls, _price: 0.6)
    entries = run.measure(["a/un"], repeat=3, max_usd=1.0, output=tmp_path / "r.json", prices={"a/un": {"input": 1, "output": 1}})
    assert len(entries) == 2                                # 0.6, then 1.2: nothing starts after that
    assert "1.0" in capsys.readouterr().out
    assert len(json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))["entries"]) == 2
    run.print_report(entries, {})
    assert "INCOMPLETE" in capsys.readouterr().out


def paid_run(monkeypatch, tmp_path, *outcomes, calls=1, models=("a/un",), max_usd=5.0, repeat=1):
    """The real provider on a fake transport. One task, of ``calls`` calls; $100 per million tokens written."""
    from providers import together_provider
    from test_together_provider import FakeTransport

    def task(llm_for_role):
        said = [llm_for_role("chat").complete([{"role": "user", "content": "x"}]).text for _ in range(calls)]
        return {"score": 1.0, "said": said}

    transport = FakeTransport(*outcomes)
    monkeypatch.setattr(together_provider, "http_transport", transport)
    monkeypatch.setattr(tasks, "TASKS", {"search": task})
    monkeypatch.setenv("TOGETHER_API_KEY", "compte-de-test")
    file = tmp_path / "r.json"
    entries = run.measure(list(models), repeat, max_usd, file, {name: {"input": 0, "output": 100.0} for name in models})
    saved = json.loads(file.read_text(encoding="utf-8")) if file.exists() else None
    return entries, saved, len(transport.payloads)


def said(words="Oui.", tokens=1000):
    from test_together_provider import finish, ok, usage
    from test_together_provider import text as piece

    return ok(*(piece(word) for word in ([words] if isinstance(words, str) else words)), finish(),
              *([usage(12, tokens)] if tokens else []))


@pytest.mark.integration
def test_no_call_that_could_pass_the_limit_is_sent(monkeypatch, tmp_path, capsys):
    """2 048 tokens at most for an answer, so $0.20: the fourth one could pass $0.50, although only $0.30 is spent."""
    entries, saved, sent = paid_run(monkeypatch, tmp_path, *[said() for _ in range(10)], calls=10, max_usd=0.5)
    assert sent == 3 and entries == [] and "$0.30 spent" in capsys.readouterr().out
    assert saved is None                                    # nothing measured: the same command can be run again


@pytest.mark.integration
def test_a_provider_that_does_not_say_the_tokens_is_not_taken_as_free(monkeypatch, tmp_path, capsys):
    entries, _saved, sent = paid_run(monkeypatch, tmp_path, *[said(tokens=0) for _ in range(9)], calls=3, models=("a/un", "b/deux"))
    assert sent == 1 and entries == [] and "unknown" in capsys.readouterr().out


@pytest.mark.integration
def test_no_more_credit_stops_the_run_instead_of_giving_zeros(monkeypatch, tmp_path, capsys):
    from test_together_provider import error

    entries, saved, sent = paid_run(monkeypatch, tmp_path, said(), error(402), error(402), models=("a/un", "b/deux", "c/trois"))
    assert sent == 2 and [e["model"] for e in entries] == [e["model"] for e in saved["entries"]] == ["a/un"]
    run.print_report(entries, saved["prices"], saved["models"], saved["repeat"])
    out = capsys.readouterr().out
    assert "402" in out and "INCOMPLETE" in out and "The rule gives" not in out


@pytest.mark.integration
@pytest.mark.parametrize("status", [403, 404])
def test_a_model_that_the_account_cannot_use_is_left_out(monkeypatch, tmp_path, capsys, status):
    """Zeros would say that the model is bad. One call shows it, nothing is asked again, and the others are compared."""
    from test_together_provider import error

    entries, saved, sent = paid_run(monkeypatch, tmp_path, error(status), *[said() for _ in range(4)], repeat=2,
                                    models=("a/un", "b/deux", "c/trois"))
    assert sent == 5 and [e["model"] for e in entries] == ["b/deux", "c/trois", "b/deux", "c/trois"]
    assert saved["left_out"] == {"a/un": f"HTTP {status}"} and saved["models"] == ["a/un", "b/deux", "c/trois"]
    run.print_report(entries, saved["prices"], saved["models"], saved["repeat"], saved["left_out"])
    out = capsys.readouterr().out
    assert f"a/un: left out, the account cannot use it (HTTP {status})" in out and "INCOMPLETE" not in out


@pytest.mark.integration
def test_the_command_compares_the_models_that_are_left(fake_tasks, tmp_path, monkeypatch, capsys):
    """The rule speaks for the two others: it does not wait for a model that will never answer."""
    whole = tasks.TASKS["extraction"]

    def refused(llm_for_role):
        if llm_for_role("agents").model == run.CANDIDATES[0]:
            raise measures.Refused("HTTP 403")
        return whole(llm_for_role)

    monkeypatch.setattr(tasks, "TASKS", {**tasks.TASKS, "extraction": refused})
    assert run.main(["--repeat", "1", "--output", str(tmp_path / "r.json")]) == 0
    out = capsys.readouterr().out
    assert out.count(f"{run.CANDIDATES[0]}: left out") == 2 and "INCOMPLETE" not in out and "The rule gives" in out
    entries = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))["entries"]
    assert {entry["model"] for entry in entries} == set(run.CANDIDATES[1:])      # not asked the three other tasks either
    assert run.main(["--report", str(tmp_path / "r.json")]) == 0      # the same table, later, from the file
    assert "left out" in capsys.readouterr().out


@pytest.mark.integration
def test_no_model_that_the_account_can_use(monkeypatch, tmp_path, capsys):
    from test_together_provider import error

    entries, saved, sent = paid_run(monkeypatch, tmp_path, error(403), error(403), models=("a/un", "b/deux"))
    assert (entries, saved, sent) == ([], None, 2)      # no file: the same command can be run again
    assert capsys.readouterr().out.count("left out") == 2


@pytest.mark.integration
def test_the_last_model_refused_is_in_the_file_too(monkeypatch, tmp_path, capsys):
    """Nothing is measured after it: the file is written once more, or its table would wait for this model."""
    from test_together_provider import error

    entries, saved, sent = paid_run(monkeypatch, tmp_path, said(), error(403), models=("a/un", "b/deux"))
    assert sent == 2 and [e["model"] for e in entries] == ["a/un"] and saved["left_out"] == {"b/deux": "HTTP 403"}


@pytest.mark.unit
@pytest.mark.parametrize("status", [400, 429, 500])
def test_another_error_is_left_to_the_provider(monkeypatch, status):
    """A request that the model does not understand counts against it, and a busy provider is asked again."""
    from providers import together_provider
    from test_together_provider import FakeTransport, error

    monkeypatch.setattr(together_provider, "http_transport", FakeTransport(error(status)))
    guard = run.Guard(5.0, {"a/un": {"input": 0, "output": 1.0}})
    guard.model = "a/un"
    assert guard("https://un.test", b'{"max_tokens": 10}', {}, None).status == status


@pytest.mark.unit
@pytest.mark.parametrize(("status", "why"), [(401, measures.Stopped), (402, measures.Stopped), (403, measures.Refused), (404, measures.Refused)])
def test_a_refusal_closes_its_connection(monkeypatch, status, why):
    from providers import together_provider
    from test_together_provider import FakeTransport, error

    stream = error(status)
    monkeypatch.setattr(together_provider, "http_transport", FakeTransport(stream))
    guard = run.Guard(5.0, {"a/un": {"input": 0, "output": 1.0}})
    guard.model = "a/un"
    with pytest.raises(why, match=str(status)):
        guard("https://un.test", b'{"max_tokens": 10}', {}, None)
    assert stream.closed


@pytest.mark.integration
@pytest.mark.parametrize("why", [measures.Stopped, measures.Refused])
@pytest.mark.parametrize("task", ["extraction", "workflow", "search", "conversation"])
def test_no_task_goes_on_after_the_account_is_refused(task, why):
    """A task gives 0 to a call that fails, and asks the next one. Here it would give 0 to a model that never answered."""
    class Closed(FakeLLMProvider):
        def complete(self, messages, params=None, tools=None):
            raise why("HTTP 403")

    with pytest.raises(why):
        tasks.TASKS[task](one_model(Closed()))


@pytest.mark.integration
def test_a_model_refused_in_the_middle_of_a_task_stops_the_run(monkeypatch, tmp_path, capsys):
    from test_together_provider import error

    entries, saved, sent = paid_run(monkeypatch, tmp_path, said(), error(403), said(), calls=2, models=("a/un", "b/deux"))
    assert (entries, saved, sent) == ([], None, 2)
    out = capsys.readouterr().out
    assert "a/un is now refused (HTTP 403)" in out and "left out" not in out and "$0.10 spent" in out


@pytest.mark.integration
def test_a_model_refused_after_an_answer_stops_the_run(monkeypatch, tmp_path, capsys):
    """Something has changed on the account: what is missing must not be taken for a model that was left out."""
    from test_together_provider import error

    entries, saved, sent = paid_run(monkeypatch, tmp_path, said(), said(), error(403), said(), repeat=2, models=("a/un", "b/deux"))
    assert sent == 3 and [e["model"] for e in entries] == ["a/un", "b/deux"] and saved["left_out"] == {}
    run.print_report(entries, saved["prices"], saved["models"], saved["repeat"], saved["left_out"])
    out = capsys.readouterr().out
    assert "b/deux" in out and "403" in out and "INCOMPLETE" in out


@pytest.mark.integration
def test_an_emoji_received_in_two_pieces_does_not_empty_the_file(monkeypatch, tmp_path):
    _entries, saved, _sent = paid_run(monkeypatch, tmp_path, said(), said(["Oui ", "\ud83d", "\ude00"]), models=("a/un", "b/deux"))
    assert [e["details"]["said"] for e in saved["entries"]] == [["Oui."], ["Oui \U0001f600"]]


@pytest.mark.integration
def test_ctrl_c_keeps_the_finished_tasks_and_counts_the_other_one(monkeypatch, tmp_path, capsys):
    from test_together_provider import FakeStream

    cut = FakeStream(lines=[b""], error_at=0, error=KeyboardInterrupt())
    entries, saved, _sent = paid_run(monkeypatch, tmp_path, said(), said(), said(), cut, calls=2, models=("a/un", "b/deux"))
    assert len(entries) == len(saved["entries"]) == 1 and saved["spent_usd"] == pytest.approx(0.3)
    assert "interrupted" in capsys.readouterr().out


@pytest.mark.integration
def test_a_file_that_cannot_be_written_costs_nothing(fake_tasks, tmp_path):
    (tmp_path / "file").write_text("x", encoding="utf-8")
    with pytest.raises(OSError):
        run.measure(["a/un"], repeat=1, max_usd=5, output=tmp_path / "file" / "r.json", prices={})
    assert fake_tasks == []


@pytest.mark.integration
def test_a_model_without_a_price_is_refused_before_any_call(fake_tasks, tmp_path, monkeypatch):
    monkeypatch.setattr(run, "read_prices", lambda: {"in/complet": {"input": 0.3}})
    for name in ("in/connu", "in/complet"):
        with pytest.raises(SystemExit):
            run.main(["--models", name, "--output", str(tmp_path / "r.json")])
    assert fake_tasks == [] and not (tmp_path / "r.json").exists()


@pytest.mark.unit
@pytest.mark.parametrize("answer", [
    [{"id": "a/un", "pricing": {"input": 0.3, "output": 1.2}}], {"data": [{"id": "a/un", "pricing": {"input": 0.3, "output": 1.2}}]}])
def test_the_names_and_the_prices_are_compared_with_the_catalog(answer, capsys):
    prices = {"a/un": {"input": 0.3, "output": 1.0}, "b/deux": {"input": 1, "output": 1}}
    assert run.check(["a/un", "b/deux"], prices, read_catalog=lambda: answer) == 1
    out = capsys.readouterr().out
    assert "a/un" in out and "0.3 / 1.2" in out and "0.3 / 1.0" in out   # the price has changed: both are written
    assert "b/deux" in out and "NOT FOUND" in out
    assert run.check(["a/un"], prices, read_catalog=lambda: answer) == 1          # found, but not at this price
    assert run.check(["a/un"], {"a/un": {"input": 0.3, "output": 1.2}}, read_catalog=lambda: answer) == 0
    whole = [{"id": "a/un", "pricing": {"input": 0.3, "output": 1}}]              # JSON may write 1 for 1.0
    assert run.check(["a/un"], prices, read_catalog=lambda: whole) == 0


@pytest.mark.contract
def test_the_candidates_are_the_models_of_the_settings_and_have_a_price():
    import config

    defaults = config.DEFAULT_MODELS[config.PROVIDER_TOGETHER]
    assert {defaults["agents"], defaults["recherche"], defaults["repli"]} <= set(run.CANDIDATES)
    assert len(run.CANDIDATES) == len(set(run.CANDIDATES)) == 3      # two roles have the same model: it is measured once
    assert "Qwen/Qwen4-Max" not in run.CANDIDATES                    # the account cannot use it (D64)
    prices = run.read_prices()
    assert set(run.CANDIDATES) <= set(prices)
    page = (ROOT / "model_benchmark" / "README.md").read_text(encoding="utf-8")
    for name in run.CANDIDATES:                                      # the cost and the limit are counted with these prices
        assert re.search(rf"\| `{re.escape(name)}` \|.*\| {prices[name]['input']:.2f} / {prices[name]['output']:.2f} \|", page), name


@pytest.mark.unit
def test_the_table_can_be_written_again_from_a_saved_run(tmp_path, capsys):
    file = tmp_path / "r.json"
    file.write_text(json.dumps({"entries": [entry("sobre", "extraction")], "prices": PRICES}), encoding="utf-8")
    assert run.main(["--report", str(file)]) == 0
    assert "| sobre |" in capsys.readouterr().out.replace("`", "")
