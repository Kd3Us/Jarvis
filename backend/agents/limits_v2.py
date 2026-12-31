"""« Limites » in the CTR-02 format (INT-01, D36): one entry per sentence, same text, same order.

The sentences of ``agents.limits`` are fixed: the code of each one is found from its template. The entries
kept by the analysis (``AnalysisResult.limits``: indicators, inconsistencies, NAF choice, sector data) are
used first, since they carry more (``indicator_id``, ``fields``).

A sentence without a code (an edited saved file, a sentence of an older version) makes the whole list
unavailable (None): the API then serves v1, so no limit ever disappears.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from agents.limits import (
    BALANCE_SHEET_INVALID_LINE,
    BALANCE_SHEET_NOT_USED_CODE,
    BALANCE_SHEET_NOT_USED_LINE,
    CHECK_WARNING_PREFIX,
    CLOSE_CLASSES_LINE,
    INCOMPLETE_LINE,
    INCONSISTENCY_CODE,
    INCONSISTENCY_PREFIX,
    INDICATORS_UNIT_LINE,
    MISSING_SECTIONS_LINE,
    NAF_CHOSEN_LINE,
    NAF_LINE,
    NO_ACTIVITY_LINE,
    NO_SYNTHESIS_LINE,
    NOT_CALLED_LINE,
    PARTIAL_AGENT_LINE,
    REVENUE_MISSING_LINE,
    SECTOR_CLASS_MISSING_CODE,
    SECTOR_CLASS_MISSING_LINE,
    SECTOR_COPY_CODE,
    SECTOR_COPY_LINE,
    SECTOR_GROSS_MARGIN_LINE,
    SECTOR_STALE_CODE,
    SECTOR_STALE_LINE,
    SECTOR_YEAR_LINE,
    SILENT_AGENTS_LINE,
    fictitious_line,
    more_inconsistencies_line,
)
from agents.naf_choice import NAF_NOT_REV2_CODE

INCOMPLETE_CODE = "incomplete"

_TEMPLATES: tuple[tuple[str, str], ...] = (
    (INCOMPLETE_LINE, INCOMPLETE_CODE),
    (MISSING_SECTIONS_LINE, INCOMPLETE_CODE),
    (PARTIAL_AGENT_LINE, INCOMPLETE_CODE),
    (NOT_CALLED_LINE, INCOMPLETE_CODE),
    (SILENT_AGENTS_LINE, "silent_agents"),
    (REVENUE_MISSING_LINE, "revenue_missing"),
    (NO_SYNTHESIS_LINE, "no_synthesis"),
    (BALANCE_SHEET_INVALID_LINE, BALANCE_SHEET_NOT_USED_CODE),
    (BALANCE_SHEET_NOT_USED_LINE, BALANCE_SHEET_NOT_USED_CODE),
    (INDICATORS_UNIT_LINE, BALANCE_SHEET_NOT_USED_CODE),
    (INCONSISTENCY_PREFIX + "{message}", INCONSISTENCY_CODE),
    (more_inconsistencies_line(1).replace("1", "{count}"), INCONSISTENCY_CODE),
    (more_inconsistencies_line(2).replace("2", "{count}"), INCONSISTENCY_CODE),
    (CHECK_WARNING_PREFIX + "{message}", INCONSISTENCY_CODE),
    (NAF_CHOSEN_LINE, "naf_unofficial"),
    (NO_ACTIVITY_LINE, NAF_NOT_REV2_CODE),
    (NAF_LINE, "naf_unofficial"),
    (SECTOR_CLASS_MISSING_LINE, SECTOR_CLASS_MISSING_CODE),
    (SECTOR_CLASS_MISSING_LINE + CLOSE_CLASSES_LINE, SECTOR_CLASS_MISSING_CODE),
    (SECTOR_YEAR_LINE, "sector_year"),
    (SECTOR_COPY_LINE, SECTOR_COPY_CODE),
    (SECTOR_STALE_LINE, SECTOR_STALE_CODE),
    (SECTOR_GROSS_MARGIN_LINE, SECTOR_CLASS_MISSING_CODE),
    (fictitious_line(["{agents}"]), "fictitious_data"),
)


# The fixed words of each template, around its fields
_FIXED_WORDS = tuple((re.split(r"\{[a-z]+\}", template), code) for template, code in _TEMPLATES)


def _follows(sentence: str, parts: list[str]) -> bool:
    """The fixed words in their order, anything (even nothing) on one line in place of the fields. Without a regular
    expression: with several « .* », 3 000 characters written for that in a loaded file took 20 seconds (UX-05)."""
    if len(parts) == 1:
        return sentence == parts[0]
    first, *middle, last = parts
    position, end = len(first), len(sentence) - len(last)
    if "\n" in sentence or position > end or not (sentence.startswith(first) and sentence.endswith(last)):
        return False
    for part in middle:   # the first place found leaves the most room for the next words
        found = sentence.find(part, position, end)
        if found < 0:
            return False
        position = found + len(part)
    return True


def limit_code(sentence: str) -> str | None:
    """CTR-02 code of a sentence of ``agents.limits``; None when it is not one of them."""
    return next((code for parts, code in _FIXED_WORDS if _follows(sentence, parts)), None)


def limits_v2(sentences: Iterable[str], structured: Iterable[dict[str, Any]]) -> list[dict[str, Any]] | None:
    """The CTR-02 ``limits`` of the sentences, or None when one of them has no code."""
    entries = {limit["text"]: limit for limit in structured}
    found = []
    for sentence in sentences:
        limit = entries.get(sentence)
        if limit is None:
            code = limit_code(sentence)
            if code is None:
                return None
            limit = {"code": code, "text": sentence}
        found.append(dict(limit))
    return found


__all__ = ["limit_code", "limits_v2"]
