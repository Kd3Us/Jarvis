// UX-02: the « Tableau de bord » tab. Every figure of a chart is also written, with its name: the bars are only a
// drawing. A card leads to its finding, where the source is. Written before the implementation (D13).

import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, test, vi } from 'vitest'
import { ReportTabs } from '../../src/components/ReportTabs.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import { toReport } from '../../src/report/model.ts'
import { DEFAULT_TAB } from '../../src/report/tabs.ts'
import type { TabId } from '../../src/report/tabs.ts'
import type { FindingV2 } from '../../src/types.ts'
import { ALWAYS, demoCompany, growth, netMargin, operatingMargin, stocks, suppliers, workingCapital } from '../demoCompany.ts'
import { activeContent, fixture, norm } from './helpers.tsx'

const t = DICTIONARIES.fr

function Screen({ result }: { result: unknown }) {
  const [tab, setTab] = useState<TabId>(DEFAULT_TAB)
  const outcome = toReport(result)
  if (!outcome.ok) throw new Error(outcome.code)
  return <LanguageProvider><ReportTabs report={outcome.report} tab={tab} onTab={setTab} /></LanguageProvider>
}

async function openDashboard(result: unknown = demoCompany(), lang: Lang = 'fr') {
  window.localStorage.setItem('echo.lang', lang)
  const user = userEvent.setup()
  render(<Screen result={result} />)
  await user.click(screen.getByRole('tab', { name: DICTIONARIES[lang].report.tab.dashboard }))
  return { user, panel: screen.getByRole('tabpanel') }
}

const cardsOf = (panel: HTMLElement) =>
  within(within(panel).getByRole('list', { name: t.dashboard.cards })).getAllByRole('listitem')
const chartOf = (panel: HTMLElement, title: string) => within(panel).getByRole('figure', { name: title })
const rowsOf = (chart: HTMLElement) => within(chart).getAllByRole('listitem').map((row) => norm(row.textContent))

describe('the tab', () => {
  test('before the final report, and reached with the keyboard like the others', async () => {
    const user = userEvent.setup()
    render(<Screen result={demoCompany()} />)
    expect(screen.getAllByRole('tab').map((tab) => tab.textContent?.replace(/\d+$/, ''))).toEqual(
      [t.report.tab.bad, t.report.tab.good, t.report.tab.action, t.report.tab.dashboard, t.report.tab.report])
    await user.click(screen.getByRole('tab', { name: new RegExp(t.report.tab.action) }))
    await user.keyboard('{ArrowRight}')
    expect(document.activeElement).toBe(screen.getByRole('tab', { name: t.report.tab.dashboard }))
    expect(within(screen.getByRole('tabpanel')).getAllByRole('figure')).toHaveLength(3)
  })
})

