"""Activities close to a NAF code (BEN-02), ranked, each one with its reason in one line (docs/decisions/D56).

Two things bring two activities closer, and nothing else:

1. **the tree of the NAF rév. 2**: the same class (46.39), then the same group (46.3), then the same division (46);
2. **the words that their labels share** (four letters or more), inside a same level. A word used by more than
   ``COMMON_WORD`` of the 732 labels (« commerce », « fabrication », « spécialisé ») says nothing about an activity: it is
   not counted, nor the few rarer ones of ``_EMPTY_WORDS`` (« à base de », « technique »).

A class and a group are close as a whole. A division is wide (46 is all the wholesale trade): an activity of the same
division is close only if it shares a word, or, when nothing else is close, if it carries the one word that names the
division (a bar is in « Restauration »). Otherwise the list is empty. No model, no network: the labels are those of the
INSEE (data/sector/naf_rev2.json).
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

FILE = Path(__file__).resolve().parents[2] / "data" / "sector" / "naf_rev2.json"
CLASS, GROUP, DIVISION = "class", "group", "division"
# level -> (length of the common beginning of the two codes, words of the reason)
LEVELS = {CLASS: (5, "Même classe"), GROUP: (4, "Même groupe"), DIVISION: (2, "Même division")}
MAX_CLOSE = 5
MAX_CLASSES = 3
COMMON_WORD = 20

_WORD = re.compile(r"[^\W\d_]{4,}")
# Roots that name no activity. The second line: a butcher and a tobacconist (« à base de »), an engineer and a car inspection
# (« technique »), a biscuit factory and a slaughterhouse (« conservation »), a bicycle and a military « véhicule »
_EMPTY_WORDS = frozenset({
    "avec", "compri", "dont", "leur", "san", "sauf", "sou", "tou", "toute",
    "base", "conservation", "exception", "industrielle", "interurbain", "matier", "preparation", "scientifique", "specialisee",
    "technique", "vehicule",
})


class UnknownNafCode(LookupError):
    """A code that the NAF rév. 2 does not have. The message is for the user."""

    def __init__(self, code: str) -> None:
        super().__init__(f"Le code {code} n'existe pas dans la nomenclature NAF rév. 2.")


@dataclass(frozen=True)
class CloseCode:
    code: str
    label: str
    level: str   # CLASS, GROUP or DIVISION
    shared_words: tuple[str, ...]
    reason: str

    def to_json(self) -> dict[str, Any]:
        return {"code": self.code, "label": self.label, "level": self.level, "reason": self.reason}


# --- the labels ----------------------------------------------------------------------------------


@cache
def labels() -> dict[str, str]:
    """Label of each division (46), group (46.3), class (46.39) and sub-class (46.39B)."""
    return json.loads(FILE.read_text(encoding="utf-8"))["labels"]


def naf_label(code: str) -> str:
    """Label of a sub-class (``46.39B``). Raises UnknownNafCode."""
    if len(code) != 6 or code not in labels():
        raise UnknownNafCode(code)
    return labels()[code]


def _root(word: str) -> str:
    """Without accents, plural nor the feminine « -ière »: « légumes » -> « legume », « immobilières » -> « immobilier »."""
    plain = unicodedata.normalize("NFKD", word).encode("ascii", "ignore").decode()
    return re.sub(r"iere$", "ier", plain[:-1] if plain.endswith(("s", "x")) else plain)


def _roots(label: str) -> dict[str, str]:
    """Root -> the word as it is written, in the order of the label."""
    return {_root(word): word for word in _WORD.findall(label.lower())}


@cache
def _telling() -> frozenset[str]:
    """The roots that say something about an activity: in ``COMMON_WORD`` labels at most."""
    used = Counter(root for code, label in labels().items() if len(code) == 6 for root in _roots(label))
    return frozenset(root for root, times in used.items() if times <= COMMON_WORD) - _EMPTY_WORDS


# --- the ranking ---------------------------------------------------------------------------------


def _level(code: str, other: str) -> str | None:
    return next((level for level, (size, _words) in LEVELS.items() if code[:size] == other[:size]), None)


def _reason(code: str, level: str, shared: tuple[str, ...]) -> str:
    size, words = LEVELS[level]
    reason = f"{words} {code[:size]} : {labels()[code[:size]].rstrip('.')}."   # some labels end with « n.c.a. »
    if not shared:
        return reason
    return f"{reason} {'Mots communs' if len(shared) > 1 else 'Mot commun'} : {', '.join(shared)}."


def _rank(close: CloseCode) -> tuple[int, int, str]:
    return list(LEVELS).index(close.level), -len(close.shared_words), close.code


def close_codes(code: str, limit: int | None = MAX_CLOSE) -> list[CloseCode]:
    """The closest sub-classes first; all of them with ``limit=None``. Raises UnknownNafCode."""
    found = _found(code, _roots(naf_label(code)).keys() & _telling())
    if not found:   # a bar, « Débits de boissons »: the word of its division, « Restauration », when it has only one
        trade = _roots(labels()[code[:2]]).keys() & _telling()
        found = _found(code, trade) if len(trade) == 1 else []
    return sorted(found, key=_rank)[:limit]


def _found(code: str, mine: set[str]) -> list[CloseCode]:
    """The same class, the same group, and what shares a root with ``mine`` in the same division."""
    found = []
    for other, label in labels().items():
        level = _level(code, other)
        if len(other) != 6 or other == code or level is None:
            continue
        shared = tuple(word for root, word in _roots(label).items() if root in mine)
        if shared or level != DIVISION:
            found.append(CloseCode(other, label, level, shared, _reason(code, level, shared)))
    return found


def close_classes(naf_class: str, limit: int = MAX_CLASSES) -> list[str]:
    """One code for each of the closest **other** classes of ``4639``: what to try when the sector data has nothing for
    this class. Empty when the class is unknown, when nothing is close or when the labels cannot be read."""
    wanted = f"{naf_class[:2]}.{naf_class[2:]}"
    try:
        found = [close for code in labels() if len(code) == 6 and code[:5] == wanted for close in close_codes(code, None)]
    except (OSError, ValueError, KeyError) as exc:   # a help, never a reason to stop an analysis
        log.warning("naf_labels_unreadable error=%s", type(exc).__name__)
        return []
    best: dict[str, str] = {}
    for close in sorted(found, key=_rank):
        if close.level != CLASS:
            best.setdefault(close.code[:5], close.code)
    return list(best.values())[:limit]


__all__ = ["CLASS", "DIVISION", "GROUP", "MAX_CLOSE", "CloseCode", "UnknownNafCode", "close_classes", "close_codes", "naf_label"]
