// UX-02: what the dashboard shows. Only figures the API delivers as values (read in the balance sheet or computed by
// the code): never a number found in a sentence, never an estimate, and no chart when one of its figures is missing.

import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { MAX_CARDS, barOf, scaleOf, shareOf, toDashboard } from '../../src/report/dashboard.ts'
import type { Chart, Dashboard } from '../../src/report/dashboard.ts'
import { toReport } from '../../src/report/model.ts'
import type { FindingV2 } from '../../src/types.ts'
import {
  ALWAYS, computed, currentRatio, customers, demoCompany, grossMargin, growth, netMargin, operatingMargin, stocks,
  suppliers, workingCapital,
} from '../demoCompany.ts'
import { readFixtureV2 } from '../paths.ts'

function dashboardOf(raw: unknown): Dashboard {
  const outcome = toReport(raw)
  if (!outcome.ok) throw new Error(outcome.code)
  return toDashboard(outcome.report)
}

const cards = (dashboard: Dashboard) => dashboard.cards.map((card) => card.finding.indicatorId)
const charts = (...findings: FindingV2[]) => dashboardOf(demoCompany(findings)).charts
const rows = (chart: Chart) => chart.rows.map((row) => [row.key, ...row.parts.map((part) => part.value)])

describe('the cards', () => {
  test('the main indicators, in a fixed order whatever the order of the analysis', () => {
    const expected = ['growth.revenue_yoy_pct', 'profitability.gross_margin_pct', 'profitability.operating_margin_pct',
      'profitability.net_margin_pct', 'liquidity.current_ratio', 'efficiency.receivables_days']
    assert.deepEqual(cards(dashboardOf(demoCompany())), expected)
    assert.deepEqual(cards(dashboardOf(demoCompany(ALWAYS.map((make) => make()).reverse()))), expected)
  })

  test('six at most: the other indicators only take a free place', () => {
    const all = [stocks(), workingCapital(), suppliers(), ...ALWAYS.map((make) => make())]
    const { cards: shown, hidden } = dashboardOf(demoCompany(all))
    assert.equal(MAX_CARDS, 6)
    assert.equal(shown.length, 6)
    assert.equal(hidden, 3)
    assert.deepEqual(cards(dashboardOf(demoCompany([stocks(), growth()]))),
      ['growth.revenue_yoy_pct', 'efficiency.inventory_days'])
  })

  test('each card keeps its finding and says if it is good or bad', () => {
    const [first, second] = dashboardOf(demoCompany()).cards
    assert.deepEqual([first.kind, first.finding.id], ['good', 'F1'])
    assert.deepEqual([second.kind, second.finding.id], ['bad', 'F2'])
  })

  test('the example of the contract: every finding with a value, none of the others', () => {
    const { cards: shown } = dashboardOf(readFixtureV2())
    assert.ok(shown.length > 0 && shown.every((card) => card.finding.figure?.kind === 'value'))
  })

  test('a figure written as text is not a value: no card', () => {
    const sentence = { ...growth(), origin: 'ai', value: null, inputs: [], formula_latex: null, figure_text: '20 % contre 25 %' }
    assert.deepEqual(dashboardOf(demoCompany([sentence as FindingV2])), { cards: [], hidden: 1, charts: [] })
  })

  test('the other figures are counted, also those written as text', () => {
    const sentence = { ...growth(), id: 'F20', origin: 'ai', value: null, inputs: [], formula_latex: null, figure_text: '20 % contre 25 %' }
    assert.equal(dashboardOf(demoCompany([...ALWAYS.map((make) => make()), stocks(), sentence as FindingV2])).hidden, 2)
  })

  test('two findings about the same indicator give one card', () => {
    const again = { ...growth(), id: 'F21' }
    const { cards } = dashboardOf(demoCompany([growth(), again, stocks(), { ...stocks(), id: 'F22' }]))
    assert.deepEqual(cards.map(({ finding }) => finding.id), [growth().id, stocks().id])
  })

  test('the figure of the previous year is not shown as the one of this year', () => {
    const before = grossMargin()
    before.value = { number: 25, unit: 'percent' }
    before.inputs = before.inputs.map((line) => ({ ...line, period: 'n_minus_1' }) as (typeof before.inputs)[number])
    assert.deepEqual(cards(dashboardOf(demoCompany([before]))), [])
    assert.deepEqual(charts(before, operatingMargin(), netMargin()).map((chart) => chart.rows.length), [2])
  })
})