describe('the cards', () => {
  test('the figure, its plain name, and good or bad in words', async () => {
    const { panel } = await openDashboard()
    const cards = cardsOf(panel).map((card) => norm(card.textContent))
    expect(cards).toHaveLength(6)
    expect(cards[0]).toContain('20 %')
    expect(cards[0]).toContain(norm(t.indicators['growth.revenue_yoy_pct'].label))
    expect(cards[0]).toContain(t.report.tab.good)
    expect(cards[5]).toContain('80,54 jours')
    expect(cards[5]).toContain(t.report.tab.bad)
  })

  test('« D’où vient ce chiffre ? » opens the finding, with its proof, and moves the focus there', async () => {
    const { user, panel } = await openDashboard()
    const card = cardsOf(panel)[0]
    await user.click(within(card).getByRole('button', { name: new RegExp(t.dashboard.from.slice(0, 12)) }))
    expect(screen.getByRole('tab', { selected: true }).textContent).toContain(t.report.tab.good)
    const summary = document.activeElement as HTMLElement
    expect(summary.tagName).toBe('SUMMARY')
    expect(summary.closest('details')?.open).toBe(true)
    expect(summary.closest('li')?.textContent).toContain(growth().text)
  })

  test('its tab is already shown when the focus moves: a browser does not focus a hidden element', async () => {
    const { user, panel } = await openDashboard()
    const hidden: (boolean | undefined)[] = []
    const focus = HTMLElement.prototype.focus
    const spy = vi.spyOn(HTMLElement.prototype, 'focus').mockImplementation(function (this: HTMLElement, options) {
      if (this.tagName === 'SUMMARY') hidden.push(this.closest('[role="tabpanel"]')?.hasAttribute('hidden'))
      focus.call(this, options)
    })
    await user.click(within(cardsOf(panel)[0]).getByRole('button'))
    spy.mockRestore()
    expect(hidden).toEqual([false])
  })

  test('the whole finding is brought into view, at once: a smooth scroll would stop on another one', async () => {
    const moved: [string, unknown][] = []
    const { user, panel } = await openDashboard()
    HTMLElement.prototype.scrollIntoView = function (this: HTMLElement, options) { moved.push([this.id || this.tagName, options]) }
    await user.click(within(cardsOf(panel)[0]).getByRole('button'))
    Reflect.deleteProperty(HTMLElement.prototype, 'scrollIntoView')
    expect(moved.slice(-2)).toEqual([
      [`finding-${growth().id}`, { block: 'start', behavior: 'instant' }], ['SUMMARY', { block: 'nearest', behavior: 'instant' }]])
  })

  test('each button says which figure it is about', async () => {
    const { panel } = await openDashboard()
    const names = within(panel).getAllByRole('button').map((button) => norm(button.textContent))
    expect(new Set(names).size).toBe(names.length)
  })

  test('a figure of the fictitious internal data keeps its badge', async () => {
    const example = fixture()
    const internal = example.findings.filter((finding) => finding.fictitious && finding.value)
    const { panel } = await openDashboard({ ...example, findings: [growth(), ...internal] })
    const [real, fictitious] = cardsOf(panel)
    expect(norm(fictitious.textContent)).toContain('38 %')
    expect(fictitious.querySelector('.badge-fictive')).not.toBeNull()
    expect(real.querySelector('.badge-fictive')).toBeNull()
    // Without a plain name, the French sentence of the analysis: said in French by a screen reader, in both languages
    expect(fictitious.querySelectorAll('[lang="fr"]')).toHaveLength(2)
    expect(real.querySelectorAll('[lang="fr"]')).toHaveLength(0)
  })

  test('the figures left out are announced, not silently dropped', async () => {
    const all = [...ALWAYS.map((make) => make()), suppliers(), stocks(), workingCapital()]
    const { panel } = await openDashboard(demoCompany(all))
    expect(cardsOf(panel)).toHaveLength(6)
    expect(norm(panel.textContent)).toContain(norm(t.dashboard.hidden(3)))
  })
})

