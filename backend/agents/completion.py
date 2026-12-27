"""Success criteria of the agents and their single retry (QUA-02).

« Complet » is decided by the code, never by the model:
- a specialist: its run ended normally (``AgentResult.complete``), it recorded at least its
  ``constats_minimum`` findings (1 by default, 0 when silence is expected) and asked for each of
  its ``actions_requises`` (an action waiting for approval, whatever its status);
- the orchestrator: its answer ended normally and has the three sections ``REQUIRED_SECTIONS``.

Everything here is built from closed codes: the retry notice, the « Limites » phrases and the
logs never carry a document text, a model text or an exception message. An unknown code is
dropped, never echoed.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

# Ceilings (validated with the plan of QUA-02)
RETRY_MAX_TURNS = 4            # turns of a specialist retry (the last one in final mode, D19)
MAX_SPECIALIST_RETRIES = 2     # specialist retries per analysis
MAX_ANALYSIS_CALLS = 48        # no retry that could take the analysis over this many model calls

REQUIRED_SECTIONS: tuple[str, ...] = ("## Ce qui va bien", "## Ce qui va mal", "## Quoi faire")

# What is missing
FINDINGS_MISSING, ACTION_MISSING, SECTIONS_MISSING = "FINDINGS_MISSING", "ACTION_MISSING", "SECTIONS_MISSING"

# Why a run is incomplete (besides the ErrorCode of a provider error)
REASON_MAX_TURNS, REASON_LENGTH, REASON_NO_RECORD, REASON_BUDGET = "MAX_TURNS", "LENGTH", "NO_RECORD", "BUDGET"
REASON_FORMAT = "FORMAT"   # orchestrator: answer ended normally without the three sections

# What happened about the retry
RETRY_DONE = "RELANCE"
RETRY_CAP_REACHED = "RETRY_CAP_REACHED"
RETRY_ALREADY_USED = "RETRY_ALREADY_USED"
NOT_RETRYABLE = "NOT_RETRYABLE"

# Only these causes can be corrected by the model; a budget overflow is deterministic and the
# provider errors were already retried by the provider (or by the loop for a 413)
RETRYABLE_REASONS = frozenset({REASON_MAX_TURNS, REASON_LENGTH, REASON_NO_RECORD, REASON_FORMAT})

_STOP_REASONS = {"max_turns": REASON_MAX_TURNS, "length": REASON_LENGTH, "budget": REASON_BUDGET}

REASON_PHRASES: dict[str, str] = {
    REASON_MAX_TURNS: "nombre maximal de tours atteint",
    REASON_LENGTH: "réponse coupée par la limite de tokens",
    REASON_NO_RECORD: "réponse sans enregistrement",
    REASON_BUDGET: "budget de tokens atteint",
    REASON_FORMAT: "réponse sans les trois sections",
    "RATE_LIMIT": "quota du fournisseur atteint",
    "PROVIDER_TIMEOUT": "délai du fournisseur dépassé",
    "PROVIDER_UNAVAILABLE": "fournisseur injoignable",
    "REQUEST_TOO_LARGE": "requête trop volumineuse",
    "AUTH_INVALID": "accès au fournisseur refusé",
    "CREDIT_EXHAUSTED": "crédit du fournisseur épuisé",
    "MODEL_ACCESS_DENIED": "accès au modèle refusé",
    "MODEL_NOT_FOUND": "modèle introuvable",
    "UNKNOWN": "erreur inattendue",
}

MISSING_PHRASES: dict[str, str] = {
    FINDINGS_MISSING: "aucun constat enregistré",
    ACTION_MISSING: "action à valider non demandée",
    SECTIONS_MISSING: "sections de la réponse manquantes",
}

# Error codes of enregistrer_constats named in the retry notice (journal.py, D28)
REFUSAL_PHRASES: dict[str, str] = {
    "ARGUMENTS_INVALID": "Tes constats ont été refusés : un champ obligatoire manque ou a un mauvais type.",
    "ARGUMENTS_UNREADABLE": "Tes constats ont été refusés : arguments illisibles (JSON mal formé).",
    "TOOL_EXCEPTION": "Tes constats ont été refusés par le code : contenu non conforme aux règles.",
}

INSTRUCTION_PHRASES: dict[str, str] = {
    FINDINGS_MISSING: ("Enregistre maintenant tes constats en un seul appel à enregistrer_constats, "
                       "chacun avec sa source, à partir des résultats que tu obtiens."),
    ACTION_MISSING: "Demande maintenant l'action prévue : elle attendra la validation humaine.",
    SECTIONS_MISSING: ("Écris maintenant la réponse finale avec exactement les trois sections, "
                       "à partir des seuls constats fournis. Aucun outil n'est disponible."),
}

RETRY_OPEN, RETRY_CLOSE = "<relance>", "</relance>"


@dataclass(frozen=True)
class AgentRun:
    """End of one run of an agent (QUA-02 journal). Codes and numbers only.

    ``attempt``: 1 for the run asked by the orchestrator, 2 for its retry (or the rewrite).
    ``reason``: empty when complete, else a ``REASON_*`` or the ErrorCode of a provider error.
    ``retry``: empty when complete, ``RETRY_DONE`` when a retry followed, else why not.
    """

    agent: str
    attempt: int
    complete: bool
    stop_reason: str
    findings: int
    missing: tuple[str, ...] = field(default_factory=tuple)
    reason: str = ""
    retry: str = ""


def has_required_sections(answer: str) -> bool:
    """True when every title of ``REQUIRED_SECTIONS`` opens a line of ``answer``."""
    starts = [line.lstrip() for line in answer.splitlines()]
    return all(any(line.startswith(title) for line in starts) for title in REQUIRED_SECTIONS)


def stop_reason_code(stop_reason: str, truncated: bool) -> str:
    """Reason of a run that ended without meeting its criterion."""
    if stop_reason in _STOP_REASONS:
        return _STOP_REASONS[stop_reason]
    return REASON_LENGTH if truncated else REASON_NO_RECORD


def known(codes: Iterable[str], table: dict[str, str]) -> list[str]:
    """The codes of ``codes`` present in ``table``, once each, in order; anything else dropped."""
    seen: list[str] = []
    for code in codes:
        if code in table and code not in seen:
            seen.append(code)
    return seen


def retry_notice(reason: str, missing: Iterable[str], error_codes: Iterable[str] = ()) -> str:
    """The ``<relance>`` block added to the task of a retry: fixed sentences chosen by codes."""
    missing_known = known(missing, MISSING_PHRASES)
    cause = f" ({REASON_PHRASES[reason]})" if reason in REASON_PHRASES else ""
    lines = [f"Relance unique : ton essai précédent s'est arrêté avant la fin{cause}."]
    if missing_known:
        lines.append("Ce qui manque : " + " ; ".join(MISSING_PHRASES[code] for code in missing_known) + ".")
    lines += [REFUSAL_PHRASES[code] for code in known(error_codes, REFUSAL_PHRASES)]
    lines += [INSTRUCTION_PHRASES[code] for code in missing_known]
    lines.append("Ce qui est déjà enregistré est conservé : ne l'enregistre pas une seconde fois.")
    return "\n".join([RETRY_OPEN, *lines, RETRY_CLOSE])


def codes_text(codes: Iterable[str]) -> str:
    """Codes for a log line: ``A,B``, or ``-`` when there is none."""
    joined = ",".join(codes)
    return joined or "-"


__all__ = [
    "ACTION_MISSING",
    "FINDINGS_MISSING",
    "MAX_ANALYSIS_CALLS",
    "MAX_SPECIALIST_RETRIES",
    "MISSING_PHRASES",
    "NOT_RETRYABLE",
    "REASON_BUDGET",
    "REASON_FORMAT",
    "REASON_LENGTH",
    "REASON_MAX_TURNS",
    "REASON_NO_RECORD",
    "REASON_PHRASES",
    "REQUIRED_SECTIONS",
    "RETRYABLE_REASONS",
    "RETRY_ALREADY_USED",
    "RETRY_CAP_REACHED",
    "RETRY_DONE",
    "RETRY_MAX_TURNS",
    "SECTIONS_MISSING",
    "AgentRun",
    "codes_text",
    "has_required_sections",
    "known",
    "retry_notice",
    "stop_reason_code",
]
