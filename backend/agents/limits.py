"""« Limites » section of the answer, written by the code from the real state of the analysis.

The orchestrator model no longer writes it, so it cannot claim more (or less) than what
the analysis covered. Fixed sentences, each one only when its condition is true, one per
paragraph (no bullet), in a fixed order; the fictitious data sentence is always the last
line. No condition true: no section at all. A « Limites » block written by the model anyway
is removed by ``drop_model_limits``.

DAT-07, with a normalized balance sheet: schema not followed (balance sheet not used),
``error`` inconsistencies of ``extraction.validation`` (at most ``MAX_INCONSISTENCY_LINES``),
the ``warning`` mismatch of the net income, then the indicators the code could not compute
(one sentence each, or a single one when the unit of the amounts is not read).

BEN-01 (D31): the sentences of the NAF choice (``naf_lines``) take the place of NAF_LINE, which
stays only when the agent proposed the code (``naf_origin``).

DAT-09: every ``error`` inconsistency is also a CTR-02 limit ``balance_sheet_inconsistent``
(``inconsistency_limit``, kept in ``AnalysisResult.limits``, without the cap of the sentences).

BEN-03 (D32): from the sector reading kept by the code (``sector_reading``, never the source written
by the model), when the Benchmark recorded a finding: the local copy used, then data more than
2 years before the year of the analysis. Each sentence is also a CTR-02 limit (``sector_limits``).

BEN-04 (D33): a NAF class absent from the INPI ratios (``RunState.sector_missing``, never a source
failure) gets its own sentence after those of the NAF choice, also a CTR-02 limit ``sector_class_missing``. BEN-02: the
sentence proposes the closest other classes, to type in « Code NAF ».

BEN-07 (D73): the gross margin is compared for the companies that resell goods only. For the others, one sentence says so as soon as the
sector was read, with or without a finding: it may be the reason why there is none. Same CTR-02 code as an absent class: the list of the
codes is part of the project files of the users (CTR-03), which a new one would change.

INT-01 (D36): when the extraction gave no balance sheet, one sentence says why (closed codes of
``services.balance_sheet_reader``), also a CTR-02 limit ``balance_sheet_not_used``. ``split_limits`` takes
the section off an answer: v2 has it in ``limits``, never in ``answer`` (``agents.limits_v2``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from services.naf_neighbours import close_classes, naf_label
from tools.sector_benchmark import ORIGIN_LOCAL_COPY

from agents.completion import MISSING_PHRASES, REASON_PHRASES, known
from agents.findings import Finding, is_fictitious
from agents.naf_choice import NAF_LIMIT_CODES, ORIGIN_AGENT
from agents.sector_date import SectorReading, french_day

LIMITS_TITLE = "## Limites"
BENCHMARK_AGENT = "benchmark"

INCOMPLETE_LINE = ("Analyse incomplète : au moins un agent n'a pas terminé, "
                   "les sections ci-dessus peuvent être partielles.")
SILENT_AGENTS_LINE = "Agents appelés sans constat enregistré : {agents}."
# QUA-02
MISSING_SECTIONS_LINE = ("Réponse incomplète : les sections « Ce qui va bien », « Ce qui va mal » et "
                         "« Quoi faire » n'ont pas toutes été écrites.")
NOT_CALLED_LINE = "Agents non appelés : {agents}."
PARTIAL_AGENT_LINE = "Agent {agent} non terminé{after} : {missing}{reason}."
AFTER_RETRY = " après une relance"
PARTIAL_DEFAULT = "résultat incomplet"
REVENUE_MISSING_LINE = ("Comparaison sectorielle non réalisée : aucun chiffre d'affaires N "
                        "trouvé dans les constats du Bilan.")
NO_SYNTHESIS_LINE = "Synthèse non réalisée : aucune donnée sur l'entreprise analysée."
NAF_LINE = "Code NAF proposé par l'agent Benchmark d'après l'activité du bilan : non officiel."
# BEN-06: after the list of the activities that a code of the NAF 2025 leads to (agents/naf_choice.py)
NAF_CHOSEN_LINE = ("L'agent Benchmark a choisi parmi ces activités d'après celle du bilan : classe {naf} (choix non "
                   "officiel).")
NO_ACTIVITY_LINE = ("Comparaison sectorielle non réalisée : l'activité n'est pas écrite dans le document, l'agent Benchmark ne "
                    "pouvait donc pas choisir parmi ces activités.")
SECTOR_YEAR_LINE = ("Ratios sectoriels de l'exercice {years} (le plus récent retenu dans la source) : "
                    "comparaison indicative.")
# BEN-03
SECTOR_STALE_LINE = ("Ratios sectoriels de l'exercice {year}, antérieurs de plus de 2 ans à l'année de l'analyse : "
                     "comparaison à interpréter avec prudence.")
SECTOR_COPY_LINE = ("Source sectorielle indisponible : ratios lus dans la copie locale du {date} "
                    "(données réelles de data.economie.gouv.fr).")
SECTOR_STALE_CODE = "sector_data_stale"
SECTOR_COPY_CODE = "sector_local_copy"
# BEN-04
SECTOR_CLASS_MISSING_LINE = "Comparaison sectorielle non réalisée : classe NAF {naf} absente des ratios INPI."
SECTOR_CLASS_MISSING_CODE = "sector_class_missing"
# BEN-07
SECTOR_GROSS_MARGIN_LINE = ("Marge brute non comparée au secteur : pour cette activité, les ratios de l'INPI ne la mesurent pas comme "
                            "Echo.")
# BEN-02. « Code NAF » is on the first screen only: the user has to start an analysis again
CLOSE_CLASSES_LINE = " Activités proches à essayer dans « Code NAF », avant une nouvelle analyse : {codes}."

BALANCE_SHEET_INVALID_LINE = ("Les données lues dans le bilan n'ont pas la forme attendue : elles n'ont pas "
                              "été utilisées, aucun indicateur n'a été calculé par le code.")
# INT-01: the extraction gave no balance sheet; reason codes of services.balance_sheet_reader
BALANCE_SHEET_NOT_USED_LINE = ("Tableaux du bilan non exploités ({cause}) : les indicateurs ne sont pas calculés "
                               "par le code, les chiffres viennent de la lecture du document par l'agent Bilan.")
NOT_USED_DEFAULT_CAUSE = "la lecture a échoué"
NOT_USED_CAUSES: dict[str, str] = {
    "scanned_pdf": "PDF sans texte lisible",
    "no_statement_table": "aucun tableau de montants reconnu",
    "model_unavailable": "modèle d'extraction indisponible",
    "model_answer_unreadable": "réponse du modèle d'extraction illisible",
    "invalid_output": "données lues non conformes",
    "no_computable_indicator": "aucun indicateur calculable avec les lignes lues",
    "read_failed": NOT_USED_DEFAULT_CAUSE,
}
BALANCE_SHEET_NOT_USED_CODE = "balance_sheet_not_used"
INCONSISTENCY_PREFIX = "Incohérence du bilan : "
CHECK_WARNING_PREFIX = "Point à vérifier dans le bilan : "
INDICATORS_UNIT_LINE = ("Aucun indicateur calculé : l'unité des montants du bilan n'est pas lue "
                        "avec certitude, aucun montant ne peut servir à un calcul.")
MAX_INCONSISTENCY_LINES = 5

# CTR-02 $defs/limit codes (docs/schemas/analysis_v2.schema.json)
INCONSISTENCY_CODE = "balance_sheet_inconsistent"
NOT_COMPUTABLE_CODE = "indicator_not_computable"
LIMIT_CODES: tuple[str, ...] = (
    "incomplete", "silent_agents", "revenue_missing", "no_synthesis", "naf_unofficial",
    "sector_year", "fictitious_data", NOT_COMPUTABLE_CODE, INCONSISTENCY_CODE,
    *NAF_LIMIT_CODES,   # BEN-01, added at the end
    SECTOR_STALE_CODE, SECTOR_COPY_CODE,   # BEN-03, added at the end
    SECTOR_CLASS_MISSING_CODE,             # BEN-04, added at the end
    BALANCE_SHEET_NOT_USED_CODE,           # INT-01, added at the end
)

_EXERCICE = re.compile(r"\bexercice ([0-9]{4})\b")
_NAF_CLASS = re.compile(r"\bclasse NAF ([0-9]{2})([0-9]{2})\b")
# A line that opens a « Limites » block of the model: « Limites : … », « ## Limites », « - Limites … »
_MODEL_LIMITS = re.compile(r"^\s*(?:#+\s*|[-*]\s*)?(?:\*\*)?Limites\b", re.IGNORECASE)


def fictitious_line(agents: list[str]) -> str:
    """Last line of the answer when agents with fictitious data were called."""
    return (f"Données fictives : les constats des agents {', '.join(agents)} viennent de données "
            "de démonstration, pas de l'entreprise analysée.")


def partial_agent_line(agent: str, missing: tuple[str, ...] | list[str], reason: str,
                       retried: bool = False) -> str:
    """Sentence of a specialist left incomplete (QUA-02): what is missing and why, from closed
    codes only (an unknown code is dropped), and « après une relance » when it got its retry.
    ``agent`` is a declared specialist name."""
    phrases = [MISSING_PHRASES[code] for code in known(missing, MISSING_PHRASES)]
    cause = f" ({REASON_PHRASES[reason]})" if reason in REASON_PHRASES else ""
    return PARTIAL_AGENT_LINE.format(agent=agent, after=AFTER_RETRY if retried else "",
                                     missing=" ; ".join(phrases) or PARTIAL_DEFAULT, reason=cause)


def more_inconsistencies_line(count: int) -> str:
    """Sentence for the inconsistencies left out after ``MAX_INCONSISTENCY_LINES``."""
    return f"Et {count} autre{'s' if count > 1 else ''} incohérence{'s' if count > 1 else ''} du bilan."


def inconsistency_limit(anomaly: dict[str, Any]) -> dict[str, Any]:
    """CTR-02 limit of an ``error`` anomaly of ``extraction.validation``: the sentence of
    « Limites » and the CTR-01 line it names."""
    limit: dict[str, Any] = {"code": INCONSISTENCY_CODE, "text": INCONSISTENCY_PREFIX + anomaly["message"]}
    if anomaly.get("field"):
        limit["fields"] = [anomaly["field"]]
    return limit


@dataclass
class AnalysisLimits:
    """Facts read from the state of the analysis; ``limits_section`` turns them into sentences."""

    incomplete: bool = False
    silent_agents: list[str] = field(default_factory=list)      # called, no finding recorded
    revenue_missing: bool = False                               # benchmark ran without CA N
    synthesis_impossible: bool = False
    fictitious_agents: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    balance_sheet_invalid: bool = False                         # DAT-07: schema not followed
    inconsistencies: list[str] = field(default_factory=list)    # messages of the error anomalies
    check_warnings: list[str] = field(default_factory=list)     # messages of the warning mismatches
    indicator_lines: list[str] = field(default_factory=list)    # not computable indicators
    # QUA-02: answer without the three sections; (agent, missing codes, reason) of the specialists
    # left incomplete; specialists the orchestrator never called
    missing_sections: bool = False
    # (agent, missing, reason) or (agent, missing, reason, retried)
    partial_agents: list[tuple] = field(default_factory=list)
    not_called: list[str] = field(default_factory=list)
    # BEN-01: origin of the NAF code (agents/naf_choice.py) and the sentences of that choice.
    # NAF_LINE only when the agent proposed the code.
    naf_origin: str = ORIGIN_AGENT
    naf_lines: list[str] = field(default_factory=list)
    # BEN-06: classes of the only activities that the agent could choose, and whether it had nothing to choose with
    naf_classes: tuple[str, ...] = ()
    no_activity: bool = False
    # BEN-03: last successful sector reading of the Benchmark (RunState.sector_readings)
    sector_reading: SectorReading | None = None
    # BEN-04: NAF class of the Benchmark absent from the INPI ratios (RunState.sector_missing)
    sector_class_missing: str | None = None
    # INT-01: why the extraction gave no balance sheet (closed code), "" when it did or was not run
    balance_sheet_reason: str = ""


def _benchmark_findings(findings: list[Finding]) -> list[Finding]:
    return [f for f in findings if f.agent == BENCHMARK_AGENT and not is_fictitious(f)]


def _sector_years(findings: list[Finding]) -> list[str]:
    """Exercices of the sector ratios, read in the sources of the Benchmark findings."""
    return sorted({year for f in findings for year in _EXERCICE.findall(f.source)})


def sector_limits(reading: SectorReading | None) -> list[dict[str, str]]:
    """CTR-02 limits of a sector reading: local copy used, then stale data."""
    if reading is None:
        return []
    found = []
    if reading.origin == ORIGIN_LOCAL_COPY:
        found.append({"code": SECTOR_COPY_CODE, "text": SECTOR_COPY_LINE.format(date=french_day(reading.retrieved_at))})
    if reading.stale:
        found.append({"code": SECTOR_STALE_CODE, "text": SECTOR_STALE_LINE.format(year=reading.data_year)})
    return found


def class_missing_limits(limits: AnalysisLimits) -> list[dict[str, str]]:
    """CTR-02 limit of a NAF class absent from the INPI ratios (BEN-04), with the codes of the closest other classes
    (BEN-02): the user can type one and start again. Echo never compares with another activity by itself."""
    if not limits.sector_class_missing:
        return []
    close = [f"{code} ({naf_label(code).replace(' (commerce interentreprises)', '')})"      # a code alone says nothing
             for code in close_classes(limits.sector_class_missing)]
    return [{"code": SECTOR_CLASS_MISSING_CODE,
             "text": SECTOR_CLASS_MISSING_LINE.format(naf=limits.sector_class_missing)
             + (CLOSE_CLASSES_LINE.format(codes=" ; ".join(close)) if close else "")}]


def not_used_limits(limits: AnalysisLimits) -> list[dict[str, str]]:
    """CTR-02 limit of a balance sheet the extraction could not give (INT-01)."""
    if not limits.balance_sheet_reason:
        return []
    cause = NOT_USED_CAUSES.get(limits.balance_sheet_reason, NOT_USED_DEFAULT_CAUSE)
    return [{"code": BALANCE_SHEET_NOT_USED_CODE, "text": BALANCE_SHEET_NOT_USED_LINE.format(cause=cause)}]


def analysis_sector_limits(limits: AnalysisLimits) -> list[dict[str, str]]:
    """The gross margin that is not compared (BEN-07), whatever was recorded, then ``sector_limits``, only when the Benchmark recorded
    a (non fictitious) finding."""
    reading, found = limits.sector_reading, []
    if reading is not None and not reading.gross_margin:
        found.append({"code": SECTOR_CLASS_MISSING_CODE, "text": SECTOR_GROSS_MARGIN_LINE})
    return found + (sector_limits(reading) if _benchmark_findings(limits.findings) else [])


def _agent_naf_line(findings: list[Finding], classes: tuple[str, ...]) -> str:
    """BEN-06: the class that the agent took in the table of the Insee, read in the sources of its findings. The usual
    sentence when there was no table, or when a source names another class (written by the model without a balance sheet)."""
    taken = {f"{division}.{rest}" for f in findings for division, rest in _NAF_CLASS.findall(f.source)}
    return NAF_CHOSEN_LINE.format(naf=" et ".join(sorted(taken))) if taken and taken <= set(classes) else NAF_LINE


def limits_sentences(limits: AnalysisLimits) -> list[str]:
    sentences = []
    if limits.incomplete:
        sentences.append(INCOMPLETE_LINE)
    if limits.missing_sections:
        sentences.append(MISSING_SECTIONS_LINE)
    sentences += [partial_agent_line(*partial) for partial in limits.partial_agents]
    if limits.silent_agents:
        sentences.append(SILENT_AGENTS_LINE.format(agents=", ".join(limits.silent_agents)))
    if limits.not_called:
        sentences.append(NOT_CALLED_LINE.format(agents=", ".join(limits.not_called)))
    if limits.revenue_missing:
        sentences.append(REVENUE_MISSING_LINE)
    if limits.synthesis_impossible:
        sentences.append(NO_SYNTHESIS_LINE)
    sentences.extend(_balance_sheet_sentences(limits))
    benchmark = _benchmark_findings(limits.findings)
    sentences.extend(limits.naf_lines)
    if benchmark and limits.naf_origin == ORIGIN_AGENT:
        sentences.append(_agent_naf_line(benchmark, limits.naf_classes))
    if limits.no_activity:
        sentences.append(NO_ACTIVITY_LINE)
    sentences += [limit["text"] for limit in class_missing_limits(limits)]
    years = _sector_years(benchmark)
    if years:
        sentences.append(SECTOR_YEAR_LINE.format(years=", ".join(years)))
    sentences += [limit["text"] for limit in analysis_sector_limits(limits)]
    if limits.fictitious_agents:
        sentences.append(fictitious_line(limits.fictitious_agents))   # always the last line
    return sentences


def _balance_sheet_sentences(limits: AnalysisLimits) -> list[str]:
    sentences = [BALANCE_SHEET_INVALID_LINE] if limits.balance_sheet_invalid else []
    sentences += [limit["text"] for limit in not_used_limits(limits)]
    shown = limits.inconsistencies[:MAX_INCONSISTENCY_LINES]
    sentences += [INCONSISTENCY_PREFIX + message for message in shown]
    if len(limits.inconsistencies) > len(shown):
        sentences.append(more_inconsistencies_line(len(limits.inconsistencies) - len(shown)))
    sentences += [CHECK_WARNING_PREFIX + message for message in limits.check_warnings]
    return sentences + limits.indicator_lines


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


def split_limits(answer: str) -> tuple[str, list[str]]:
    """The answer without the section of the code, and its sentences (``add_limits`` in reverse).

    The section is the last ``LIMITS_TITLE`` with no title after it, one sentence per paragraph (« - » in
    an older saved analysis), as the screen reads it (frontend/src/report/model.ts). None: ``[]``."""
    lines = answer.splitlines()
    starts = [index for index, line in enumerate(lines) if line.rstrip() == LIMITS_TITLE]
    if not starts or any(line.startswith("#") for line in lines[starts[-1] + 1:]):
        return answer, []
    sentences = [re.sub(r"^[-*]\s+", "", line.strip()) for line in lines[starts[-1] + 1:]]
    return "\n".join(lines[:starts[-1]]).rstrip(), [sentence for sentence in sentences if sentence]


def add_limits(answer: str, limits: AnalysisLimits) -> str:
    """The answer, its model « Limites » block removed, followed by the section of the code."""
    answer = drop_model_limits(answer)
    section = limits_section(limits)
    if not section:
        return answer
    return f"{answer}\n\n{section}" if answer.strip() else section


__all__ = [
    "BALANCE_SHEET_INVALID_LINE",
    "BALANCE_SHEET_NOT_USED_CODE",
    "BALANCE_SHEET_NOT_USED_LINE",
    "CHECK_WARNING_PREFIX",
    "INCOMPLETE_LINE",
    "INCONSISTENCY_CODE",
    "INCONSISTENCY_PREFIX",
    "INDICATORS_UNIT_LINE",
    "LIMITS_TITLE",
    "LIMIT_CODES",
    "MAX_INCONSISTENCY_LINES",
    "MISSING_SECTIONS_LINE",
    "NAF_CHOSEN_LINE",
    "NAF_LINE",
    "NOT_CALLED_LINE",
    "NOT_COMPUTABLE_CODE",
    "NOT_USED_CAUSES",
    "NO_ACTIVITY_LINE",
    "NO_SYNTHESIS_LINE",
    "REVENUE_MISSING_LINE",
    "SECTOR_CLASS_MISSING_CODE",
    "SECTOR_CLASS_MISSING_LINE",
    "SECTOR_COPY_CODE",
    "SECTOR_COPY_LINE",
    "SECTOR_GROSS_MARGIN_LINE",
    "SECTOR_STALE_CODE",
    "SECTOR_STALE_LINE",
    "SECTOR_YEAR_LINE",
    "SILENT_AGENTS_LINE",
    "AnalysisLimits",
    "add_limits",
    "analysis_sector_limits",
    "class_missing_limits",
    "drop_model_limits",
    "fictitious_line",
    "inconsistency_limit",
    "limits_section",
    "limits_sentences",
    "more_inconsistencies_line",
    "not_used_limits",
    "partial_agent_line",
    "sector_limits",
    "split_limits",
]
