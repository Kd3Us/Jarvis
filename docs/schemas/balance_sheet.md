# Normalized balance sheet: field guide (CTR-01)

Schema: [`balance_sheet.schema.json`](balance_sheet.schema.json) (JSON Schema Draft 2020-12).
Examples, in `jarvis_tests/fixtures/`:

- `balance_sheet_demo.json`: the demo `data/bilan.pdf` (Sorvenac Distribution SAS, fictitious,
  DAT-11). The tests compare it with `backend/make_bilan_pdf.py` and with the extraction of the
  PDF; `extraction_fakes.demo_fields` reads its labels. Regenerate it with the PDF.
- `balance_sheet_complete.json`: a complete example, every value `reported`, on the former demo
  company (Mirabel Équipements SAS, fictitious, MVP-21). Frozen on purpose: the indicator,
  calculator, sourcing and contract tests check figures computed from it. It no longer
  describes `data/bilan.pdf`; do not regenerate it from the PDF.
- `balance_sheet_partial.json`: invented, with missing and ambiguous values.

The extraction step turns a balance sheet document into this one structure. Every agent and
screen reads this structure, never the PDF text directly. Every field is required: a value that
could not be read is written as `missing`, never left out.

## Value object

Every value (metadata and amounts) is an object with a `status`:

| `status` | `value` | `source` | Also required |
|---|---|---|---|
| `reported` | the value | `{ "page": 1, "label": "Disponibilités" }` | none |
| `missing` | `null` | `null` | `reason`: why nothing could be read |
| `ambiguous` | `null` | `null` | `reason`, `candidates`: two or more `{ "value", "source" }` |

- `source.page` is 1-based. `source.label` is the label exactly as printed, accents included.
- Each candidate follows the same rules as `value` for that field (for example, a SIREN candidate
  must have 9 digits).
- No other key is allowed anywhere. A misspelt field name makes the document invalid.

```json
"bank_loans": {
  "n": { "status": "ambiguous", "value": null, "source": null,
         "reason": "Two lines could match.",
         "candidates": [
           { "value": 150000, "source": { "page": 1, "label": "Emprunts bancaires" } },
           { "value": 394500, "source": { "page": 1, "label": "Emprunts et dettes financières" } } ] },
  "n_minus_1": { "status": "reported", "value": 200000,
                 "source": { "page": 1, "label": "Emprunts bancaires" } }
}
```

## Rules for consumers (agents, screens, reports)

1. **Never replace a `missing` or `ambiguous` value with 0, a default, an estimate or one of the
   candidates.** Show it as missing or ambiguous, with its `reason`. Any ratio that needs it cannot
   be computed: say so instead of computing it.
2. **If `document.unit_multiplier` is not `reported`, no amount can be used in a calculation**,
   even when every amount is `reported`. The figures can still be displayed as printed, with a
   warning that the unit is unknown.
3. Amounts are copied **as printed**. The amount in currency units is
   `value × document.unit_multiplier`. Only the extraction step may choose a candidate, and it then
   writes the value as `reported` with that candidate's source.
4. Expenses are positive. Only results (`operating_income`, `financial_result`,
   `income_before_tax`, `net_income`, `net_income_for_year`) and two equity lines (`reserves`,
   `total_equity`: negative equity is a real situation) can be negative. Any other negative amount
   is an anomaly: a ratio that needs it is not computed.
5. Always show the `source` (page + label) next to a figure taken from this structure.

## Document fields

| Field | Type of `value` | Notes |
|---|---|---|
| `schema_version` | `"1.x.y"` | plain string, no status |
| `document.source_file` | string | plain string, no status |
| `document.company_name` | non-blank string | |
| `document.siren` | 9 digits, as a string | `missing` when the document has none (the demo PDF has none). Fixtures never contain a real SIREN. |
| `document.currency` | ISO 4217 code, `"EUR"` | |
| `document.unit_multiplier` | `1`, `1000` or `1000000` | never assumed: `missing` or `ambiguous` if the document is not explicit |
| `document.fiscal_years.n`, `.n_minus_1` | `YYYY-MM-DD` | closing date of each year |

## Financial lines

Each line is `{ "n": <value>, "n_minus_1": <value> }`, where `value` is a number (cents allowed).
French labels are those of the demo PDF.

