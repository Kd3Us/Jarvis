"""Lot 2, step 6: what the analysis screen shows, as pure functions (no Streamlit). No network."""

import pytest
from agents.agent import RunState, approve, reject
from agents.documents import DOCUMENT_ERROR_CODE
from agents.findings import Finding
from agents.loop import PendingAction, TraceStep
from agents.orchestrator import AnalysisResult
from analysis_view import (
    error_text,
    fictitious_notice,
    finding_rows,
    is_saved,
    pending_rows,
    report_available,
    trace_rows,
    uploads_to_documents,
)
from pdf_samples import make_text_pdf
from test_agents_orchestrator import export_tool

FINDINGS = [
    Finding("bon", "CA +14,2 %.", "bilan.pdf, partie 1/1", chiffre="+14,2 %", formule="(N - N-1) / N-1",
            agent="bilan"),
    Finding("mauvais", "Client Alpha à 45 %.", "annexe FICTIVE (démo)", agent="interne"),
]


def result(**kwargs):
    state = kwargs.pop("state", RunState(findings=list(FINDINGS)))
    return AnalysisResult(answer=kwargs.pop("answer", "## Ce qui va bien"), findings=state.findings,
                          trace=state.trace, pending=state.pending, state=state, **kwargs)


@pytest.mark.unit
def test_finding_rows_show_agent_type_text_figure_formula_and_source():
    rows = finding_rows(result())
    assert rows[0] == {"Agent": "bilan", "Type": "bon", "Constat": "CA +14,2 %.", "Chiffre": "+14,2 %",
                       "Formule": "(N - N-1) / N-1", "Source": "bilan.pdf, partie 1/1", "Données": "déposées"}


@pytest.mark.unit
def test_findings_of_fictitious_agents_are_marked():
    rows = finding_rows(result(fictitious_agents=["interne"]))
    assert rows[1]["Données"] == "FICTIVES (démo)"
    assert rows[0]["Données"] == "déposées"


@pytest.mark.unit
def test_fictitious_notice_names_the_agents_and_says_it_is_not_the_analysed_company():
    notice = fictitious_notice(result(fictitious_agents=["interne", "benchmark"]))
    assert "interne" in notice and "benchmark" in notice
    assert "fictives" in notice.lower()
    assert "pas" in notice and "entreprise" in notice
    assert fictitious_notice(result()) is None


@pytest.mark.unit
def test_trace_rows_show_agent_event_tool_arguments_and_duration():
    state = RunState(trace=[TraceStep("bilan", "ok", "lire_document", {"nom": "bilan.pdf", "partie": 1}, 3)])
    assert trace_rows(result(state=state)) == [
        {"Agent": "bilan", "Événement": "ok", "Outil": "lire_document",
         "Arguments": '{"nom": "bilan.pdf", "partie": 1}', "Durée (ms)": 3}]


@pytest.mark.unit
def test_pending_rows_follow_approve_and_reject():
    exports: list[str] = []
    tool = export_tool(exports)
    state = RunState(pending=[PendingAction("synthese", tool, {"format": "markdown"}),
                              PendingAction("synthese", tool, {"format": "markdown"})])
    shown = result(state=state)
    assert [row["Statut"] for row in pending_rows(shown)] == ["en attente", "en attente"]
    assert report_available(shown) is False

    approve(state, 0)
    reject(state, 1)
    assert [row["Statut"] for row in pending_rows(shown)] == ["approuvée", "rejetée"]
    assert pending_rows(shown)[0]["Outil"] == "exporter_rapport"
    assert report_available(shown) is True


@pytest.mark.unit
def test_saved_analysis_is_recognised_from_its_notice():
    assert is_saved(result(answer="> **Analyse enregistrée** le 30/11/2026 : ...\n\n## Ce qui va bien"))
    assert not is_saved(result())


@pytest.mark.unit
def test_error_text_is_the_readable_answer_only_when_there_is_an_error():
    assert error_text(result()) is None
    refused = result(answer="Le fichier « gros.pdf » fait 6.0 Mo : la limite est de 5 Mo.",
                     error_code=DOCUMENT_ERROR_CODE, incomplete=True)
    assert error_text(refused) == "Le fichier « gros.pdf » fait 6.0 Mo : la limite est de 5 Mo."


@pytest.mark.unit
def test_uploads_are_checked_at_once_with_readable_errors():
    good = make_text_pdf([["Bilan fictif", "Disponibilités 157 750"]])
    documents, errors = uploads_to_documents([("bilan.pdf", good), ("photo.png", b"\x89PNG pas un pdf")])
    assert documents == {"bilan.pdf": good}
    assert len(errors) == 1 and "photo.png" in errors[0] and "n'est pas un PDF" in errors[0]
