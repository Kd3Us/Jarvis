"""What an action may not say (UX-13, D69). The Synthèse writes the actions; their figures are those of the findings.

- **No formula of its own**: the calculation is in the finding. In a real report, the agent had written one on 360 days next to figures
  that the code had counted on 365.
- **No calculation on 360 days** in its sentence either.
- **Nothing about the comparison with the sector**: it stays in the findings. In the same report, an action aimed at the median, then
  asked to set this reference aside.

The code rewrites no sentence: ``allowed_actions`` leaves out the action that breaks a rule, alone, and says why. The Synthèse reads it
with the result of its call and can send another one. The final answer has its own « Quoi faire », written by the orchestrator:
when it breaks a rule, ``with_recorded_actions`` puts the recorded actions there.

Words cannot cover every way to say it. What comes first is what the Synthèse reads: neither the comparison nor its mission gives it a
figure (``agents.orchestrator``), so that there is no median to copy.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Iterable, Mapping
from typing import Any

from agents.calculator_tool import Inputs
from agents.findings import ACTION_TYPE, Finding
from agents.sector_comparison import compare, without_reserve
from agents.text_numbers import PERCENT, POINTS, find_numbers

Figures = Collection[tuple[str, float]]   # (unit, number without its sign)

YEAR_REASON = "une action ne compte pas sur 360 jours, Echo compte sur 365 : n'écris pas le calcul, il est dans le constat"
SECTOR_REASON = ("une action ne vise ni ne cite la médiane du secteur : la comparaison reste dans les constats. Prends un objectif dans "
                 "les chiffres de l'entreprise, par exemple ceux de l'exercice précédent")
OTHERS_RECORDED = "Les autres constats de cet appel sont enregistrés : ne les renvoie pas."
_START = 60   # characters of the action shown to the agent, enough to tell it from the others

# 360 beside an operation, or as the days of a year. « 12 × 360 cartons » and « 360 jours × 3 » count something else
_ON_360_DAYS = re.compile(
    r"(?:[×÷/✕·∗]|(?<!\*)\*|\bx|\btimes|\bfois|\b(?:multipli|divis)\w* par) ?360(?= ?(?:$|[^\w\s€%.,°]|[.,](?!\d)|jours?\b|j\b))"
    r"|(?<![\d.,])(?<!\d )360 ?(?:jours? ?)?(?:[×*]|x\b) ?(?=[^\W\d]|\()"
    r"|\b(?:base|années?|calcul\w*|méthode)(?: commerciale)?(?: de| sur| en){0,2} 360 jours|\bbase 360\b(?! [^\W\d])|\b360 jours ?(?:/|par) ?an\b",
    re.IGNORECASE)

# The company has medians and quartiles of its own: they are taken out first
_OWN = r"(?:délais?|retards?|paiements?|règlements?|encours|commandes?|paniers?|ventes?|stocks?|factures?|clients?|produits?|chiffre d['’]affaires)"
_OWN_STATISTICS = re.compile(rf"\b{_OWN} médian\w*|\b(?:médian\w*|quartiles?|quart(?: le plus \w+| inférieur)?) (?:des?|du) {_OWN}\b", re.IGNORECASE)
# Words of the comparison alone. « Le niveau du secteur » is one of them whatever follows (« sous deux ans », « alimentaire »)
_LEVEL = (r"\b(?:niveaux?|moyennes?|rentabilités?|performances?)"
          r"(?: (?:de |des |d['’])?(?:marges?|rentabilité|performance|exploitation|brute|nette|moyennes?|entreprises)){0,4}")
# The word with nothing that names another one: « le secteur frais » or « le secteur bancaire » are something else
_ALONE = (r"secteur(?= ?(?:$|[^\w\s])| (?:sur|pour|en|et|ou|dans|à|au|avec|par|via|puis|avant|après|dès|"
          r"sans|comme|afin|soit|(?-i:est)|INPI|NAF)\b| d['’](?:ici|activité)\b)")
_COMPARISON = re.compile(
    r"\bm[ée]dian|quartile|\bquart (?:le plus|inférieur|des entreprises|du secteur)|\b(?:classe|code) NAF\b"
    r"|\b(?:ratios?|références?|repères?|données) (?:de l['’])?INPI\b"
    rf"|{_LEVEL} (?:du|de (?:ce|son|votre|notre)) secteur\b"
    r"|\b(?:align\w+|écarts?|retard)(?: \w+){0,3} marges?(?: \w+){0,2} (?:sur|avec) le secteur\b"
    rf"|\b(?:rapproche\w* du|(?:rattrape|rejoin|égale|dépasse)\w* le|cale\w* sur le|(?:écarts?|retard)(?: \w+){{0,4}} (?:sur|avec) le|écarts? au) {_ALONE}"
    r"|\b(?:comparaison|référence|moyenne|donnée|écart|distribution)s?(?: \w+)? sectoriel"
    r"|\b(?:entreprises|sociétés|grossistes)(?: \w+)? (?:comparables|similaires)", re.IGNORECASE)
# The sector itself, beside what is compared
_THE_SECTOR = re.compile(
    rf"\b(?:le|du|au|ce|son|mon|votre|notre|leur|même) {_ALONE}|\bsectoriel|\b(?:la|de) (?:branche|profession)\b|\bpairs\b", re.IGNORECASE)
_COMPARED = re.compile(r"\bmarges?\b|\brentab|\brésultat|\bperformance|\bratios?\b|\btaux\b|\balign", re.IGNORECASE)
_PURPOSE = re.compile(r" (?:pour |afin de |afin d['’])(?=\w+(?:er|ir|re)\b)", re.IGNORECASE)
_SENTENCE_END = re.compile(r"[.;!?](?= |$)")

ACTIONS_TITLE = "## Quoi faire"
NO_POINT = "Aucun constat sourcé."   # what the prompt asks for in an empty section
_MEDIAN = re.compile(r"\bm[ée]dian|quartile", re.IGNORECASE)   # no source is named so
_TITLE = re.compile(r"\s*#{1,2}\s")
_BRACKETS = re.compile(r"\([^()]*\)")


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _plain(text: str) -> str:
    """One line, without the marks of Markdown."""
    return _one_line(unicodedata.normalize("NFC", re.sub(r"[*_`]", "", text)))


def counts_360_days(text: str) -> bool:
    return _ON_360_DAYS.search(_one_line(text)) is not None


def sector_figures(outputs: Mapping[str, Any], findings: Iterable[Finding], balance_sheet: dict[str, Any] | None,
                   blocked: Inputs | None) -> Figures:
    """The figures of the comparison: the median of each ratio and the gap with it. One that is also a figure of the company, in the
    finding of another agent, is not there: nothing tells which of the two an action means. ``outputs``: agent name -> its reading."""
    medians = [quantiles.get("q50") for output in outputs.values() for name, quantiles in output["indicateurs"].items()
               if name.endswith("_pct") and isinstance(quantiles, dict)]
    figures = {(PERCENT, float(f"{median:.2f}")) for median in medians if isinstance(median, int | float)}
    if balance_sheet is not None:
        figures |= {(POINTS, abs(line.gap)) for output in outputs.values() for line in compare(output, balance_sheet, blocked)}
    return figures - {(number.unit, abs(number.value)) for finding in findings if finding.agent not in outputs
                      for number in find_numbers(f"{finding.texte} ; {finding.chiffre}")}


def _quotes(text: str, figures: Figures) -> bool:
    return any((number.unit, abs(number.value)) in figures for number in find_numbers(text))


def _compares(sentence: str) -> bool:
    """A margin and the sector, one said of the other. « Une centrale d'achat du secteur pour redresser la marge » compares nothing."""
    said, *purpose = _PURPOSE.split(sentence, maxsplit=1)
    return any(_THE_SECTOR.search(place) and _COMPARED.search(part) for place, part in [(sentence, said), *zip(purpose, purpose, strict=True)])


