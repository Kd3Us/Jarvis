"""DAT-02: consistency checks of a normalized balance sheet (CTR-01), before any analysis.

    anomalies = validate(sheet)   # [{code, severity, field, period, check, message}]

- ``SCHEMA_INVALID`` (error): the document does not follow CTR-01 (validator of ``schema.py``).
  Nothing else is checked then: the structure cannot be trusted.
- ``UNIT_MULTIPLIER_NOT_REPORTED`` (warning): rule 2 of docs/schemas/balance_sheet.md.
- ``N_MINUS_1_ABSENT`` (warning): every N-1 amount is ``missing``; the N-1 checks are skipped.
- ``NON_FINITE_AMOUNT`` (error): NaN or infinity (accepted by the schema and by ``json.loads``).
- ``NEGATIVE_AMOUNT`` (error): rule 4, on ``reported`` amounts only.
- ``IDENTITY_MISMATCH`` (error; warning for ``net_income``, which exceptional items or employee
  profit-sharing, not modelled by CTR-01, can explain) and ``IDENTITY_UNVERIFIABLE`` (info):
  14 accounting identities per year, computed on the amounts as printed.

Rounding tolerance: 0.5 x the number of printed amounts in the identity, in the printed unit
(each printed amount may be rounded by up to half a unit). A ``missing`` or ``ambiguous`` value
is never replaced by 0 nor by a candidate: the check becomes unverifiable. The input is only
read, and no exception is raised on an invalid document.

Used by ``run_analysis`` (DAT-07): ``faulty_inputs`` gives the (field, period) pairs that no
indicator may read. Also used by ``services.balance_sheet_reader`` (INT-01), to know whether at least
one indicator is computable.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from indicators.balance_sheet import LINE_ITEMS, LINE_NAMES_FR, PERIODS, line_value

from .schema import validator

ERROR, WARNING, INFO = "error", "warning", "info"
HALF_UNIT = 0.5
FLOAT_EPSILON = 1e-6  # float noise on sums of amounts with cents, far below one cent
MAX_SCHEMA_DETAIL = 200

YEAR_LABELS = {"n": "N", "n_minus_1": "N-1"}

# Rule 4 of the guide: only these amounts may be negative.
MAY_BE_NEGATIVE = frozenset({
    "income_statement.operating_income",
    "income_statement.financial_result",
    "income_statement.income_before_tax",
    "income_statement.net_income",
    "balance_sheet.equity.net_income_for_year",
    "balance_sheet.equity.reserves",
    "balance_sheet.equity.total_equity",
})

ASSET, EQUITY, DEBT, INCOME = "balance_sheet.assets.", "balance_sheet.equity.", "balance_sheet.liabilities.", "income_statement."
TOTAL_PASSIF = "balance_sheet.total_equity_and_liabilities"


@dataclass(frozen=True)
class Identity:
    """``field`` = sum of ``sign x term``. ``check`` is the stable id carried by the anomaly."""

    check: str
    label: str
    field: str
    terms: tuple[tuple[int, str], ...]
    formula: str
    severity: str = ERROR
    note: str = ""

    @property
    def tolerance(self) -> float:
        return HALF_UNIT * (len(self.terms) + 1)


IDENTITIES: tuple[Identity, ...] = (
    Identity("total_fixed_assets", "Total actif immobilisé", ASSET + "total_fixed_assets",
             ((1, ASSET + "intangible_assets"), (1, ASSET + "tangible_assets_net"), (1, ASSET + "financial_assets")),
             "immobilisations incorporelles + corporelles + financières"),
    Identity("total_current_assets", "Total actif circulant", ASSET + "total_current_assets",
             ((1, ASSET + "inventories"), (1, ASSET + "trade_receivables"), (1, ASSET + "other_receivables"),
              (1, ASSET + "cash")),
             "stocks + créances clients + autres créances + disponibilités"),
    Identity("total_assets", "Total actif", ASSET + "total_assets",
             ((1, ASSET + "total_fixed_assets"), (1, ASSET + "total_current_assets")),
             "actif immobilisé + actif circulant"),
    Identity("total_equity", "Total capitaux propres", EQUITY + "total_equity",
             ((1, EQUITY + "share_capital"), (1, EQUITY + "reserves"), (1, EQUITY + "net_income_for_year")),
             "capital social + réserves + résultat de l'exercice"),
    Identity("total_liabilities", "Total dettes", DEBT + "total_liabilities",
             ((1, DEBT + "bank_loans"), (1, DEBT + "bank_overdrafts"), (1, DEBT + "trade_payables"),
              (1, DEBT + "tax_and_social_liabilities"), (1, DEBT + "other_liabilities")),
             "emprunts + découverts + fournisseurs + dettes fiscales et sociales + autres dettes"),
    Identity("total_equity_and_liabilities", "Total passif", TOTAL_PASSIF,
             ((1, EQUITY + "total_equity"), (1, DEBT + "total_liabilities")),
             "capitaux propres + dettes"),
    Identity("assets_equal_liabilities", "Total passif", TOTAL_PASSIF,
             ((1, ASSET + "total_assets"),),
             "total actif"),
    Identity("total_operating_income", "Total produits d'exploitation", INCOME + "total_operating_income",
             ((1, INCOME + "revenue"), (1, INCOME + "other_operating_income")),
             "chiffre d'affaires + autres produits d'exploitation"),
    Identity("total_operating_expenses", "Total charges d'exploitation", INCOME + "total_operating_expenses",
             ((1, INCOME + "cost_of_goods_sold"), (1, INCOME + "external_charges"), (1, INCOME + "taxes_other_than_income"),
              (1, INCOME + "personnel_costs"), (1, INCOME + "depreciation")),
             "achats consommés + charges externes + impôts et taxes + salaires + dotations"),
    Identity("operating_income", "Résultat d'exploitation", INCOME + "operating_income",
             ((1, INCOME + "total_operating_income"), (-1, INCOME + "total_operating_expenses")),
             "produits d'exploitation − charges d'exploitation"),
    Identity("financial_result", "Résultat financier", INCOME + "financial_result",
             ((1, INCOME + "financial_income"), (-1, INCOME + "financial_expenses")),
             "produits financiers − charges financières"),
    Identity("income_before_tax", "Résultat courant avant impôt", INCOME + "income_before_tax",
             ((1, INCOME + "operating_income"), (1, INCOME + "financial_result")),
             "résultat d'exploitation + résultat financier"),
    Identity("net_income", "Résultat net", INCOME + "net_income",
             ((1, INCOME + "income_before_tax"), (-1, INCOME + "income_tax")),
             "résultat courant avant impôt − impôt sur les bénéfices",
             severity=WARNING,
             note=" Un résultat exceptionnel ou une participation des salariés, dont ce contrôle ne "
                  "tient pas compte, peuvent expliquer cet écart."),
    Identity("net_income_matches_balance_sheet", "Résultat de l'exercice (bilan)", EQUITY + "net_income_for_year",
             ((1, INCOME + "net_income"),),
             "résultat net du compte de résultat"),
)


def validate(normalized: Any) -> list[dict[str, Any]]:
    """Anomalies of ``normalized`` (CTR-01). Never modifies it, never raises on a bad document."""
    schema_anomalies = _schema_anomalies(normalized)
    if schema_anomalies:
        return schema_anomalies

    anomalies: list[dict[str, Any]] = []
    unit = normalized["document"]["unit_multiplier"]
    if unit["status"] != "reported":
        anomalies.append(_anomaly(
            "UNIT_MULTIPLIER_NOT_REPORTED", WARNING, "document.unit_multiplier", None, None,
            f"L'unité des montants n'est pas lue avec certitude (statut {unit['status']} : "
            f"{unit['reason']}). Aucun montant ne peut servir à un calcul en devise (règle 2) ; "
            "les contrôles de cohérence sont faits en unité imprimée."))

    periods = list(PERIODS)
    if all(line_value(normalized, path, "n_minus_1")["status"] == "missing" for path in LINE_ITEMS):
        periods.remove("n_minus_1")
        anomalies.append(_anomaly(
            "N_MINUS_1_ABSENT", WARNING, None, "n_minus_1", None,
            "Aucun montant de l'exercice N-1 n'a pu être lu : les contrôles et les comparaisons "
            "avec N-1 sont impossibles."))

    for period in periods:
        anomalies.extend(_amount_anomalies(normalized, period))
    for period in periods:
        for identity in IDENTITIES:
            found = _check_identity(normalized, identity, period)
            if found is not None:
                anomalies.append(found)
    return anomalies


def faulty_inputs(anomalies: list[dict[str, Any]]) -> frozenset[tuple[str, str]]:
    """(CTR-01 line, period) pairs at fault in the ``error`` anomalies of ``validate``.

    A wrong identity puts every line it reads at fault for that year: which one is wrong cannot
    be known. A non-finite amount means a broken extraction: it puts at fault its own line and
    every line of the identities that read it (they can no longer be checked). Negative amounts
    are already refused by the indicator engine (rule 4); warnings and unverifiable checks
    block nothing.
    """
    by_check = {identity.check: identity for identity in IDENTITIES}
    faulty: set[tuple[str, str]] = set()
    for anomaly in anomalies:
        if anomaly["severity"] != ERROR or anomaly["period"] is None:
            continue
        if anomaly["code"] == "IDENTITY_MISMATCH":
            faulty.update((path, anomaly["period"]) for path in _identity_lines(by_check[anomaly["check"]]))
        elif anomaly["code"] == "NON_FINITE_AMOUNT":
            faulty.add((anomaly["field"], anomaly["period"]))
            for identity in IDENTITIES:
                lines = _identity_lines(identity)
                if anomaly["field"] in lines:
                    faulty.update((path, anomaly["period"]) for path in lines)
    return frozenset(faulty)


def _identity_lines(identity: Identity) -> list[str]:
    return [identity.field] + [path for _sign, path in identity.terms]


def _anomaly(code: str, severity: str, field: str | None, period: str | None, check: str | None,
             message: str) -> dict[str, Any]:
    return {"code": code, "severity": severity, "field": field, "period": period, "check": check,
            "message": message}


def _schema_anomalies(document: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for error in validator().iter_errors(document):
        parts = [str(part) for part in error.absolute_path]
        period = None
        if len(parts) > 1 and parts[-1] in PERIODS:
            period = parts.pop()
        field = ".".join(parts) or None
        detail = error.message
        if len(detail) > MAX_SCHEMA_DETAIL:
            detail = detail[:MAX_SCHEMA_DETAIL] + "…"
        where = field if field else "racine du document"
        if period:
            where += f" ({YEAR_LABELS[period]})"
        found.append(_anomaly("SCHEMA_INVALID", ERROR, field, period, None,
                              f"Le document ne respecte pas le schéma CTR-01 ({where}) : {detail}"))
    return found


def _is_finite(value: dict[str, Any]) -> bool:
    return value["status"] == "reported" and math.isfinite(value["value"])


def _amount_anomalies(sheet: dict[str, Any], period: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    year = YEAR_LABELS[period]
    for path in LINE_ITEMS:
        value = line_value(sheet, path, period)
        if value["status"] != "reported":
            continue
        amount = value["value"]
        if not math.isfinite(amount):
            found.append(_anomaly(
                "NON_FINITE_AMOUNT", ERROR, path, period, None,
                f"« {LINE_NAMES_FR[path]} » ({year}) : le montant lu n'est pas un nombre valide, la "
                "lecture du bilan a probablement échoué."))
        elif amount < 0 and path not in MAY_BE_NEGATIVE:
            found.append(_anomaly(
                "NEGATIVE_AMOUNT", ERROR, path, period, None,
                f"« {LINE_NAMES_FR[path]} » ({year}) : montant négatif ({_format(amount)}), alors que "
                "seuls les résultats, les réserves et le total des capitaux propres peuvent l'être. "
                "Un ratio qui utilise ce montant ne doit pas être calculé."))
    return found


def _check_identity(sheet: dict[str, Any], identity: Identity, period: str) -> dict[str, Any] | None:
    year = YEAR_LABELS[period]
    paths = [identity.field] + [path for _sign, path in identity.terms]
    blocking = []
    for path in paths:
        value = line_value(sheet, path, period)
        if not _is_finite(value):
            why = value["status"] if value["status"] != "reported" else "non fini"
            blocking.append(f"{path} ({why})")
    if blocking:
        return _anomaly(
            "IDENTITY_UNVERIFIABLE", INFO, identity.field, period, identity.check,
            f"{identity.label} ({year}) non vérifiable : {', '.join(blocking)}. Aucune valeur "
            "n'est remplacée par 0 ni par un candidat.")

    printed = line_value(sheet, identity.field, period)["value"]
    computed = sum(sign * line_value(sheet, path, period)["value"] for sign, path in identity.terms)
    gap = abs(printed - computed)
    if gap <= identity.tolerance + FLOAT_EPSILON:
        return None
    return _anomaly(
        "IDENTITY_MISMATCH", identity.severity, identity.field, period, identity.check,
        f"{identity.label} ({year}) : {_format(printed)} imprimé, {_format(computed)} attendu "
        f"({identity.formula}). Écart de {_format(gap)}, au-delà de la tolérance d'arrondi de "
        f"{_format(identity.tolerance)} en unité imprimée.{identity.note}")


def _format(amount: float) -> str:
    """French display: 1 183 800, 26 999,25."""
    if float(amount).is_integer():
        text = f"{int(amount):,}"
    else:
        text = f"{amount:,.2f}".rstrip("0")
    return text.replace(",", " ").replace(".", ",")
