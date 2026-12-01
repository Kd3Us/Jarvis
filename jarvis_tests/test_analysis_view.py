"""MVP-16: what the analysis screen shows, as pure functions (no Streamlit). No network."""

from pathlib import Path

import pytest
from agents.agent import RunState, approve, reject
from agents.documents import DOCUMENT_ERROR_CODE
from agents.findings import FICTITIOUS_SOURCE_PREFIX, Finding, is_fictitious
from agents.loop import PendingAction, TraceStep
from agents.orchestrator import AnalysisResult, load_orchestrator_prompt
from agents.saved_analysis import loads_analysis
from agents.specialists import ACTIVE_SPECIALISTS
from analysis_view import (
    UNKNOWN_AGENT,
    ProgressLLM,
    answer_text,
    check_upload,
    error_message,
    escape_markdown,
    fictitious_notice,
    file_identity,
    grouped_findings,
    is_saved,
    pending_rows,
    progress_label,
    report_available,
    setup_error_message,
    trace_problems,
    trace_rows,
)
from pdf_samples import make_blank_pdf, make_text_pdf
from providers.base import LLMProvider, LLMResponse
from test_agents_orchestrator import export_tool

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "data" / "analyse_exemple_fictive.json"

FINDINGS = [
    Finding("bon", "CA +14,2 %.", "bilan.pdf, partie 1/1", chiffre="+14,2 %", formule="(N - N-1) / N-1",
            agent="bilan"),
    Finding("mauvais", "Client Alpha à 45 %.", FICTITIOUS_SOURCE_PREFIX + "annexe", agent="interne"),
    Finding("action", "Relancer les clients.", "bilan, bilan.pdf", agent="synthese"),
]


def result(**kwargs):
    state = kwargs.pop("state", RunState(findings=list(FINDINGS)))
    return AnalysisResult(answer=kwargs.pop("answer", "## Ce qui va bien"), findings=state.findings,
                          trace=state.trace, pending=state.pending, state=state, **kwargs)


# --- escape_markdown: untrusted text never becomes a link, an image or HTML ---------------------


@pytest.mark.security
@pytest.mark.parametrize("untrusted", [
    "[clic](https://evil.example)",
    "![image](https://evil.example/x.png)",
    "voir https://evil.example/page",
    "voir www.evil.example",
    "écrire à pirate@evil.example",
    "<a href='https://evil.example'>x</a> <img src=x>",
    "<https://evil.example>",
])
def test_escape_markdown_neutralises_links_images_autolinks_and_html(untrusted):
    escaped = escape_markdown(untrusted)
    assert "](" not in escaped
    assert "://" not in escaped
    assert "www." not in escaped
    assert "<" not in escaped.replace("\\<", "")
    assert "@evil." not in escaped


@pytest.mark.unit
def test_escape_markdown_keeps_letters_accents_and_line_breaks():
    assert escape_markdown("Marge nette en baisse") == "Marge nette en baisse"
    assert escape_markdown("élevée à 45") == "élevée à 45"
    assert escape_markdown("ligne 1\nligne 2") == "ligne 1  \nligne 2"


@pytest.mark.unit
def test_escape_markdown_puts_a_backslash_before_markdown_punctuation():
    assert escape_markdown("## Titre *gras* `code`") == "\\#\\# Titre \\*gras\\* \\`code\\`"


# --- findings grouped Bon / Mauvais / À faire --------------------------------------------------


@pytest.mark.unit
def test_findings_are_grouped_good_bad_todo_in_this_order():
    groups = grouped_findings(result())
    assert [title for title, _ in groups] == ["Bon", "Mauvais", "À faire"]
    assert [len(rows) for _, rows in groups] == [1, 1, 1]


@pytest.mark.unit
def test_each_finding_shows_text_figure_formula_source_and_agent():
    (_, good), _, _ = grouped_findings(result())
    assert good[0] == {"Constat": "CA +14,2 %.", "Chiffre": "+14,2 %", "Formule": "(N - N-1) / N-1",
                       "Source": "bilan.pdf, partie 1/1", "Agent": "bilan", "Données": "déposées"}


