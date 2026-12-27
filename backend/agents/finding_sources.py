"""Typed sources of the findings (DAT-08), set by the code from the register of evidence.

``attach_sources`` runs when ``enregistrer_constats`` records a batch, for every agent:

- a finding with a structured value cites the sources of its inputs, then those of the numbers of
  its text; never ``none``;
- a finding without structured value cites the sources of the numbers of its text; a Bilan action
  without any number keeps the sources of the indicator it targets; otherwise one ``none`` with
  its reason;
- ``text_numbers``: each number of the text, with the indexes of its sources in ``sources``, or a
  ``no_source`` / ``ambiguous`` marker and its reason. A number never found is attributed to nothing.

The model's ``source`` text stays v1 and is never read here. With a normalized balance sheet, the v1
``source`` of a Bilan action is rewritten from the same evidence (labels of the numbers it quotes,
never a number that was not found).

``sources_v2`` / ``text_numbers_v2`` serve a finding recorded without register (before DAT-08 or
built outside the findings tool): the sources of its inputs, else ``none``; every number marked.
"""

from __future__ import annotations

from typing import Any

from agents.evidence import (
    SOURCED,
    Evidence,
    NumberMatch,
    indicator_evidence,
    indicator_sources,
    match_numbers,
    unique,
)
from agents.findings import ACTION_TYPE, Finding
from agents.indicator_findings import action_source
from agents.text_numbers import find_numbers

NO_NUMBER_REASON = "Constat sans chiffre : aucune donnée citée."
NO_MATCH_REASON = "Aucun chiffre du texte ne correspond à une donnée lue par le code."
NO_REGISTER_SOURCE_REASON = "Constat enregistré sans registre des preuves (avant DAT-08) : sources inconnues."
NO_REGISTER_NUMBER_REASON = "Constat enregistré sans registre des preuves (avant DAT-08) : chiffre non vérifié."


def _text_number(match: NumberMatch, sources: list[dict[str, Any]]) -> dict[str, Any]:
    number = match.number
    sourced = match.status == SOURCED
    return {"text": number.text, "start": number.start, "end": number.end, "value": number.value,
            "unit": number.unit, "status": match.status,
            "source_refs": [sources.index(s) for s in match.sources] if sourced else [],
            "reason": None if sourced else match.reason}


def _sources(finding: Finding, matches: list[NumberMatch], balance_sheet: dict[str, Any] | None) -> list[dict]:
    # BEN-04: sources set by a builder of the code (sector ratio, balance sheet lines) come first
    preset = [s for s in finding.sources if s.get("type") != "none"]
    sources = unique(i["source"] for i in finding.inputs) if finding.value is not None else []
    sources = unique([*preset, *sources, *(s for m in matches if m.status == SOURCED for s in m.sources)])
    if sources:
        return sources
    if finding.type == ACTION_TYPE and finding.indicator_id and not matches and balance_sheet is not None:
        sources = indicator_sources(finding.indicator_id, balance_sheet)
    if sources:
        return sources
    return [{"type": "none", "reason": NO_MATCH_REASON if matches else NO_NUMBER_REASON}]


def _labels(matches: list[NumberMatch]) -> list[tuple[str, str | None, int]]:
    """(label, period, page) of the balance sheet lines behind the sourced numbers, in order."""
    labels: list[tuple[str, str | None, int]] = []
    for match in matches:
        if match.status != SOURCED:
            continue
        for evidence in match.evidence:
            periods = evidence.periods or (None,) * len(evidence.sources)
            for source, period in zip(evidence.sources, periods, strict=False):
                item = (source["label"], period, source["page"])
                if source["type"] == "balance_sheet" and item not in labels:
                    labels.append(item)
    return labels


def attach_sources(findings: list[Finding], register: list[Evidence], *,
                   balance_sheet: dict[str, Any] | None, code_action_source: bool) -> None:
    """Fill ``sources`` and ``text_numbers`` of a recorded batch (and the v1 source of Bilan actions)."""
    if balance_sheet is not None:
        for finding in findings:   # the indicator the Bilan builder computed itself is evidence too
            if finding.indicator_id:
                register.extend(indicator_evidence(finding.indicator_id, balance_sheet, finding.period or "n"))
    for finding in findings:
        matches = match_numbers(finding.texte, register, indicator_id=finding.indicator_id or None)
        sources = _sources(finding, matches, balance_sheet)
        finding.sources = sources
        finding.text_numbers = [_text_number(m, sources) for m in matches]
        if code_action_source and balance_sheet is not None and finding.type == ACTION_TYPE and matches:
            finding.source = action_source(balance_sheet["document"]["source_file"], _labels(matches))


def sources_v2(finding: Finding) -> list[dict[str, Any]]:
    """CTR-02 sources: the recorded ones, else those of the inputs, else an explicit ``none``."""
    if finding.sources:
        return [dict(s) for s in finding.sources]
    inputs = unique(i["source"] for i in finding.inputs)
    return inputs or [{"type": "none", "reason": NO_REGISTER_SOURCE_REASON}]


def text_numbers_v2(finding: Finding) -> list[dict[str, Any]]:
    """CTR-02 numbers of the text: the recorded ones, else every number marked as not verified."""
    if finding.sources:
        return [dict(n) for n in finding.text_numbers]
    return [{"text": n.text, "start": n.start, "end": n.end, "value": n.value, "unit": n.unit,
             "status": "no_source", "source_refs": [], "reason": NO_REGISTER_NUMBER_REASON}
            for n in find_numbers(finding.texte)]


__all__ = ["attach_sources", "sources_v2", "text_numbers_v2"]
