"""Loop guard of an agent (QUA-03): the same tool calls are not run again and again.

One guard per run of the loop. It counts the calls that could run, refused or not (a wrong argument, a tool that does not
exist or a call over the limit of an answer never reaches it):

- **identical call**: the same tool with the same arguments is run twice at most;
- **cycle**: when the last calls repeat the same group of two or three different calls (A-B-A-B, A-B-C-A-B-C), the call
  that closes the second round is refused: the answer would be the same as before. A call that failed is worth a second
  try: it starts the cycle again (``failed``);
- **specialist**: the orchestrator calls each one twice at most. Its mission is a sentence, never written twice in the
  same words, so it is not compared (``Tool.comparable_arguments``).

A call is known by its SHA-256, so neither the guard nor its log keeps an argument (a search, an amount, a name).
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, deque
from typing import Any

MAX_IDENTICAL_CALLS = 2
CYCLE_LENGTHS = (2, 3)
# Turns in a row whose calls were all refused: the agent then loses its reading tools (agents/loop.py)
MAX_REFUSED_TURNS = 2

IDENTICAL_MESSAGE = (
    f"appel identique déjà fait {MAX_IDENTICAL_CALLS} fois, non exécuté. "
    "Utilise les résultats précédents ou change d'approche."
)
SPECIALIST_MESSAGE = (
    f"cet agent a déjà été appelé {MAX_IDENTICAL_CALLS} fois, non exécuté. "
    "Utilise les constats déjà enregistrés."
)
CYCLE_MESSAGE = (
    "tu refais les mêmes appels à tour de rôle, non exécuté. "
    "Utilise les résultats précédents ou change d'approche."
)


def fingerprint(tool: str, arguments: Any) -> str:
    """The same text for the same call, whatever the order of its arguments."""
    call = json.dumps([tool, arguments], sort_keys=True, ensure_ascii=True, default=str)
    return hashlib.sha256(call.encode("ascii")).hexdigest()


class LoopGuard:
    def __init__(self) -> None:
        self._counts: Counter[str] = Counter()
        self._last: deque[str] = deque(maxlen=2 * max(CYCLE_LENGTHS))

    def refusal(self, tool: str, arguments: Any) -> str | None:
        """None: the call may run. Else why not, for the model. To be asked once per call.
        ``arguments`` None: only the number of calls of this tool counts."""
        call = fingerprint(tool, arguments)
        self._counts[call] += 1
        too_many = self._counts[call] > MAX_IDENTICAL_CALLS
        if arguments is None:
            return SPECIALIST_MESSAGE if too_many else None
        self._last.append(call)
        if too_many:
            return IDENTICAL_MESSAGE
        return CYCLE_MESSAGE if self._closes_a_cycle() else None

    def failed(self) -> None:
        """The last call gave no result: asking for it again is not a cycle (twice at most, as any call)."""
        self._last.clear()

    def _closes_a_cycle(self) -> bool:
        calls = list(self._last)
        return any(len(calls) >= 2 * length and calls[-length:] == calls[-2 * length:-length]
                   for length in CYCLE_LENGTHS)


__all__ = [
    "CYCLE_MESSAGE",
    "IDENTICAL_MESSAGE",
    "MAX_IDENTICAL_CALLS",
    "MAX_REFUSED_TURNS",
    "SPECIALIST_MESSAGE",
    "LoopGuard",
    "fingerprint",
]
