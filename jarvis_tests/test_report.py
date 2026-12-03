"""Lot 2, step 7: Markdown report, downloadable once the human approved the export. No network."""

import importlib

import pytest
from agents.agent import approve
from agents.documents import DocumentInfo
from agents.findings import Finding
from agents.orchestrator import AnalysisResult
from agents.report import REPORT_FILE_NAME, build_report_markdown

ANSWER = "## Ce qui va bien\n- CA en hausse (bilan.pdf, partie 1/1)."


def result_with(**kwargs):
    findings = [
        Finding("bon", "Le CA progresse de 14,2 %.", "bilan.pdf, partie 1/1, compte de résultat",
                chiffre="+14,2 %", formule="(CA N - CA N-1) / CA N-1", agent="bilan"),
        Finding("mauvais", "Un client pèse 45 % du CA.", "annexe FICTIVE (démo)", agent="interne"),
    ]
    return AnalysisResult(answer=ANSWER, findings=findings,
                          documents=[DocumentInfo("bilan.pdf", 2, 1, 4552)], **kwargs)


@pytest.mark.unit
def test_report_contains_the_answer_and_every_finding_with_its_source():
    report = build_report_markdown(result_with())
    assert report.startswith("# ")
    assert ANSWER in report
    assert "Le CA progresse de 14,2 %." in report and "bilan.pdf, partie 1/1, compte de résultat" in report
    assert "+14,2 %" in report and "(CA N - CA N-1) / CA N-1" in report
    assert "Un client pèse 45 % du CA." in report and "annexe FICTIVE (démo)" in report


@pytest.mark.unit
def test_report_lists_the_analysed_documents():
    assert "bilan.pdf (2 pages)" in build_report_markdown(result_with())


@pytest.mark.unit
def test_report_marks_findings_of_agents_with_fictitious_data():
    report = build_report_markdown(result_with(fictitious_agents=["interne"]))
    line = next(line for line in report.splitlines() if "Un client pèse 45 %" in line)
    assert "fictives" in line.lower()
    bilan_line = next(line for line in report.splitlines() if "Le CA progresse" in line)
    assert "fictives" not in bilan_line.lower()
    # no header of its own: the single warning is the « Limites » sentence of the answer (test_limits.py)
    assert "fictives" not in report.split("## Constats et sources")[0].lower()


@pytest.mark.unit
def test_report_of_a_saved_analysis_keeps_the_saved_notice():
    saved = result_with()
    saved.answer = "> **Analyse enregistrée** le 30/11/2026 16:03 : ...\n\n" + ANSWER
    assert "Analyse enregistrée" in build_report_markdown(saved)


@pytest.mark.unit
def test_report_file_name_is_markdown():
    assert REPORT_FILE_NAME.endswith(".md")


# --- synthese: Markdown export, still waiting for human validation -------------------------------------


SYNTHESE = importlib.import_module("agents.specialists.synthese").SPEC


@pytest.mark.unit
def test_synthese_exports_markdown_only():
    export = next(tool for tool in SYNTHESE["tools"] if tool.name == "exporter_rapport")
    assert export.parameters["properties"]["format"]["enum"] == ["markdown"]
    assert export.requires_confirmation is True
    assert "Markdown" in SYNTHESE["system_prompt"]
    assert "PDF" not in SYNTHESE["system_prompt"]


@pytest.mark.integration
def test_an_approved_export_says_the_markdown_report_is_ready_to_download():
    from agents.agent import RunState
    from agents.loop import PendingAction

    export = next(tool for tool in SYNTHESE["tools"] if tool.name == "exporter_rapport")
    state = RunState(pending=[PendingAction("synthese", export, {"format": "markdown"})])
    assert "téléchargement" in approve(state, 0)["statut"]
