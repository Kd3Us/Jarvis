"""Markdown report of an analysis, offered on screen once the user approved the export.

Built in memory from the AnalysisResult (answer, findings with their sources,
documents analysed). Never written to the repo. The fictitious data warning is not
repeated here: it is the « Données fictives » sentence of the « Limites » section that
the code adds to the answer (agents/limits.py), plus the badge of each fictitious finding.

The answer of the orchestrator already has its own titles (« ## Ce qui va bien »...):
the « ## Synthèse » title is then left out, as for an empty answer, so that no title
is ever written without content of its own.
"""

from __future__ import annotations

from agents.orchestrator import AnalysisResult
from agents.readable_text import readable_text

REPORT_FILE_NAME = "rapport_echo.md"

__all__ = ["REPORT_FILE_NAME", "build_report_markdown"]


def _finding_line(finding, fictitious: bool) -> str:
    line = f"- [{finding.agent} / {finding.type}] {finding.texte}"
    if finding.chiffre:
        line += f" Chiffre : {readable_text(finding.chiffre)}."
    if finding.formule:
        line += f" Formule : {finding.formule}."
    line += f" Source : {finding.source}."
    if fictitious:
        line += " **Données FICTIVES (démo).**"
    return line


def _has_own_titles(answer: str) -> bool:
    return any(line.startswith("## ") for line in answer.splitlines())


def build_report_markdown(result: AnalysisResult) -> str:
    lines = ["# Rapport d'analyse Echo", ""]
    if result.documents:
        lines.append("Documents analysés : "
                     + ", ".join(f"{d.name} ({d.pages} pages)" for d in result.documents) + ".")
    answer = result.answer.strip()
    if answer and not _has_own_titles(answer):
        lines += ["", "## Synthèse"]
    if answer:
        lines += ["", answer]
    lines += ["", "## Constats et sources", ""]
    if not result.findings:
        lines.append("Aucun constat enregistré.")
    for finding in result.findings:
        lines.append(_finding_line(finding, finding.agent in result.fictitious_agents))
    return "\n".join(lines) + "\n"
