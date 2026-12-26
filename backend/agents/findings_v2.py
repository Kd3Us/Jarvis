"""Findings in the CTR-02 format (DAT-09, DAT-08).

No route serves CTR-02 yet (``docs/API_CONTRACT.md``): the v1 screen, report and saved file do
not use this module. ``id`` is the position of the finding in the analysis (``F1``, ``F2``…, in
recording order, so it stays the same after a saved analysis is reloaded); ``origin`` is the
property of ``Finding`` deduced by the code, never given by the model.

DAT-08: ``inputs`` are those of the indicator library, ``sources`` and ``text_numbers`` those set by
the code from the register of evidence (``agents.finding_sources``); a finding recorded without
register gets the sources of its inputs (else ``none``) and every number marked as not verified.
``fictitious``: the v1 « DONNÉES FICTIVES » mark or a fictitious source.
"""

from __future__ import annotations

from typing import Any

from agents.finding_sources import sources_v2, text_numbers_v2
from agents.findings import Finding, is_fictitious

KINDS_V2: dict[str, str] = {"bon": "good", "mauvais": "bad", "action": "action"}


def finding_id(position: int) -> str:
    """CTR-02 id of the finding at ``position`` (counted from 1)."""
    return f"F{position}"


def finding_v2(finding: Finding, position: int) -> dict[str, Any]:
    """One finding as a CTR-02 dict, with its optional ``text_numbers``."""
    sources = sources_v2(finding)
    return {
        "id": finding_id(position),
        "agent": finding.agent,
        "kind": KINDS_V2[finding.type],
        "origin": finding.origin,
        "text": finding.texte,
        "indicator_id": finding.indicator_id or None,
        "value": dict(finding.value) if finding.value is not None else None,
        "formula_latex": finding.formula_latex or None,
        "inputs": [dict(i) for i in finding.inputs],
        "assumptions": list(finding.assumptions),
        "sources": sources,
        "fictitious": is_fictitious(finding) or any(s.get("fictitious") is True for s in sources),
        "text_numbers": text_numbers_v2(finding),
    }


def findings_v2(findings: list[Finding]) -> list[dict[str, Any]]:
    """Every finding of an analysis, in recording order."""
    return [finding_v2(finding, position) for position, finding in enumerate(findings, start=1)]


__all__ = ["KINDS_V2", "finding_id", "finding_v2", "findings_v2"]
