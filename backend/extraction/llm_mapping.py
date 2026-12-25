"""The only model call of the extraction: which line of the document is which CTR-01 field.

- The model sees labels and text lines, never an amount: rows are sent as their label only, and
  digits of text lines are masked. It answers with line ids (``L12``, ``T1``) only.
- The PDF text is untrusted data: it goes in the user message only, inside ``<document>``, with
  ``<`` and ``>`` replaced so it cannot close the block. The system message never changes.
- Settings: the provider's own (the role's ``max_tokens``, so reasoning cannot cut the answer),
  temperature 0. An unreadable or truncated answer is retried once with a correction that
  repeats the request (a retry costs about one more full prompt).
- A failure never produces a document: a provider error raises ``ModelUnavailableError`` (message
  from ``services.error_translator``, never the raw exception text, no retry: the providers retry
  themselves); a second unreadable or truncated answer raises ``UnreadableModelAnswerError``.
  Both carry the tokens already spent (``usage``).
"""

from __future__ import annotations

import dataclasses
import json
import logging
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from providers.base import LLMProvider, Usage
from services.error_translator import translate
from services.params import GenerationParams

from .errors import ModelUnavailableError, UnreadableModelAnswerError
from .tables import Layout

log = logging.getLogger(__name__)

PROMPT_FILE = Path(__file__).resolve().parents[1] / "prompts" / "balance_sheet_extraction.md"
MAX_ATTEMPTS = 2
MAX_TEXT_LINES = 60          # text lines sent (titles, company name): bounds the prompt
MAX_LINE_CHARS = 200
MAX_ECHO_CHARS = 2000        # unreadable answer echoed back in the correction turn
CORRECTION = (
    "Ta réponse n'est pas lisible. Réponds uniquement avec l'objet JSON décrit dans <format>, "
    "avec des identifiants de lignes du document ou null, sans aucun autre texte. La demande suit."
)

# Reference labels of docs/schemas/balance_sheet.md, shown next to each field
FIELD_HINTS: dict[str, str] = {
    "balance_sheet.assets.intangible_assets": "Immobilisations incorporelles",
    "balance_sheet.assets.tangible_assets_net": "Immobilisations corporelles (nettes)",
    "balance_sheet.assets.financial_assets": "Immobilisations financières",
    "balance_sheet.assets.total_fixed_assets": "Total actif immobilisé",
    "balance_sheet.assets.inventories": "Stocks de marchandises",
    "balance_sheet.assets.trade_receivables": "Créances clients",
    "balance_sheet.assets.other_receivables": "Autres créances",
    "balance_sheet.assets.cash": "Disponibilités",
    "balance_sheet.assets.total_current_assets": "Total actif circulant",
    "balance_sheet.assets.total_assets": "TOTAL ACTIF",
    "balance_sheet.equity.share_capital": "Capital social",
    "balance_sheet.equity.reserves": "Réserves",
    "balance_sheet.equity.net_income_for_year": "Résultat de l'exercice (au passif)",
    "balance_sheet.equity.total_equity": "Total capitaux propres",
    "balance_sheet.liabilities.bank_loans": "Emprunts bancaires",
    "balance_sheet.liabilities.bank_overdrafts": "Concours bancaires courants (découvert)",
    "balance_sheet.liabilities.trade_payables": "Dettes fournisseurs",
    "balance_sheet.liabilities.tax_and_social_liabilities": "Dettes fiscales et sociales",
    "balance_sheet.liabilities.other_liabilities": "Autres dettes",
    "balance_sheet.liabilities.total_liabilities": "Total dettes",
    "balance_sheet.total_equity_and_liabilities": "TOTAL PASSIF",
    "income_statement.revenue": "Chiffre d'affaires net",
    "income_statement.other_operating_income": "Autres produits d'exploitation",
    "income_statement.total_operating_income": "Total produits d'exploitation",
    "income_statement.cost_of_goods_sold": "Achats consommés de marchandises",
    "income_statement.external_charges": "Autres achats et charges externes",
    "income_statement.taxes_other_than_income": "Impôts et taxes",
    "income_statement.personnel_costs": "Salaires et charges sociales",
    "income_statement.depreciation": "Dotations aux amortissements",
    "income_statement.total_operating_expenses": "Total charges d'exploitation",
    "income_statement.operating_income": "Résultat d'exploitation",
    "income_statement.financial_income": "Produits financiers",
    "income_statement.financial_expenses": "Charges financières (intérêts)",
    "income_statement.financial_result": "Résultat financier",
    "income_statement.income_before_tax": "Résultat courant avant impôt",
    "income_statement.income_tax": "Impôt sur les bénéfices",
    "income_statement.net_income": "RÉSULTAT NET (compte de résultat)",
}

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_FENCED = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