**`balance_sheet.assets`** (Bilan – Actif): `intangible_assets` (Immobilisations incorporelles),
`tangible_assets_net` (Immobilisations corporelles (nettes)), `financial_assets` (Immobilisations
financières), `total_fixed_assets` (Total actif immobilisé), `inventories` (Stocks de marchandises),
`trade_receivables` (Créances clients), `other_receivables` (Autres créances), `cash`
(Disponibilités), `total_current_assets` (Total actif circulant), `total_assets` (TOTAL ACTIF).

**`balance_sheet.equity`** (Capitaux propres): `share_capital` (Capital social), `reserves`
(Réserves), `net_income_for_year` (Résultat de l'exercice), `total_equity` (Total capitaux propres).

**`balance_sheet.liabilities`** (Dettes): `bank_loans` (Emprunts bancaires), `bank_overdrafts`
(Concours bancaires courants (découvert)), `trade_payables` (Dettes fournisseurs),
`tax_and_social_liabilities` (Dettes fiscales et sociales), `other_liabilities` (Autres dettes),
`total_liabilities` (Total dettes).

**`balance_sheet.total_equity_and_liabilities`**: TOTAL PASSIF (equity + liabilities).

**`income_statement`** (Compte de résultat): `revenue` (Chiffre d'affaires net),
`other_operating_income` (Autres produits d'exploitation), `total_operating_income` (Total produits
d'exploitation), `cost_of_goods_sold` (Achats consommés de marchandises), `external_charges`
(Autres achats et charges externes), `taxes_other_than_income` (Impôts et taxes), `personnel_costs`
(Salaires et charges sociales), `depreciation` (Dotations aux amortissements),
`total_operating_expenses` (Total charges d'exploitation), `operating_income` (Résultat
d'exploitation), `financial_income` (Produits financiers), `financial_expenses` (Charges
financières (intérêts)), `financial_result` (Résultat financier), `income_before_tax` (Résultat
courant avant impôt), `income_tax` (Impôt sur les bénéfices), `net_income` (RÉSULTAT NET).

## Validation

```powershell
.\.venv\Scripts\python.exe -m pytest jarvis_tests/test_balance_sheet_schema.py -q
```

`jsonschema` (in `backend/requirements-dev.txt`) is used through `Draft202012Validator`.
The date format is enforced by a `pattern`, so it is checked without a format checker.

## Consistency checks (DAT-02)

`extraction.validation.validate(sheet)` returns a list of anomalies
`{code, severity, field, period, check, message}` (message in French). It only reads the
document and never raises. Called when the balance sheet of an uploaded PDF is read (INT-01) and when
`run_analysis` gets one (DAT-07): a line at fault blocks the indicators that use it.

| `code` | `severity` | When |
|---|---|---|
| `SCHEMA_INVALID` | error | The document does not follow the schema. Nothing else is checked. |
| `IDENTITY_MISMATCH` | error (warning for `net_income`) | An accounting identity is off by more than the tolerance. |
| `IDENTITY_UNVERIFIABLE` | info | A term is `missing`, `ambiguous` or not finite: the identity cannot be checked. |
| `NEGATIVE_AMOUNT` | error | Rule 4, on `reported` amounts (candidates are not checked). |
| `NON_FINITE_AMOUNT` | error | NaN or infinity. |
| `UNIT_MULTIPLIER_NOT_REPORTED` | warning | Rule 2. |
| `N_MINUS_1_ABSENT` | warning | Every N-1 amount is `missing`; the N-1 checks are skipped. |

The 14 identities (stable id in `check`), for N and N-1: total fixed assets, total current
assets, total assets, total equity, total liabilities, total equity and liabilities, assets =
equity and liabilities, total operating income, total operating expenses, operating income,
financial result, income before tax, net income, balance sheet `net_income_for_year` = income
statement `net_income`.

- **Tolerance**: 0.5 × the number of printed amounts in the identity, in the printed unit
  (not multiplied by `unit_multiplier`): each printed amount may be rounded by up to half a
  unit. From 1 (two-amount equalities) to 3 (five-line sums).
- **Never 0**: a `missing` or `ambiguous` term makes the identity unverifiable, which is not a
  mismatch.
- **Limit**: CTR-01 has no exceptional result nor employee profit-sharing line. A real
  statement that has them breaks `net_income = income_before_tax − income_tax`: that mismatch
  is therefore a warning whose message says so.