@pytest.mark.unit
def test_an_empty_group_is_kept_empty():
    state = RunState(findings=[FINDINGS[0]])
    assert [len(rows) for _, rows in grouped_findings(result(state=state))] == [1, 0, 0]


@pytest.mark.security
def test_findings_with_the_fictitious_source_prefix_are_marked_even_without_the_agent_list():
    _, (_, bad), _ = grouped_findings(result())
    assert bad[0]["Données"] == "FICTIVES (démo)"


@pytest.mark.security
def test_findings_of_fictitious_agents_are_marked():
    state = RunState(findings=[Finding("bon", "x", "bilan FICTIF", agent="bilan")])
    (_, good), _, _ = grouped_findings(result(state=state, fictitious_agents=["bilan"]))
    assert good[0]["Données"] == "FICTIVES (démo)"


@pytest.mark.unit
def test_fictitious_notice_names_the_agents_and_says_it_is_not_the_analysed_company():
    notice = fictitious_notice(result(fictitious_agents=["interne", "benchmark"]))
    assert "interne" in notice and "benchmark" in notice
    assert "fictives" in notice.lower()
    assert "pas" in notice and "entreprise" in notice
    assert fictitious_notice(result()) is None


# --- answer, saved analysis ---------------------------------------------------------------------


@pytest.mark.unit
def test_saved_analysis_is_recognised_from_its_notice():
    assert is_saved(result(answer="> **Analyse enregistrée** le 30/11/2026 : ...\n\n## Ce qui va bien"))
    assert not is_saved(result())


@pytest.mark.unit
def test_answer_text_drops_the_saved_notice_the_banner_replaces_it():
    saved = result(answer="> **Analyse enregistrée** le [x](https://e.example) : ...\n\n## Ce qui va bien\n- a")
    assert answer_text(saved) == "## Ce qui va bien\n- a"
    assert answer_text(result(answer="## Ce qui va mal")) == "## Ce qui va mal"


# --- trace ------------------------------------------------------------------------------------


@pytest.mark.unit
def test_trace_rows_are_numbered_in_order_with_agent_event_tool_arguments_and_duration():
    state = RunState(trace=[TraceStep("bilan", "ok", "lire_poste_bilan", {"poste": "tresorerie"}, 3),
                            TraceStep("orchestrateur", "ok", "agent_bilan", {"mission": "m"}, 9)])
    rows = trace_rows(result(state=state))
    assert rows[0] == {"N°": 1, "Agent": "bilan", "Événement": "ok", "Outil": "lire_poste_bilan",
                       "Arguments": '{"poste": "tresorerie"}', "Durée (ms)": 3}
    assert [row["N°"] for row in rows] == [1, 2]


@pytest.mark.unit
def test_long_trace_arguments_are_shortened():
    state = RunState(trace=[TraceStep("bilan", "ok", "x", {"a": "y" * 1000})])
    assert len(trace_rows(result(state=state))[0]["Arguments"]) <= 300


@pytest.mark.unit
def test_trace_problems_list_the_failed_and_blocked_steps():
    state = RunState(trace=[TraceStep("bilan", "ok", "lire_poste_bilan"),
                            TraceStep("bilan", "erreur", "lire_document"),
                            TraceStep("interne", "bloqué", "lire_compte_resultat")])
    problems = trace_problems(result(state=state))
    assert len(problems) == 2
    assert "2" in problems[0] and "bilan" in problems[0] and "lire_document" in problems[0]
    assert "erreur" in problems[0]
    assert "bloqué" in problems[1] and "interne" in problems[1]
    assert trace_problems(result()) == []


# --- human validation -------------------------------------------------------------------------


