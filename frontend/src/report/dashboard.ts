// What the dashboard shows (UX-02): a few cards and up to four charts, made only of the values of the findings
// (CTR-02), which come from a document or from the code. A number found in a sentence is never used: the screen could
// not know what it stands for. The sales and the short term need all their lines; the margins and the days, two bars.
// Pure module (tests/unit/dashboard.test.ts).

import type { InputV2 } from '../types.ts'
import type { Figure, Report, ReportFinding, ReportKind } from './model.ts'

export const MAX_CARDS = 6

export type ChartId = 'revenue' | 'margins' | 'shortTerm' | 'days'
export type RowKey = 'previousYear' | 'currentYear' | 'grossMargin' | 'operatingMargin' | 'netMargin' | 'owned' | 'owed'
  | 'customers' | 'stocks' | 'suppliers'
// `company` and `before`: a bar in one part, named by its row
export type PartKey = 'company' | 'before' | 'overdraft' | 'suppliers' | 'taxes' | 'other'

export interface Card { finding: ReportFinding; kind: ReportKind }
export interface Part { key: PartKey; value: number }
export interface Row { key: RowKey; parts: Part[] }

export interface Chart {
  id: ChartId
  // `amount`: as printed in the balance sheet. The findings give neither its currency nor its unit (euros, thousands
  // of euros…): `inputs` are the printed values, `value` alone is multiplied (API_CONTRACT.md, CTR-02)
  unit: 'amount' | 'percent' | 'days'
  rows: Row[]
  // The value of the indicator the chart explains, repeated in words under its title
  note: Extract<Figure, { kind: 'value' }> | null
  // The lines of the balance sheet behind the figures
  inputs: InputV2[]
}

export interface Dashboard { cards: Card[]; hidden: number; charts: Chart[] }

type Find = (indicatorId: string) => ReportFinding | null

// The six the code asks a finding for (SCREEN_RULES, backend/agents/finding_rules.py), sales first
const MAIN_INDICATORS = ['growth.revenue_yoy_pct', 'profitability.gross_margin_pct', 'profitability.operating_margin_pct',
  'profitability.net_margin_pct', 'liquidity.current_ratio', 'efficiency.receivables_days']

const valueOf = (finding: ReportFinding) =>
  finding.figure?.kind === 'value' && Number.isFinite(finding.figure.number) ? finding.figure : null

// A finding may be about the previous year only (every line of N-1): it stays in its tab
const ofLastYear = (finding: ReportFinding): boolean =>
  finding.inputs.length > 0 && finding.inputs.every((input) => input.period === 'n_minus_1')

function lineOf(finding: ReportFinding | null, field: string, period: 'n' | 'n_minus_1' = 'n'): InputV2 | null {
  const input = finding?.inputs.find((line) => line.field === field && line.period === period)
  return input && Number.isFinite(input.value) ? input : null
}

const bar = (key: RowKey, value: number, part: PartKey = 'company'): Row => ({ key, parts: [{ key: part, value }] })

function revenueChart(find: Find): Chart | null {
  const growth = find('growth.revenue_yoy_pct')
  const before = lineOf(growth, 'income_statement.revenue', 'n_minus_1')
  const now = lineOf(growth, 'income_statement.revenue')
  if (!growth || !before || !now) return null
  return {
    id: 'revenue', unit: 'amount', note: valueOf(growth), inputs: [before, now],
    rows: [bar('previousYear', before.value, 'before'), bar('currentYear', now.value)],
  }
}

// One bar per indicator found. One alone is not a chart: its card already says it.
function indicatorChart(id: ChartId, unit: Chart['unit'], indicators: [RowKey, string][], find: Find): Chart | null {
  const found = indicators.flatMap(([key, indicatorId]) => {
    const finding = find(indicatorId)
    const value = finding && valueOf(finding)
    return finding && value ? [{ row: bar(key, value.number), inputs: finding.inputs }] : []
  })
  if (found.length < 2) return null
  return { id, unit, note: null, rows: found.map((item) => item.row), inputs: found.flatMap((item) => item.inputs) }
}

