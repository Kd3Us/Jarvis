"""French only: a closed list of English words replaced in the text written by the models (D19).

Seen on a real analysis: « baisse despite la hausse du chiffre d'affaires » in a finding,
although the prompt asks for French only. Only whole words of ``ENGLISH_WORDS`` are
replaced (any case, capital kept); nothing else in the text changes.
"""

from __future__ import annotations

import re

ENGLISH_WORDS: dict[str, str] = {
    "despite": "malgré",
    "however": "cependant",
    "whereas": "alors que",
}
_PATTERN = re.compile(r"\b(?:" + "|".join(ENGLISH_WORDS) + r")\b", re.IGNORECASE)


def _french(match: re.Match) -> str:
    word = match.group(0)
    french = ENGLISH_WORDS[word.lower()]
    return french[0].upper() + french[1:] if word[0].isupper() else french


def replace_english_words(text: str) -> tuple[str, int]:
    """``(text with the listed English words in French, number of words replaced)``."""
    return _PATTERN.subn(_french, text)