@pytest.mark.unit
def test_pending_rows_follow_approve_and_reject_and_the_report_needs_an_approval():
    tool = export_tool([])
    state = RunState(pending=[PendingAction("synthese", tool, {"format": "markdown"}),
                              PendingAction("synthese", tool, {"format": "markdown"})])
    shown = result(state=state)
    assert [row["Statut"] for row in pending_rows(shown)] == ["en attente", "en attente"]
    assert report_available(shown) is False

    reject(state, 1)
    assert report_available(shown) is False
    approve(state, 0)
    assert [row["Statut"] for row in pending_rows(shown)] == ["approuvée", "rejetée"]
    assert pending_rows(shown)[0]["Outil"] == "exporter_rapport"
    assert report_available(shown) is True


# --- readable errors --------------------------------------------------------------------------


@pytest.mark.unit
def test_no_error_message_without_error_code():
    assert error_message(result()) is None


@pytest.mark.unit
def test_a_refused_document_shows_its_readable_reason():
    refused = result(answer="Le fichier « gros.pdf » fait 6.0 Mo : la limite est de 5 Mo.",
                     error_code=DOCUMENT_ERROR_CODE, incomplete=True)
    assert error_message(refused) == "Le fichier « gros.pdf » fait 6.0 Mo : la limite est de 5 Mo."


@pytest.mark.unit
def test_a_rate_limit_explains_the_groq_quota():
    limited = result(answer="Trop de requêtes, réessayez dans quelques instants.", error_code="RATE_LIMIT")
    message = error_message(limited)
    assert "quota" in message.lower()
    assert "Groq" in message


@pytest.mark.unit
def test_an_invalid_key_says_so():
    assert "clé" in error_message(result(answer="Clé API invalide ou accès refusé.",
                                         error_code="AUTH_INVALID")).lower()


@pytest.mark.unit
def test_other_errors_show_the_translated_answer():
    other = result(answer="Le service est injoignable, vérifiez votre connexion.",
                   error_code="PROVIDER_UNAVAILABLE")
    assert error_message(other) == "Le service est injoignable, vérifiez votre connexion."


@pytest.mark.security
def test_a_missing_key_at_setup_gives_a_readable_message():
    message = setup_error_message(ValueError("GROQ_KEY absente : ajoute-la dans le fichier .env"))
    assert "GROQ_KEY" in message and ".env" in message


@pytest.mark.security
def test_an_unexpected_setup_error_never_shows_its_raw_text():
    message = setup_error_message(RuntimeError("boom gsk_secret123"))
    assert "gsk_secret123" not in message
    assert message


# --- the uploaded PDF -------------------------------------------------------------------------


@pytest.mark.unit
def test_a_readable_pdf_is_accepted_in_memory():
    good = make_text_pdf([["Bilan fictif", "Disponibilités 157 750"]])
    assert check_upload("bilan.pdf", good) == ({"bilan.pdf": good}, None)


@pytest.mark.unit
@pytest.mark.parametrize("name, data, expected", [
    ("photo.pdf", b"\x89PNG pas un pdf", "n'est pas un PDF"),
    ("gros.pdf", b"%PDF-" + b"0" * (5 * 1024 * 1024), "5 Mo"),
    ("long.pdf", make_blank_pdf(21), "20 pages"),
    ("vide.pdf", make_blank_pdf(1), "pas de texte lisible"),
], ids=["non-pdf", "trop-gros", "trop-de-pages", "sans-texte"])
def test_a_refused_pdf_gives_a_readable_reason(name, data, expected):
    documents, error = check_upload(name, data)
    assert documents is None
    assert expected in error and name in error


@pytest.mark.unit
def test_file_identity_changes_with_the_content_not_only_the_name():
    first = file_identity("bilan.pdf", b"%PDF-a")
    assert first == file_identity("bilan.pdf", b"%PDF-a")
    assert first != file_identity("bilan.pdf", b"%PDF-b")
    assert first != file_identity("autre.pdf", b"%PDF-a")


# --- progress wrapper around the LLM ----------------------------------------------------------