const DEBTS: [PartKey, string][] = [
  ['overdraft', 'balance_sheet.liabilities.bank_overdrafts'], ['suppliers', 'balance_sheet.liabilities.trade_payables'],
  ['taxes', 'balance_sheet.liabilities.tax_and_social_liabilities'], ['other', 'balance_sheet.liabilities.other_liabilities'],
]

function shortTermChart(find: Find): Chart | null {
  const ratio = find('liquidity.current_ratio')
  const owned = lineOf(ratio, 'balance_sheet.assets.total_current_assets')
  const owed = DEBTS.flatMap(([key, field]) => {
    const line = lineOf(ratio, field)
    return line ? [{ key, line }] : []
  })
  // A debt left out would make the bar too short
  if (!ratio || !owned || owed.length < DEBTS.length) return null
  return {
    id: 'shortTerm', unit: 'amount', note: valueOf(ratio), inputs: [owned, ...owed.map(({ line }) => line)],
    rows: [bar('owned', owned.value), { key: 'owed', parts: owed.map(({ key, line }) => ({ key, value: line.value })) }],
  }
}

export const totalOf = (row: Row): number => row.parts.reduce((sum, part) => sum + part.value, 0)

// The part of the bar, from 0 to 1. Not the value itself: below 1 in all, `flex-grow` leaves the bar partly empty (CSS)
export const shareOf = (part: Part, row: Row): number => Math.abs(part.value / totalOf(row))

export function toDashboard(report: Report): Dashboard {
  const all: Card[] = (['bad', 'good'] as const).flatMap((kind) => report.findings[kind].map((finding) => ({ finding, kind })))
  // One card per indicator: a second finding about it would repeat the same figure
  const seen = new Set<string>()
  const shown = all.filter(({ finding }) => {
    if (!valueOf(finding) || ofLastYear(finding)) return false
    if (finding.indicatorId === null) return true
    if (seen.has(finding.indicatorId)) return false
    seen.add(finding.indicatorId)
    return true
  })
  const main = MAIN_INDICATORS.flatMap((id) => shown.find(({ finding }) => finding.indicatorId === id) ?? [])
  const cards = [...main, ...shown.filter((card) => !main.includes(card))].slice(0, MAX_CARDS)

  const find: Find = (id) =>
    shown.find(({ finding }) => finding.indicatorId === id && finding.origin === 'computed')?.finding ?? null
  const charts = [
    revenueChart(find),
    indicatorChart('margins', 'percent', [['grossMargin', 'profitability.gross_margin_pct'],
      ['operatingMargin', 'profitability.operating_margin_pct'], ['netMargin', 'profitability.net_margin_pct']], find),
    shortTermChart(find),
    indicatorChart('days', 'days', [['customers', 'efficiency.receivables_days'], ['stocks', 'efficiency.inventory_days'],
      ['suppliers', 'efficiency.payables_days']], find),
  ].filter((chart): chart is Chart => chart !== null && chart.rows.some((row) => totalOf(row) !== 0))

  // Every figure of the two tabs, also those written as text
  const figures = all.filter(({ finding }) => finding.figure !== null).length
  return { cards, hidden: figures - cards.length, charts }
}

// --- the drawing: lengths from zero, in percent of the width ------------------------------------

export interface Scale { min: number; max: number }

export function scaleOf(chart: Chart): Scale {
  const totals = chart.rows.map(totalOf)
  return { min: Math.min(0, ...totals), max: Math.max(0, ...totals) }
}

export function barOf(row: Row, { min, max }: Scale): { left: number; width: number } {
  const total = totalOf(row)
  const share = (value: number) => (value / (max - min)) * 100
  return { left: share(Math.min(total, 0) - min), width: share(Math.abs(total)) }
}
