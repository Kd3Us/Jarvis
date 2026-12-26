"""``calculer`` tool: the safe calculator (MVP-11), backed by the indicator library (DAT-05).

Two instances:
- ``CALCULATOR_TOOL`` (interne, benchmark, chat): free formula only, unchanged.
- ``BILAN_CALCULATOR_TOOL`` (bilan agent only): same as ``CALCULATOR_TOOL`` unless a normalized
  balance sheet (CTR-01) is given to the analysis with ``balance_sheet_available`` (same pattern
  as ``agents.documents.documents_available``). Then its schema also offers
  ``indicator_id`` (+ ``period``, ``n`` by default) and the code computes the indicator
  (``indicators``, DAT-04): value, numeric formula, LaTeX formula, inputs with their sources;
  for period ``n``, also the N-1 value and the gap (difference of the rounded values, in points
  between two percentages). The assumptions are not sent to the model: the code finds them
  again from ``indicator_id``. A free formula is still allowed and its result carries
  ``origine: "adhoc"``.

DAT-06: for ``efficiency.receivables_days`` in period ``n``, the result also has
``effet_tresorerie`` (``cash_effect``): CA N / 365 × gap of the exact days N-1 → N, at constant
revenue, « trésorerie immobilisée » or « trésorerie libérée » with the amount without sign; no
block when the amount is zero, N-1 is not computable or the currency is not reported.

Without a balance sheet, the schema and the results are exactly those of MVP-11.

The numeric ``formule`` of an indicator uses the amounts in currency units (printed value x
``unit_multiplier``), in the plain form the model used to send (``(A-B)/B*100`` for growth):
``agents/revenue.py`` keeps reading the CA N from the finding's ``formule``.

DAT-09: an ``adhoc`` result never fills a structured value, so a finding that quotes it is
CTR-02 ``origin: "ai"`` (``Finding.origin``: ``value``, ``formula_latex`` and ``inputs`` empty, the
figure only in ``text``), since its numbers were typed by the model, not read from sourced inputs.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from indicators import REGISTRY, IndicatorResult
from indicators.balance_sheet import (
    PERIODS,
    PREVIOUS_PERIOD,
    document_value,
    line_value,
    schema_order,
)
from indicators.base import COMPUTED, NOT_COMPUTABLE
from indicators.cash import cash_tied_up
from indicators.registry import (
    BANK_LOANS,
    COGS,
    CURRENT_ASSETS,
    EQUITY,
    EXTERNAL,
    FIXED_ASSETS,
    INVENTORIES,
    NET_INCOME,
    OPERATING_INCOME,
    OVERDRAFTS,
    PAYABLES,
    RECEIVABLES,
    REVENUE,
    SHORT_TERM,
    TOTAL_ASSETS,
)
from tools.calculator import Calculator

from agents.tools import Tool

log = logging.getLogger(__name__)

MAX_FORMULA_CHARS = 200
MAX_LABEL_CHARS = 60
MAX_DOCUMENT_CHARS = 80
ORIGIN_INDICATOR = "indicateur"
ORIGIN_ADHOC = "adhoc"
NOT_COMPUTABLE_STATUS = "non calculable"
LIMIT_CODE = "indicator_not_computable"
INCONSISTENT = "inconsistent"   # reason of an indicator that reads a line at fault (DAT-07)

FREE_SOURCE = "outil calculer"
INDICATOR_SOURCE = "outil calculer, bibliothèque d'indicateurs"
ADHOC_SOURCE = "outil calculer, formule libre (adhoc) : chiffres non vérifiés par le code"
NOT_COMPUTABLE_INSTRUCTION = "Aucun chiffre pour cet indicateur : dis qu'il n'est pas calculable et pourquoi."

FREE_DESCRIPTION = ("Calcule une formule (+ - * / et parenthèses). Utilise-le pour tout calcul, "
                    "jamais de tête. Nombres sans espace ni virgule : 1850000, 58.92.")
INDICATOR_DESCRIPTION = (
    "indicator_id (+ period, n par défaut) : indicateur du bilan normalisé calculé par le code, avec "
    "formule et sources ; en période n, aussi la valeur N-1 et l'écart : ne les recalcule pas. "
    "formule : calcul libre (+ - * / et parenthèses), marqué adhoc, seulement hors indicateurs. "
    "Nombres sans espace ni virgule : 1850000, 58.92."
)
FREE_PARAMETERS: dict = {
    "type": "object",
    "properties": {"formule": {"type": "string"}},
    "required": ["formule"],
    "additionalProperties": False,
}
INDICATOR_PARAMETERS: dict = {
    "type": "object",
    "properties": {
        "indicator_id": {"type": "string", "enum": list(REGISTRY)},
        "period": {"type": "string", "enum": list(PERIODS)},
        "formule": {"type": "string"},
    },
    "additionalProperties": False,   # exactly one of indicator_id and formule: checked by execute
}

_PERIOD_LABELS = {"n": "N", "n_minus_1": "N-1"}
_CENT = Decimal("0.01")


# --- balance sheet of the running analysis ----------------------------------------------------

Inputs = frozenset[tuple[str, str]]   # (CTR-01 line, period)

_CURRENT: ContextVar[dict[str, Any] | None] = ContextVar("echo_balance_sheet", default=None)
_BLOCKED: ContextVar[Inputs] = ContextVar("echo_blocked_inputs", default=frozenset())


@contextmanager
def balance_sheet_available(balance_sheet: dict[str, Any] | None,
                            blocked: Inputs = frozenset()) -> Iterator[None]:
    """Make ``balance_sheet`` (CTR-01) usable by ``BILAN_CALCULATOR_TOOL`` inside the block only.

    ``None``: no balance sheet, the tool behaves as before DAT-05. ``blocked`` (DAT-07): the
    (line, period) pairs at fault (``extraction.validation.faulty_inputs``): an indicator that
    reads one of them is not computable.
    """
    if balance_sheet is not None and not isinstance(balance_sheet, dict):
        raise ValueError("le bilan normalisé doit être un objet CTR-01 (dict)")
    token = _CURRENT.set(balance_sheet)
    blocked_token = _BLOCKED.set(frozenset(blocked) if balance_sheet is not None else frozenset())
    try:
        yield
    finally:
        _BLOCKED.reset(blocked_token)
        _CURRENT.reset(token)


def current_balance_sheet() -> dict[str, Any] | None:
    """The balance sheet of the running analysis (``balance_sheet_available``), else None."""
    return _CURRENT.get()


def current_blocked() -> Inputs:
    """The (line, period) pairs at fault in the balance sheet of the running analysis."""
    return _BLOCKED.get()


def checked_compute(indicator_id: str, balance_sheet: dict[str, Any], period: str,
                    blocked: Inputs | None = None) -> IndicatorResult:
    """``Indicator.compute``, but not computable when it reads a line at fault (DAT-07).

    Checked before computing: a line at fault may hold a non-finite amount.
    ``blocked`` None: those of the running analysis.
    """
    indicator = REGISTRY[indicator_id]
    blocked = current_blocked() if blocked is None else blocked
    if not blocked or (indicator.two_years and period not in PREVIOUS_PERIOD):
        return indicator.compute(balance_sheet, period)   # no N-2: the engine says so
    at_fault = [pair for pair in indicator.required_inputs(period) if pair in blocked]
    if at_fault:
        texts = ", ".join(f"{path} ({p})" for path, p in at_fault)
        fields = sorted({path for path, _p in at_fault}, key=schema_order)
        return IndicatorResult(
            indicator_id=indicator_id, period=period, status=NOT_COMPUTABLE, value=None,
            reason=f"not computable: {INCONSISTENT} {texts}", fields=tuple(fields), inputs=(),
            formula_latex=indicator.formula_latex, assumptions=indicator.assumptions)
    return indicator.compute(balance_sheet, period)


# --- numeric formulas (plain text, evaluable by tools.calculator) ------------------------------

Amount = Callable[[str], str]


def _number_text(number: Decimal) -> str:
    """``Decimal`` as plain digits: no exponent, no trailing zero, negatives in parentheses."""
    text = format(number, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return f"({text})" if text.startswith("-") else text


def _short_term(cur: Amount) -> str:
    return "+".join(cur(path) for path in SHORT_TERM)


_NUMERIC_FORMULAS: dict[str, Callable[[Amount, Amount], str]] = {
    "growth.revenue_yoy_pct": lambda c, p: f"({c(REVENUE)}-{p(REVENUE)})/{p(REVENUE)}*100",
    "profitability.gross_margin_pct": lambda c, _p: f"({c(REVENUE)}-{c(COGS)})/{c(REVENUE)}*100",
    "profitability.operating_margin_pct": lambda c, _p: f"{c(OPERATING_INCOME)}/{c(REVENUE)}*100",
    "profitability.net_margin_pct": lambda c, _p: f"{c(NET_INCOME)}/{c(REVENUE)}*100",
    "liquidity.current_ratio": lambda c, _p: f"{c(CURRENT_ASSETS)}/({_short_term(c)})",
    "liquidity.quick_ratio": lambda c, _p: f"({c(CURRENT_ASSETS)}-{c(INVENTORIES)})/({_short_term(c)})",
    "liquidity.working_capital": lambda c, _p: f"{c(EQUITY)}+{c(BANK_LOANS)}-{c(FIXED_ASSETS)}",
    "solvency.financial_debt_to_equity": lambda c, _p: f"({c(BANK_LOANS)}+{c(OVERDRAFTS)})/{c(EQUITY)}",
    "solvency.equity_ratio_pct": lambda c, _p: f"{c(EQUITY)}/{c(TOTAL_ASSETS)}*100",
    "efficiency.receivables_days": lambda c, _p: f"{c(RECEIVABLES)}/{c(REVENUE)}*365",
    "efficiency.payables_days": lambda c, _p: f"{c(PAYABLES)}/({c(COGS)}+{c(EXTERNAL)})*365",
    "efficiency.inventory_days": lambda c, _p: f"{c(INVENTORIES)}/{c(COGS)}*365",
}
if set(_NUMERIC_FORMULAS) != set(REGISTRY):  # every indicator has its numeric formula
    raise RuntimeError("calculator_tool: _NUMERIC_FORMULAS and the indicator REGISTRY differ")


def numeric_formula(indicator_id: str, balance_sheet: dict[str, Any], period: str) -> str:
    """Numeric formula of a computed indicator, amounts x ``unit_multiplier``."""
    multiplier = Decimal(str(document_value(balance_sheet, "unit_multiplier")["value"]))

    def amount_for(of_period: str) -> Amount:
        return lambda path: _number_text(
            Decimal(str(line_value(balance_sheet, path, of_period)["value"])) * multiplier)

    previous = PREVIOUS_PERIOD.get(period, period)
    return _NUMERIC_FORMULAS[indicator_id](amount_for(period), amount_for(previous))


# --- cash effect of the receivables days (DAT-06) ---------------------------------------------

CASH_EFFECT_INDICATOR = "efficiency.receivables_days"
CASH_EFFECT_KEY = "effet_tresorerie"
CONSTANT_REVENUE = "à chiffre d'affaires constant"
CASH_TIED_UP = "trésorerie immobilisée"
CASH_RELEASED = "trésorerie libérée"


def _amounts(balance_sheet: dict[str, Any], period: str) -> tuple[Decimal, Decimal]:
    """(receivables, revenue) of a period, printed value x ``unit_multiplier``."""
    multiplier = Decimal(str(document_value(balance_sheet, "unit_multiplier")["value"]))
    return tuple(Decimal(str(line_value(balance_sheet, path, period)["value"])) * multiplier
                 for path in (RECEIVABLES, REVENUE))


def cash_effect_amount(indicator_id: str, balance_sheet: dict[str, Any], period: str,
                       blocked: Inputs | None = None) -> Decimal | None:
    """Signed cash effect between N-1 and N (``cash_tied_up`` on the exact days), or None.

    Only for ``efficiency.receivables_days`` in period ``n``, both years computed and the
    currency reported (an amount needs its unit).
    """
    if indicator_id != CASH_EFFECT_INDICATOR or period not in PREVIOUS_PERIOD:
        return None
    previous_period = PREVIOUS_PERIOD[period]
    for of_period in (period, previous_period):
        if checked_compute(indicator_id, balance_sheet, of_period, blocked).status != COMPUTED:
            return None
    if document_value(balance_sheet, "currency")["status"] != "reported":
        return None
    receivables, revenue = _amounts(balance_sheet, period)
    receivables_before, revenue_before = _amounts(balance_sheet, previous_period)
    days = receivables / revenue * 365
    days_before = receivables_before / revenue_before * 365
    return cash_tied_up(revenue, days_before, days)


def cash_effect(indicator_id: str, balance_sheet: dict[str, Any], period: str) -> dict[str, Any] | None:
    """Block ``effet_tresorerie`` of ``calculer``; None when there is none or it is zero."""
    amount = cash_effect_amount(indicator_id, balance_sheet, period)
    if amount is None or amount == 0:
        return None
    direction = CASH_TIED_UP if amount > 0 else CASH_RELEASED
    receivables, revenue = (_number_text(a) for a in _amounts(balance_sheet, period))
    before, revenue_before = (_number_text(a) for a in _amounts(balance_sheet, PREVIOUS_PERIOD[period]))
    return {
        "sens": direction,
        "montant": float(abs(amount)),
        "unite": document_value(balance_sheet, "currency")["value"],
        "formule": f"{revenue}/365*({receivables}/{revenue}*365-{before}/{revenue_before}*365)",
        "formulation": f"{direction} {CONSTANT_REVENUE}",
    }


# --- result sent to the model -----------------------------------------------------------------


def _cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _entries(result: IndicatorResult) -> list[list[Any]]:
    """Inputs as ``[field, period, value as printed, page, label]``; the document is given once."""
    return [[i["field"], i["period"], i["value"], i["source"]["page"], _cut(i["source"]["label"], MAX_LABEL_CHARS)]
            for i in result.inputs]


def limit_fields(result: IndicatorResult) -> list[str]:
    """CTR-01 lines named by a not computable indicator: the missing or ambiguous ones, else (no
    CTR-01 line at fault: division by zero, unit_multiplier...) every line the indicator reads."""
    return list(result.fields) or list(REGISTRY[result.indicator_id].required_fields)


def _not_computable(result: IndicatorResult) -> dict[str, Any]:
    return {
        "origine": ORIGIN_INDICATOR,
        "indicator_id": result.indicator_id,
        "period": result.period,
        "statut": NOT_COMPUTABLE_STATUS,
        "motif": result.reason,
        "champs": limit_fields(result),
        "formule_latex": result.formula_latex,
        "consigne": NOT_COMPUTABLE_INSTRUCTION,
    }


def _gap(current: IndicatorResult, previous: IndicatorResult) -> tuple[float, str]:
    """Difference of the rounded values; points between two percentages."""
    number = (Decimal(str(current.value["number"])) - Decimal(str(previous.value["number"])))
    unit = current.value["unit"]
    return float(number.quantize(_CENT, rounding=ROUND_HALF_UP)), "points" if unit == "percent" else unit


def indicator_result(indicator_id: str, balance_sheet: dict[str, Any], period: str = "n") -> dict[str, Any]:
    """What ``calculer(indicator_id, period)`` returns to the model (no assumptions)."""
    if indicator_id not in REGISTRY:
        raise ValueError(f"indicateur inconnu : {indicator_id!r}. Identifiants possibles : {', '.join(REGISTRY)}")
    if period not in PERIODS:
        raise ValueError(f"période inconnue : {period!r} (attendu : {' ou '.join(PERIODS)})")
    current = checked_compute(indicator_id, balance_sheet, period)
    if current.status != COMPUTED:
        return _not_computable(current)

    output: dict[str, Any] = {
        "origine": ORIGIN_INDICATOR,
        "indicator_id": indicator_id,
        "period": period,
        "resultat": current.value["number"],
        "unite": current.value["unit"],
        "formule": numeric_formula(indicator_id, balance_sheet, period),
        "formule_latex": current.formula_latex,
        "document": _cut(balance_sheet["document"]["source_file"], MAX_DOCUMENT_CHARS),
        "entrees": _entries(current),
    }
    if period in PREVIOUS_PERIOD:
        previous_period = PREVIOUS_PERIOD[period]
        previous = checked_compute(indicator_id, balance_sheet, previous_period)
        if previous.status == COMPUTED:
            output["n_moins_1"] = {
                "resultat": previous.value["number"],
                "formule": numeric_formula(indicator_id, balance_sheet, previous_period),
                "entrees": _entries(previous),
            }
            output["ecart"], output["unite_ecart"] = _gap(current, previous)
            effect = cash_effect(indicator_id, balance_sheet, period)
            if effect is not None:
                output[CASH_EFFECT_KEY] = effect
        else:
            output["n_moins_1"] = {"statut": NOT_COMPUTABLE_STATUS, "motif": previous.reason}
    output["source"] = INDICATOR_SOURCE
    return output


# --- limit indicator_not_computable (CTR-02 $defs/limit, rendered by DAT-09) ------------------


def _cause_fr(reason: str) -> str:
    """French cause of a ``not computable: …`` reason of indicators.base."""
    cause = reason.removeprefix("not computable: ")
    if cause.startswith("unit_multiplier not reported"):
        status = cause.removeprefix("unit_multiplier not reported").strip()
        return f"unité des montants (unit_multiplier) non lue dans le bilan {status}".strip()
    if cause.endswith("document.currency"):
        return "devise des montants (document.currency) non lue dans le bilan"
    if cause.startswith("no previous year"):
        return "pas d'exercice N-2 dans le bilan normalisé"
    if cause.startswith("division by zero"):
        return "division par zéro " + cause.removeprefix("division by zero").strip()
    if cause.startswith("non-positive"):
        return "capitaux propres négatifs : le ratio n'aurait pas de sens"
    if cause.startswith(INCONSISTENT):
        lines = cause.removeprefix(INCONSISTENT).strip()
        return f"incohérence comptable du bilan normalisé sur {lines} (contrôles de cohérence)"
    if cause.startswith("negative"):
        return f"montant négatif non autorisé ({cause})"
    return f"lignes du bilan manquantes ou ambiguës : {cause}"


def indicator_limit(result: IndicatorResult) -> dict[str, Any]:
    """CTR-02 limit ``indicator_not_computable`` of a not computable indicator.

    ``fields``: ``limit_fields`` (never empty, as the schema requires); ``text`` gives the real
    cause. A computed indicator has no limit (ValueError).
    """
    if result.status == COMPUTED:
        raise ValueError(f"l'indicateur {result.indicator_id} est calculé : aucune limite")
    name = REGISTRY[result.indicator_id].name_fr
    period = _PERIOD_LABELS[result.period]
    return {
        "code": LIMIT_CODE,
        "text": f"{name} ({period}) non calculable : {_cause_fr(result.reason or '')}.",
        "indicator_id": result.indicator_id,
        "fields": limit_fields(result),
    }


def indicator_limits(balance_sheet: dict[str, Any], blocked: Inputs = frozenset()) -> list[dict[str, Any]]:
    """Limit of every not computable indicator of the registry, for N then N-1 (DAT-07).

    Computed by the code whatever the model asked. A two-year indicator (growth) is never
    computable for N-1 (no N-2 in CTR-01): not a data problem, so no limit.
    """
    limits = []
    for indicator_id, indicator in REGISTRY.items():
        for period in PERIODS:
            if indicator.two_years and period not in PREVIOUS_PERIOD:
                continue
            result = checked_compute(indicator_id, balance_sheet, period, blocked)
            if result.status != COMPUTED:
                limits.append(indicator_limit(result))
    return limits


def any_indicator_computable(balance_sheet: dict[str, Any], blocked: Inputs = frozenset()) -> bool:
    """True when at least one indicator of the registry is computable for N."""
    return any(checked_compute(indicator_id, balance_sheet, "n", blocked).status == COMPUTED
               for indicator_id in REGISTRY)


# --- the tool ---------------------------------------------------------------------------------


class CalculatorTool(Tool):
    """``calculer``. ``indicators=True``: indicator mode while a balance sheet is available."""

    def __init__(self, indicators: bool = False):
        super().__init__(name="calculer", description=FREE_DESCRIPTION, parameters=FREE_PARAMETERS)
        self.indicators = indicators
        self.calculator = Calculator()

    def _balance_sheet(self) -> dict[str, Any] | None:
        return _CURRENT.get() if self.indicators else None

    def schema(self) -> dict:
        if self._balance_sheet() is None:
            return super().schema()
        return {"name": self.name, "description": INDICATOR_DESCRIPTION, "parameters": INDICATOR_PARAMETERS}

    def _free(self, formule: str) -> dict:
        if len(formule) > MAX_FORMULA_CHARS:
            raise ValueError("Formule trop longue : " + str(MAX_FORMULA_CHARS) + " caractères maximum.")
        resultat = round(self.calculator.calculate(formule), 2)
        return {"formule": formule, "resultat": resultat, "source": FREE_SOURCE}

    def execute(self, arguments):
        balance_sheet = self._balance_sheet()
        if balance_sheet is None:
            if "indicator_id" in arguments or "period" in arguments:
                raise ValueError("aucun bilan normalisé pour cette analyse : indicator_id indisponible, "
                                 "utilise formule.")
            return self._free(arguments["formule"])

        has_indicator, has_formula = "indicator_id" in arguments, "formule" in arguments
        if has_indicator == has_formula:
            raise ValueError("donne soit indicator_id (avec period si besoin), soit formule, pas les deux.")
        if has_formula:
            if "period" in arguments:
                raise ValueError("period va avec indicator_id, pas avec formule.")
            output = self._free(arguments["formule"])
            log.info("calculator_call mode=%s", ORIGIN_ADHOC)
            return {**output, "origine": ORIGIN_ADHOC, "source": ADHOC_SOURCE}

        indicator_id, period = arguments["indicator_id"], arguments.get("period", "n")
        output = indicator_result(indicator_id, balance_sheet, period)
        log.info("calculator_call mode=%s indicator=%s period=%s status=%s", ORIGIN_INDICATOR,
                 indicator_id, period, output.get("statut", COMPUTED))
        return output


CALCULATOR_TOOL = CalculatorTool()
BILAN_CALCULATOR_TOOL = CalculatorTool(indicators=True)

__all__ = [
    "BILAN_CALCULATOR_TOOL",
    "CALCULATOR_TOOL",
    "MAX_FORMULA_CHARS",
    "CalculatorTool",
    "any_indicator_computable",
    "balance_sheet_available",
    "checked_compute",
    "current_balance_sheet",
    "current_blocked",
    "indicator_limit",
    "indicator_limits",
    "indicator_result",
    "limit_fields",
    "numeric_formula",
]