def speaks_of_the_sector(text: str, figures: Figures = ()) -> bool:
    """``text`` compares with the sector: its words, or one of ``figures`` (« porter la marge nette à 3,13 % »)."""
    said = _OWN_STATISTICS.sub("", _plain(text))
    return _COMPARISON.search(said) is not None or _quotes(text, figures) or any(map(_compares, _SENTENCE_END.split(said)))


def _start(text: str) -> str:
    return text if len(text) <= _START else text[:_START].rstrip() + "…"


def allowed_actions(findings: list[Finding], figures: Figures) -> tuple[list[Finding], str]:
    """The findings to record, and why the others are not (empty: nothing left out). Only the actions are read.

    The formula written by a model is removed (the code gives an ``indicator_id`` to those it writes). So is a ``chiffre`` that
    breaks a rule: the action stays."""
    kept: list[Finding] = []
    refused: dict[str, list[str]] = {}
    for finding in findings:
        if finding.type == ACTION_TYPE:
            said = without_reserve(finding.texte)
            reason = SECTOR_REASON if speaks_of_the_sector(said, figures) else YEAR_REASON if counts_360_days(said) else ""
            if reason:
                refused.setdefault(reason, []).append(f"« {_start(said)} »")
                continue
            if not finding.indicator_id:
                finding.formule = ""
            if speaks_of_the_sector(finding.chiffre, figures) or counts_360_days(finding.chiffre):
                finding.chiffre = ""
        kept.append(finding)
    why = [f"Non enregistré : {', '.join(texts)} ; {reason}." for reason, texts in refused.items()]
    return kept, " ".join([*why, OTHERS_RECORDED] if why and kept else why)


def with_recorded_actions(answer: str, actions: list[tuple[str, str]], figures: Figures) -> str:
    """``answer``, with ``actions`` (sentence, source) in « Quoi faire » when what the orchestrator wrote there breaks a rule.

    The words between brackets are most often those of a source, where « ratios par secteur » is right: only a median is looked for."""
    lines = answer.split("\n")
    titles = [i for i, line in enumerate(lines) if _TITLE.match(line)]
    first = next((i + 1 for i in titles if lines[i].lstrip().startswith(ACTIONS_TITLE)), None)
    if first is None:
        return answer
    last = next((i for i in titles if i >= first), len(lines))
    section = "\n".join(lines[first:last])
    said = _BRACKETS.sub(" ", _BRACKETS.sub(" ", section))
    if not (counts_360_days(section) or _quotes(section, figures) or _MEDIAN.search(_plain(section)) or _THE_SECTOR.search(_plain(said))
            or speaks_of_the_sector(said)):
        return answer
    points = [f"- {_one_line(sentence).rstrip(' .')} ({_one_line(source)})." for sentence, source in actions]
    return "\n".join([*lines[:first], *(points or [NO_POINT]), *([""] if lines[last:] else []), *lines[last:]])


__all__ = [
    "SECTOR_REASON",
    "YEAR_REASON",
    "allowed_actions",
    "counts_360_days",
    "sector_figures",
    "speaks_of_the_sector",
    "with_recorded_actions",
]