class RecordingLLM(LLMProvider):
    def __init__(self, reply=None, error=None):
        self.reply = reply if reply is not None else LLMResponse(text="ok")
        self.error = error
        self.calls = []

    def complete(self, messages, params=None, tools=None):
        self.calls.append((messages, params, tools))
        if self.error is not None:
            raise self.error
        return self.reply

    def stream(self, messages, params=None):
        raise NotImplementedError


def system(prompt):
    return [{"role": "system", "content": prompt}, {"role": "user", "content": "x"}]


BILAN_PROMPT = next(s["system_prompt"] for s in ACTIVE_SPECIALISTS if s["name"] == "bilan")


@pytest.mark.unit
def test_progress_llm_passes_arguments_unchanged():
    inner = RecordingLLM()
    messages, params, tools = system(BILAN_PROMPT), object(), [{"name": "t"}]
    ProgressLLM(inner, lambda agent, n: None).complete(messages, params=params, tools=tools)
    sent_messages, sent_params, sent_tools = inner.calls[0]
    assert sent_messages is messages and sent_params is params and sent_tools is tools


@pytest.mark.unit
def test_progress_llm_returns_the_response_unchanged():
    reply = LLMResponse(text="réponse")
    assert ProgressLLM(RecordingLLM(reply), lambda agent, n: None).complete(system(BILAN_PROMPT)) is reply


@pytest.mark.unit
def test_progress_llm_lets_the_provider_exception_through_unchanged():
    error = RuntimeError("rate limited")
    with pytest.raises(RuntimeError) as raised:
        ProgressLLM(RecordingLLM(error=error), lambda agent, n: None).complete(system(BILAN_PROMPT))
    assert raised.value is error


@pytest.mark.unit
def test_a_failing_display_never_breaks_the_analysis():
    def broken(agent, n):
        raise RuntimeError("affichage cassé")

    reply = LLMResponse(text="ok")
    inner = RecordingLLM(reply)
    assert ProgressLLM(inner, broken).complete(system(BILAN_PROMPT)) is reply
    assert len(inner.calls) == 1


@pytest.mark.unit
def test_progress_llm_names_the_specialist_the_orchestrator_and_counts_calls():
    seen = []
    llm = ProgressLLM(RecordingLLM(), lambda agent, n: seen.append((agent, n)))
    llm.complete(system(load_orchestrator_prompt()))
    llm.complete(system(BILAN_PROMPT))
    assert seen == [("orchestrateur", 1), ("bilan", 2)]


@pytest.mark.unit
@pytest.mark.parametrize("messages", [system("prompt inconnu"), [], [{"role": "user", "content": "x"}]])
def test_an_unknown_agent_gets_a_generic_label(messages):
    seen = []
    ProgressLLM(RecordingLLM(), lambda agent, n: seen.append(agent)).complete(messages)
    assert seen == [UNKNOWN_AGENT]


@pytest.mark.unit
def test_progress_label_names_the_call_and_the_agent():
    label = progress_label("bilan", 3)
    assert "3" in label and "bilan" in label


# --- example saved analysis (no quota needed) -------------------------------------------------


@pytest.mark.integration
def test_the_fictitious_example_loads_with_loads_analysis():
    example = loads_analysis(EXAMPLE.read_text(encoding="utf-8"))
    assert is_saved(example)
    assert {f.type for f in example.findings} == {"bon", "mauvais", "action"}


@pytest.mark.security
def test_every_finding_of_the_example_is_clearly_fictitious():
    example = loads_analysis(EXAMPLE.read_text(encoding="utf-8"))
    assert example.findings
    assert all(is_fictitious(f) and "fictif" in f.texte.lower() for f in example.findings)
    assert example.fictitious_agents
    assert "fictif" in example.answer.lower()


@pytest.mark.integration
def test_the_example_export_can_be_approved_then_the_report_is_offered():
    example = loads_analysis(EXAMPLE.read_text(encoding="utf-8"))
    assert [p.tool.name for p in example.pending] == ["exporter_rapport"]
    assert report_available(example) is False
    approve(example.state, 0)
    assert report_available(example) is True
