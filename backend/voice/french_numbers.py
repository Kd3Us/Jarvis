"""French numbers in words, for the voice (VOI-03): the speech model never has to guess how a figure is read."""

from __future__ import annotations

_UNITS = ("zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze",
          "treize", "quatorze", "quinze", "seize", "dix-sept", "dix-huit", "dix-neuf")
_TENS = {20: "vingt", 30: "trente", 40: "quarante", 50: "cinquante", 60: "soixante"}
MAX_DIGITS = 12   # above, the digits are said one by one
# Every word a number in words is made of (« dix-sept » is « dix » and « sept »)
NUMBER_WORDS = frozenset({*_UNITS[:17], *_TENS.values(), "une", "vingts", "cent", "cents", "mille", "million", "millions",
                          "milliard", "milliards", "et", "virgule", "moins", "plus"})


def _one_by_one(digits: str) -> str:
    return " ".join(_UNITS[int(digit)] for digit in digits)


def _under_hundred(n: int) -> str:
    if n < 20:
        return _UNITS[n]
    if n < 70:
        tens, unit = n - n % 10, n % 10
        return _TENS[tens] + ("" if unit == 0 else " et un" if unit == 1 else f"-{_UNITS[unit]}")
    if n < 80:
        return "soixante et onze" if n == 71 else f"soixante-{_UNITS[n - 60]}"
    return "quatre-vingts" if n == 80 else f"quatre-vingt-{_UNITS[n - 80]}"


def _under_thousand(n: int, last: bool) -> str:
    """``last``: nothing follows, so « cents » and « quatre-vingts » keep their « s »."""
    hundreds, rest = divmod(n, 100)
    words = []
    if hundreds:
        words.append("cent" if hundreds == 1 else f"{_UNITS[hundreds]} cent" + ("s" if rest == 0 and last else ""))
    if rest:
        words.append("quatre-vingt" if rest == 80 and not last else _under_hundred(rest))
    return " ".join(words)


def integer_words(n: int) -> str:
    if n == 0:
        return _UNITS[0]
    if n >= 10 ** MAX_DIGITS:
        return _one_by_one(str(n))
    billions, rest = divmod(n, 10 ** 9)
    millions, rest = divmod(rest, 10 ** 6)
    thousands, rest = divmod(rest, 1000)
    words = [f"{_under_thousand(count, last=True)} {name}{'s' if count > 1 else ''}"
             for count, name in ((billions, "milliard"), (millions, "million")) if count]
    if thousands:
        words.append("mille" if thousands == 1 else f"{_under_thousand(thousands, last=False)} mille")
    if rest:
        words.append(_under_thousand(rest, last=True))
    return " ".join(words)


def ordinal_words(n: int, feminine: bool = False) -> str:
    if n == 1:
        return "première" if feminine else "premier"
    words = integer_words(n)
    for end, replacement in (("cinq", "cinqu"), ("neuf", "neuv"), ("cents", "cent"), ("vingts", "vingt")):
        if words.endswith(end):
            words = words.removesuffix(end) + replacement
            break
    return words.removesuffix("e") + "ième"


def decimal_words(digits: str) -> str:
    """What follows the comma: « 05 » is « zéro cinq », « 26 » is « vingt-six ». Four digits or more: one by one."""
    if len(digits) > 3:
        return _one_by_one(digits)
    zeros = len(digits) - len(digits.lstrip("0"))
    return " ".join(["zéro"] * zeros + [integer_words(int(digits))])


def number_words(whole: str, decimals: str = "") -> str:
    """``("7200000", "")``, ``("80", "54")``: digits only. The zeros that end the decimals are not said, the
    zeros that start a code (« 001 ») are."""
    decimals = decimals.rstrip("0")
    zeros = 0 if len(whole) == 1 else len(whole) - len(whole.lstrip("0"))
    rest = whole[zeros:]
    said = _one_by_one(rest) if len(rest) > MAX_DIGITS else integer_words(int(rest)) if rest else ""
    words = " ".join([_UNITS[0]] * zeros + ([said] if said else []))
    return f"{words} virgule {decimal_words(decimals)}" if decimals else words