@dataclass
class Mapping:
    """The model's answer as it came, keys checked later: ``lines`` = field -> raw value."""

    company: Any = None
    lines: dict[str, Any] = field(default_factory=dict)
    extra_keys: list[str] = field(default_factory=list)


@dataclass
class MappingResult:
    mapping: Mapping
    usage: Usage
    notes: list[str]


@lru_cache(maxsize=1)
def system_prompt() -> str:
    return PROMPT_FILE.read_text(encoding="utf-8").strip()


def neutralize(text: str) -> str:
    """PDF text made inert: no tag, no control character, one line, bounded length."""
    text = _CONTROL.sub(" ", text).replace("<", "‹").replace(">", "›")
    return " ".join(text.split())[:MAX_LINE_CHARS]


def build_messages(layout: Layout) -> list[dict]:
    fields = "\n".join(f"{path} — {hint}" for path, hint in FIELD_HINTS.items())
    lines: list[str] = []
    text_count = 0
    for line_id in layout.order:
        if line_id in layout.rows:
            row = layout.rows[line_id]
            lines.append(f"{line_id} | p{row.page} | {neutralize(row.label)}")
        elif text_count < MAX_TEXT_LINES:
            text = layout.texts[line_id]
            text_count += 1
            lines.append(f"{line_id} | p{text.page} | {re.sub(r'[0-9]', '#', neutralize(text.text))}")
    user = (
        f"<champs>\n{fields}\n</champs>\n\n<document>\n" + "\n".join(lines) + "\n</document>\n\n"
        "Réponds avec l'objet JSON décrit dans <format>."
    )
    return [{"role": "system", "content": system_prompt()}, {"role": "user", "content": user}]


def parse_reply(text: str) -> Mapping | None:
    """The JSON object of the answer (alone, in a code fence or in text), else None."""
    if not isinstance(text, str):
        return None
    candidates = [text.strip()]
    candidates += _FENCED.findall(text)
    if "{" in text and "}" in text:
        candidates.append(text[text.index("{"): text.rindex("}") + 1])
    for raw in candidates:
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        if isinstance(data, dict) and isinstance(data.get("lines"), dict):
            extra = [str(key) for key in data if key not in ("company_name", "lines")]
            return Mapping(data.get("company_name"), dict(data["lines"]), extra)
    return None


def _params(llm: LLMProvider) -> GenerationParams | None:
    """The provider's own settings with temperature 0 (``max_tokens`` untouched)."""
    params = getattr(llm, "params", None)
    if isinstance(params, GenerationParams):
        return dataclasses.replace(params, temperature=0.0)
    return None


def _unavailable(exc: Exception, usage: Usage) -> ModelUnavailableError:
    """Readable French error from the translated provider error (never the raw text)."""
    echo = translate(exc)
    message = f"Le modèle d'extraction est indisponible : {echo.user_message} Aucun bilan n'est produit."
    return ModelUnavailableError(message, usage, echo.code.value)


def request_mapping(llm: LLMProvider, messages: list[dict]) -> MappingResult:
    """The model's mapping. Raises ModelUnavailableError or UnreadableModelAnswerError."""
    usage = Usage()
    notes: list[str] = []
    params = _params(llm)
    truncated = False
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = llm.complete(messages, params=params)
        except Exception as exc:  # any provider failure becomes one readable extraction error
            log.warning("extraction: appel au modèle en échec (%s)", type(exc).__name__)
            raise _unavailable(exc, usage) from exc
        usage.prompt_tokens += response.usage.prompt_tokens
        usage.completion_tokens += response.usage.completion_tokens
        truncated = response.finish_reason == "length"
        mapping = None if truncated else parse_reply(response.text)
        log.info("extraction: tentative %d, tokens %d/%d, %s", attempt, response.usage.prompt_tokens,
                 response.usage.completion_tokens, "tronquée" if truncated else "lue" if mapping else "illisible")
        if mapping is not None:
            return MappingResult(mapping, usage, notes)
        notes.append(f"Réponse du modèle {'tronquée' if truncated else 'illisible'} (tentative {attempt}).")
        # The correction turn repeats the request: the last user message always carries <document>
        request = next(m["content"] for m in messages if m["role"] == "user")
        messages = [*messages, {"role": "assistant", "content": (response.text or "")[:MAX_ECHO_CHARS]},
                    {"role": "user", "content": f"{CORRECTION}\n\n{request}"}]
    detail = " (réponse tronquée : limite de tokens du rôle atteinte)" if truncated else ""
    raise UnreadableModelAnswerError(
        f"Le modèle n'a pas renvoyé de réponse exploitable après {MAX_ATTEMPTS} tentatives{detail} : "
        "aucun bilan n'est produit.",
        usage,
    )
