"""The result of an analysis in the CTR-02 format (INT-01, D36), served by ``api.py`` on request.

``result_v2`` gives None when v2 would say less than v1, and the API then serves v1:
- no finding carries a value computed by the code (no usable balance sheet, older saved analysis): the
  formulas a model wrote exist in v1 only;
- a sentence of « Limites » has no CTR-02 code (``agents.limits_v2``).

Contract: docs/schemas/analysis_v2.schema.json, docs/API_CONTRACT.md « Analysis contract v2 (CTR-02) ».
"""

from __future__ import annotations

from typing import Any

from agents.findings import Finding
from agents.findings_v2 import finding_v2
from agents.limits import split_limits
from agents.limits_v2 import limits_v2
from agents.loop import STATUS_APPROVED, STATUS_PENDING, STATUS_REJECTED
from agents.orchestrator import AnalysisResult
from agents.readable_text import readable_text
from analysis_view import answer_text, pending_rows

CONTRACT_VERSION = "2.0.0"
_STATUSES = {STATUS_PENDING: "pending", STATUS_APPROVED: "approved", STATUS_REJECTED: "rejected"}


def _finding(result: AnalysisResult, finding: Finding, position: int) -> dict[str, Any]:
    served = finding_v2(finding, position)
    served["fictitious"] = served["fictitious"] or finding.agent in result.fictitious_agents   # as in v1
    if finding.value is None and finding.chiffre.strip():
        served["figure_text"] = readable_text(finding.chiffre)
    return served


def _pending_actions(result: AnalysisResult) -> list[dict[str, Any]]:
    """``finding_ids`` stays empty: the export concerns the whole analysis, no finding in particular."""
    return [{"index": row["N°"], "agent": row["Agent"], "tool": row["Outil"], "arguments": row["Arguments"],
             "status": _STATUSES[row["Statut"]], "finding_ids": []} for row in pending_rows(result)]


def result_v2(result: AnalysisResult, common: dict[str, Any]) -> dict[str, Any] | None:
    """``common``: the fields v1 and v2 share, already in JSON (``api.py``). None: serve v1."""
    if all(finding.value is None for finding in result.findings):
        return None
    answer, sentences = split_limits(answer_text(result))
    limits = limits_v2(sentences, result.limits)
    if limits is None:
        return None
    return {
        "contract_version": CONTRACT_VERSION,
        **common,
        "answer": answer,
        "findings": [_finding(result, f, position) for position, f in enumerate(result.findings, start=1)],
        "limits": limits,
        "pending_actions": _pending_actions(result),
    }


__all__ = ["CONTRACT_VERSION", "result_v2"]
