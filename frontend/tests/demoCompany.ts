// The findings that an analysis of the demo company gives (data/bilan.pdf), in the CTR-02 format: the values and the
// lines are those the code computes (backend/indicators) from that balance sheet. analysis_v2.json, the example of the
// contract, describes another company and has fewer indicators.

import type { FindingV2, InputV2, ResultV2 } from '../src/types.ts'
import { readFixtureV2 } from './paths.ts'

type Line = [field: string, value: number, label: string, page: number, period?: 'n' | 'n_minus_1']

const REVENUE: Line = ['income_statement.revenue', 7200000, 'Chiffre d’affaires net', 2]
const PURCHASES: Line = ['income_statement.cost_of_goods_sold', 5760000, 'Achats consommés de marchandises', 2]
const SUPPLIERS: Line = ['balance_sheet.liabilities.trade_payables', 694400, 'Dettes fournisseurs', 1]

const input = ([field, value, label, page, period = 'n']: Line): InputV2 => ({
  field, period, value, source: { type: 'balance_sheet', document: 'bilan.pdf', page, label, fictitious: false },
})

export function computed(id: string, indicatorId: string, kind: 'bad' | 'good', number: number, unit: string,
  lines: Line[]): FindingV2 {
  const inputs = lines.map(input)
  return {
    id, agent: 'bilan', kind, origin: 'computed', text: `Constat sur ${indicatorId}.`, indicator_id: indicatorId,
    value: { number, unit }, formula_latex: '\\frac{A}{B}', inputs, assumptions: [],
    sources: inputs.map((line) => line.source), fictitious: false, text_numbers: [],
  }
}

export const growth = () => computed('F1', 'growth.revenue_yoy_pct', 'good', 20, 'percent',
  [REVENUE, ['income_statement.revenue', 6000000, 'Chiffre d’affaires net', 2, 'n_minus_1']])
export const grossMargin = () => computed('F2', 'profitability.gross_margin_pct', 'bad', 20, 'percent', [REVENUE, PURCHASES])
export const operatingMargin = () => computed('F3', 'profitability.operating_margin_pct', 'bad', 0.9, 'percent',
  [['income_statement.operating_income', 65000, 'Résultat d’exploitation', 2], REVENUE])
export const netMargin = () => computed('F4', 'profitability.net_margin_pct', 'bad', 0.44, 'percent',
  [['income_statement.net_income', 31500, 'RÉSULTAT NET', 2], REVENUE])
export const currentRatio = () => computed('F5', 'liquidity.current_ratio', 'bad', 1.26, 'ratio', [
  ['balance_sheet.assets.total_current_assets', 1945800, 'Total actif circulant', 1],
  ['balance_sheet.liabilities.bank_overdrafts', 635900, 'Concours bancaires courants (découvert)', 1], SUPPLIERS,
  ['balance_sheet.liabilities.tax_and_social_liabilities', 190000, 'Dettes fiscales et sociales', 1],
  ['balance_sheet.liabilities.other_liabilities', 30000, 'Autres dettes', 1],
])
export const customers = () => computed('F6', 'efficiency.receivables_days', 'bad', 80.54, 'days',
  [['balance_sheet.assets.trade_receivables', 1588800, 'Créances clients', 1], REVENUE])
export const suppliers = () => computed('F7', 'efficiency.payables_days', 'bad', 41.15, 'days',
  [SUPPLIERS, PURCHASES, ['income_statement.external_charges', 400000, 'Autres achats et charges externes', 2]])
export const stocks = () => computed('F8', 'efficiency.inventory_days', 'good', 19.01, 'days',
  [['balance_sheet.assets.inventories', 300000, 'Stocks de marchandises', 1], PURCHASES])
export const workingCapital = () => computed('F9', 'liquidity.working_capital', 'good', 395500, 'EUR', [
  ['balance_sheet.equity.total_equity', 590500, 'Total capitaux propres', 1],
  ['balance_sheet.liabilities.bank_loans', 150000, 'Emprunts bancaires', 1],
  ['balance_sheet.assets.total_fixed_assets', 345000, 'Total actif immobilisé', 1],
])

// The six indicators the code asks a finding for (SCREEN_RULES, backend/agents/finding_rules.py)
export const ALWAYS = [growth, currentRatio, grossMargin, operatingMargin, netMargin, customers]

export function demoCompany(findings: FindingV2[] = ALWAYS.map((make) => make())): ResultV2 {
  return { ...(readFixtureV2() as ResultV2), findings, limits: [] }
}