describe('the charts', () => {
  test('sales: both years are written, the bars are only a drawing', async () => {
    const { panel } = await openDashboard(demoCompany([...ALWAYS.map((make) => make()), workingCapital()]))
    const chart = chartOf(panel, t.dashboard.charts.revenue.title)
    expect(rowsOf(chart)).toEqual(['Année précédente 6 000 000', 'Cette année 7 200 000'])
    for (const drawing of chart.querySelectorAll('.bars__track')) expect(drawing.getAttribute('aria-hidden')).toBe('true')
    expect(norm(chart.textContent)).toContain('20 %')
    expect(norm(chart.textContent)).toContain('bilan.pdf, p. 2')
  })

  // The lines are the printed values (CTR-02): 7 200 in thousands of euros is not 7 200 €
  test('a balance sheet in thousands of euros: the amounts as printed, without a currency, and it is said', async () => {
    const thousands = growth()
    thousands.inputs.forEach((line) => { line.value /= 1000 })
    const { panel } = await openDashboard(demoCompany([thousands, workingCapital()]))
    const chart = chartOf(panel, t.dashboard.charts.revenue.title)
    expect(rowsOf(chart)).toEqual(['Année précédente 6 000', 'Cette année 7 200'])
    expect(chart.textContent).not.toMatch(/€(?!os)/)
    expect(norm(chart.textContent)).toContain(norm(t.dashboard.asPrinted))
  })

  test('a fall in sales is written as a fall, without its sign', async () => {
    const fall = growth()
    fall.value = { number: -8, unit: 'percent' }
    const { panel } = await openDashboard(demoCompany([fall]))
    expect(norm(chartOf(panel, t.dashboard.charts.revenue.title).textContent)).toContain('En baisse de 8 % sur un an.')
  })

  test('short term: each of the four debts has its name, its amount and its color', async () => {
    const { panel } = await openDashboard()
    const chart = chartOf(panel, t.dashboard.charts.shortTerm.title)
    const legend = within(chart).getByRole('list', { name: t.dashboard.rows.owed })
    const entries = within(legend).getAllByRole('listitem')
    expect(entries.map((entry) => norm(entry.textContent))).toEqual(
      ['Banque (découvert) 635 900', 'Fournisseurs 694 400', 'Impôts et cotisations 190 000', 'Autres dettes 30 000'])
    const colors = entries.map((entry) => entry.querySelector('.bars__key')?.className)
    expect(new Set(colors).size).toBe(4)
    const parts = [...chart.querySelectorAll('.bars__part')].map((part) => part.className)
    expect(parts.slice(-4)).toEqual(colors.map((name) => name?.replace('bars__key', 'bars__part')))
    expect(norm(chart.textContent)).toContain('1,26')
  })

  test('a loss is written with its sign, and drawn on the other side of zero', async () => {
    const lost = netMargin()
    lost.value = { number: -4, unit: 'percent' }
    const { panel } = await openDashboard(demoCompany([operatingMargin(), lost]))
    const chart = chartOf(panel, t.dashboard.charts.margins.title)
    expect(rowsOf(chart)[1].replace('\u2212', '-')).toContain('-4 %')
    const bars = [...chart.querySelectorAll<HTMLElement>('.bars__bar')]
    expect(bars[1].className).toContain('bars__bar--loss')
    expect(parseFloat(bars[1].style.left)).toBe(0)
    const [gain, loss] = bars.map((bar) => ({ left: parseFloat(bar.style.left), width: parseFloat(bar.style.width) }))
    expect(loss.width).toBeCloseTo((4 / 4.9) * 100)
    expect(gain.left).toBeCloseTo(loss.width)                    // the gain starts where the loss ends: at zero
    expect(gain.left + gain.width).toBeCloseTo(100)
    expect(parseFloat(chart.querySelector<HTMLElement>('.bars__zero')?.style.left ?? '')).toBeCloseTo(gain.left)
  })

  test('the delays appear with the findings that give them', async () => {
    const { panel } = await openDashboard(demoCompany([...ALWAYS.map((make) => make()), suppliers()]))
    expect(rowsOf(chartOf(panel, t.dashboard.charts.days.title))).toHaveLength(2)
  })

  test('a chart may be missing, and it is said once', async () => {
    const { panel } = await openDashboard(demoCompany([netMargin()]))
    expect(within(panel).queryAllByRole('figure')).toHaveLength(0)
    expect(norm(panel.textContent)).toContain(norm(t.dashboard.missing))
  })

  test('no value at all: a sentence, no empty drawing', async () => {
    const { panel } = await openDashboard(demoCompany([]))
    expect(norm(panel.textContent)).toBe(norm(t.dashboard.empty))
  })
})

describe('language and safety', () => {
  test('in English', async () => {
    const { panel } = await openDashboard(demoCompany([...ALWAYS.map((make) => make()), workingCapital()]), 'en')
    const text = norm(panel.textContent)
    expect(text).toContain('This year 7,200,000')
    expect(text).toContain('80.54 days')
    for (const word of ['Cette année', 'Dû', 'Ventes', 'jours']) expect(text).not.toContain(word)
  })

  test('a sentence of the analysis is shown as text, never as HTML', async () => {
    const trap: FindingV2 = { ...growth(), indicator_id: 'balance_sheet.assets.cash', text: '<img src=x onerror=alert(1)>' }
    const { panel } = await openDashboard(demoCompany([trap]))
    expect(panel.textContent).toContain('<img src=x')
    expect(activeContent(panel)).toEqual([])
  })
})