describe('the charts', () => {
  test('the demo company: three charts, and a fourth when the analysis gives the delays', () => {
    assert.deepEqual(dashboardOf(demoCompany()).charts.map((chart) => chart.id), ['revenue', 'margins', 'shortTerm'])
    const all = [...ALWAYS.map((make) => make()), suppliers(), stocks()]
    assert.deepEqual(charts(...all).map((chart) => chart.id), ['revenue', 'margins', 'shortTerm', 'days'])
  })

  test('sales: the two years, as read in the balance sheet', () => {
    const [chart] = charts(growth())
    assert.deepEqual(rows(chart), [['previousYear', 6000000], ['currentYear', 7200000]])
    assert.deepEqual(chart.note, { kind: 'value', number: 20, unit: 'percent' })
  })

  test('margins: what is left after each step, in the order of the income statement', () => {
    const [chart] = charts(netMargin(), grossMargin(), operatingMargin())
    assert.deepEqual(rows(chart), [['grossMargin', 20], ['operatingMargin', 0.9], ['netMargin', 0.44]])
    assert.equal(chart.unit, 'percent')
  })

  test('short term: what is owned against the four debts, on the same scale', () => {
    const [chart] = charts(currentRatio())
    assert.deepEqual(rows(chart), [['owned', 1945800], ['owed', 635900, 694400, 190000, 30000]])
    assert.deepEqual(chart.rows[1].parts.map((part) => part.key), ['overdraft', 'suppliers', 'taxes', 'other'])
    assert.deepEqual(chart.note, { kind: 'value', number: 1.26, unit: 'ratio' })
  })

  test('delays: customers, stocks, suppliers', () => {
    const [chart] = charts(suppliers(), customers(), stocks())
    assert.deepEqual(rows(chart), [['customers', 80.54], ['stocks', 19.01], ['suppliers', 41.15]])
    assert.equal(chart.unit, 'days')
  })

  test('one bar alone is not a chart: the card already says it', () => {
    assert.deepEqual(charts(netMargin(), customers()), [])
  })

  const missing: [string, (finding: FindingV2) => void][] = [
    ['a line is missing', (finding) => { finding.inputs = finding.inputs.slice(0, -1) }],
    ['a line is not a number', (finding) => { finding.inputs[0].value = Number.NaN }],
    ['the inputs are absent', (finding) => { delete (finding as Partial<FindingV2>).inputs }],
    ['the figure was not computed by the code', (finding) => { finding.origin = 'ai' }],
    ['the indicator has no value', (finding) => { finding.value = null }],
  ]
  for (const [why, change] of missing) {
    test(`${why}: no chart, never a partial one`, () => {
      const sales = growth()
      const debts = currentRatio()
      change(sales)
      change(debts)
      assert.deepEqual(charts(sales, debts), [])
    })
  }

  test('nothing but zeros: no chart', () => {
    const sales = growth()
    sales.inputs.forEach((line) => { line.value = 0 })
    assert.deepEqual(charts(sales), [])
  })

  test('the sector is never compared on the delays, whatever the contract example shows (D33)', () => {
    const shown = dashboardOf(readFixtureV2()).charts
    assert.deepEqual(shown.map((chart) => chart.id), ['revenue'])
  })

  test('a v1 result has no value: nothing to draw', () => {
    const v1 = {
      answer: '', trace: [], documents: [], pending: [],
      groups: [{ type: 'bon', title: '', findings: [{ texte: 'Le CA progresse.', source: 'x', source_affichee: 'x', chiffre: '19,05 %',
        formule: null, agent: 'bilan', fictive: false }] }],
    }
    assert.deepEqual(dashboardOf(v1), { cards: [], hidden: 1, charts: [] })
  })
})

describe('the length of the bars', () => {
  const chart = (...values: number[]): Chart => {
    const lines = values.map((value, i) => computed(`F${i}`, ['profitability.gross_margin_pct', 'profitability.operating_margin_pct',
      'profitability.net_margin_pct'][i], 'bad', value, 'percent', [['income_statement.revenue', 1, 'x', 1]]))
    return charts(...lines)[0]
  }
  const bars = (shown: Chart) => shown.rows.map((row) => barOf(row, scaleOf(shown)))

  test('from zero, and the longest one takes the whole width', () => {
    assert.deepEqual(bars(chart(20, 10, 5)), [{ left: 0, width: 100 }, { left: 0, width: 50 }, { left: 0, width: 25 }])
  })

  test('a loss goes to the left of zero', () => {
    assert.deepEqual(bars(chart(30, -10, -10)), [{ left: 25, width: 75 }, { left: 0, width: 25 }, { left: 0, width: 25 }])
  })

  test('only losses: zero is on the right', () => {
    assert.deepEqual(bars(chart(-10, -20, -40)), [{ left: 75, width: 25 }, { left: 50, width: 50 }, { left: 0, width: 100 }])
  })

  test('several parts: the bar is their sum', () => {
    const [shown] = charts(currentRatio())
    const [owned, owed] = bars(shown)
    assert.equal(owned.width, 100)
    assert.ok(Math.abs(owed.width - (1550300 / 1945800) * 100) < 1e-9)
  })

  test('the parts fill their bar, also when the value is below 1', () => {
    const shown = [...charts(currentRatio()), ...charts(operatingMargin(), netMargin())].flatMap((one) => one.rows)
    for (const row of shown) {
      assert.ok(Math.abs(row.parts.reduce((sum, part) => sum + shareOf(part, row), 0) - 1) < 1e-9)
    }
  })
})
