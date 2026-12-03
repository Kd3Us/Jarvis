"""« Limites » section of the answer, written by the code from the real state of the analysis.

The orchestrator model no longer writes it, so it cannot claim more (or less) than what
the analysis covered. Fixed sentences, each one only when its condition is true, one per
paragraph (no bullet), in a fixed order; the fictitious data sentence is always the last
line. No condition true: no section at all. A « Limites » block written by the model anyway
is removed by ``drop_model_limits``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from agents.findings import Finding, is_fictitious

LIMITS_TITLE = "## Limites"
BENCHMARK_AGENT = "benchmark"

INCOMPLETE_LINE = ("Analyse incomplète : au moins un agent n'a pas terminé, "
                   "les sections ci-dessus peuvent être partielles.")
SILENT_AGENTS_LINE = "Agents appelés sans constat enregistré : {agents}."
REVENUE_MISSING_LINE = ("Comparaison sectorielle non réalisée : aucun chiffre d'affaires N "
                        "trouvé dans les constats du Bilan.")
NO_SYNTHESIS_LINE = "Synthèse non réalisée : aucune donnée sur l'entreprise analysée."
NAF_LINE = "Code NAF proposé par l'agent Benchmark d'après l'activité du bilan : non officiel."
SECTOR_YEAR_LINE = ("Ratios sectoriels de l'exercice {years} (le plus récent retenu dans la source) : "
                    "comparaison indicative.")

_EXERCICE = re.compile(r"\bexercice ([0-9]{4})\b")
# A line that opens a « Limites » block of the model: « Limites : … », « ## Limites », « - Limites … »
_MODEL_LIMITS = re.compile(r"^\s*(?:#+\s*|[-*]\s*)?(?:\*\*)?Limites\b", re.IGNORECASE)


def fictitious_line(agents: list[str]) -> str:
    """Last line of the answer when agents with fictitious data were called."""
    return (f"Données fictives : les constats des agents {', '.join(agents)} viennent de données "
            "de démonstration, pas de l'entreprise analysée.")


@dataclass
class AnalysisLimits:
    """Facts read from the state of the analysis; ``limits_section`` turns them into sentences."""

    incomplete: bool = False
    silent_agents: list[str] = field(default_factory=list)      # called, no finding recorded
    revenue_missing: bool = False                               # benchmark ran without CA N
    synthesis_impossible: bool = False
    fictitious_agents: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)


def _benchmark_findings(findings: list[Finding]) -> list[Finding]:
    return [f for f in findings if f.agent == BENCHMARK_AGENT and not is_fictitious(f)]


def _sector_years(findings: list[Finding]) -> list[str]:
    """Exercices of the sector ratios, read in the sources of the Benchmark findings."""
    return sorted({year for f in findings for year in _EXERCICE.findall(f.source)})


def limits_sentences(limits: AnalysisLimits) -> list[str]:
    sentences = []
    if limits.incomplete:
        sentences.append(INCOMPLETE_LINE)
    if limits.silent_agents:
        sentences.append(SILENT_AGENTS_LINE.format(agents=", ".join(limits.silent_agents)))
    if limits.revenue_missing:
        sentences.append(REVENUE_MISSING_LINE)
    if limits.synthesis_impossible:
        sentences.append(NO_SYNTHESIS_LINE)
    benchmark = _benchmark_findings(limits.findings)
    if benchmark:
        sentences.append(NAF_LINE)
    years = _sector_years(benchmark)
    if years:
        sentences.append(SECTOR_YEAR_LINE.format(years=", ".join(years)))
    if limits.fictitious_agents:
        sentences.append(fictitious_line(limits.fictitious_agents))   # always the last line
    return sentences


def limits_section(limits: AnalysisLimits) -> str:
    """``## Limites`` then one sentence per paragraph; empty string when nothing applies."""
    sentences = limits_sentences(limits)
    return "\n\n".join([LIMITS_TITLE, *sentences]) if sentences else ""


def drop_model_limits(answer: str) -> str:
    """The answer without any « Limites » block of the model (from its first line to the end)."""
    lines = answer.splitlines()
    for index, line in enumerate(lines):
        if _MODEL_LIMITS.match(line):
            return "\n".join(lines[:index]).rstrip()
    return answer


def add_limits(answer: str, limits: AnalysisLimits) -> str:
    """The answer, its model « Limites » block removed, followed by the section of the code."""
    answer = drop_model_limits(answer)
    section = limits_section(limits)
    if not section:
        return answer
    return f"{answer}\n\n{section}" if answer.strip() else section


__all__ = [
    "INCOMPLETE_LINE",
    "LIMITS_TITLE",
    "NAF_LINE",
    "NO_SYNTHESIS_LINE",
    "REVENUE_MISSING_LINE",
    "SECTOR_YEAR_LINE",
    "SILENT_AGENTS_LINE",
    "AnalysisLimits",
    "add_limits",
    "drop_model_limits",
    "fictitious_line",
    "limits_section",
    "limits_sentences",
]
