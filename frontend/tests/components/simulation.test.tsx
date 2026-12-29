// UX-09: « Et si… ? » on the screen. The server computes, the panel shows: the real and the simulated values are never
// mixed up, nothing is asked before the panel is opened, and a refusal gives its reason. Written first (D13).

import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { Results } from '../../src/components/Results.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import { toReport } from '../../src/report/model.ts'
import type { Levers, SimulationResult } from '../../src/simulation.ts'
import { fixture, norm } from './helpers.tsx'

const t = DICTIONARIES.fr

// What the server answers for the demo company, with the price lever only (checked in test_simulation.py)
function answerTo(levers: Partial<Levers>): SimulationResult {
  const up = levers.selling_price_pct === 3
  return {
    simulated: true,
    levers: { selling_price_pct: 0, volume_pct: 0, purchase_cost_pct: 0, other_costs_pct: 0, ...levers },
    unavailable_levers: [],
    currency: 'EUR',
    amounts: [
      { id: 'revenue', real: 7200000, simulated: up ? 7416000 : 7200000 },
      { id: 'cost_of_goods_sold', real: 5760000, simulated: 5760000 },
      { id: 'gross_profit', real: 1440000, simulated: up ? 1656000 : 1440000 },
      { id: 'other_costs', real: 1280000, simulated: 1280000 },
      { id: 'operating_income', real: 65000, simulated: up ? 281000 : 65000 },
    ],
    indicators: [
      { indicator_id: 'profitability.gross_margin_pct', real: { number: 20, unit: 'percent' }, simulated: { number: up ? 22.33 : 20, unit: 'percent' } },
      { indicator_id: 'profitability.operating_margin_pct', real: { number: 0.9, unit: 'percent' }, simulated: { number: up ? 3.79 : 0.9, unit: 'percent' } },
    ],
  }
}

let asked: Partial<Levers>[]
let reply: (levers: Partial<Levers>) => Response | Promise<Response>
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

beforeEach(() => {
  asked = []
  reply = (levers) => json(answerTo(levers))
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    expect(String(input)).toBe('/api/simulate')
    expect((init?.headers as Record<string, string>)['X-Echo']).toBe('1')
    const levers = JSON.parse(String(init?.body)) as Partial<Levers>
    asked.push(levers)
    return reply(levers)
  })
})

function show(lang: Lang = 'fr') {
  window.localStorage.setItem('echo.lang', lang)
  const outcome = toReport(fixture())
  if (!outcome.ok) throw new Error(outcome.code)
  render(<LanguageProvider><Results report={outcome.report} result={fixture()} tab="bad" onTab={() => {}} /></LanguageProvider>)
  return userEvent.setup()
}

async function openPanel(lang: Lang = 'fr') {
  const user = show(lang)
  await user.click(screen.getByText(DICTIONARIES[lang].simulation.open))
  const table = await screen.findByRole('table', { name: DICTIONARIES[lang].simulation.table })
  return { user, table }
}

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))
const slider = (name: string) => screen.getByRole<HTMLInputElement>('slider', { name })
const rowsOf = (table: HTMLElement) => within(table).getAllByRole('row').map((row) => norm(row.textContent))

describe('the panel', () => {
  test('closed at first, and nothing is asked to the server', async () => {
    show()
    await pause(300)      // longer than the delay before a request
    expect(asked).toEqual([])
    expect(screen.queryByRole('table', { name: t.simulation.table })).toBeNull()
  })

  test('opened: the amounts of the balance sheet, and four levers at zero', async () => {
    const { table } = await openPanel()
    expect(asked[0]).toEqual({ selling_price_pct: 0, volume_pct: 0, purchase_cost_pct: 0, other_costs_pct: 0 })
    expect(screen.getAllByRole('slider')).toHaveLength(4)
    for (const one of screen.getAllByRole<HTMLInputElement>('slider')) expect(one.value).toBe('0')
    expect(rowsOf(table)[1]).toContain('7 200 000 €')
    expect(norm(document.body.textContent)).toContain(norm(t.simulation.noChange))
  })

  test('a lever moves: the real column stays, the other one changes, and each says what it is', async () => {
    const { table } = await openPanel()
    fireEvent.change(slider(t.simulation.levers.selling_price_pct.name), { target: { value: '3' } })
    await waitFor(() => expect(norm(table.textContent)).toContain('7 416 000 €'))
    const heads = within(table).getAllByRole('columnheader').map((head) => norm(head.textContent))
    expect(heads.slice(1)).toEqual([t.simulation.real, t.simulation.simulated])
    expect(rowsOf(table)[1]).toBe('Ventes 7 200 000 € 7 416 000 €')
    const cells = within(within(table).getAllByRole('row')[1]).getAllByRole('cell')
    expect(cells[0].className).not.toContain('simulated')
    expect(cells[1].className).toContain('simulated')
    expect(asked.at(-1)).toMatchObject({ selling_price_pct: 3, volume_pct: 0 })
  })

  test('the two margins: before, after, and the gap in points', async () => {
    await openPanel()
    fireEvent.change(slider(t.simulation.levers.selling_price_pct.name), { target: { value: '3' } })
    const margins = screen.getByRole('list', { name: t.simulation.margins })
    await waitFor(() => expect(norm(margins.textContent)).toContain('22,33 %'))
    const [gross, operating] = within(margins).getAllByRole('listitem').map((item) => norm(item.textContent))
    for (const part of [t.simulation.real, '20 %', t.simulation.simulated, '22,33 %', '+2,33 points']) expect(gross).toContain(norm(part))
    for (const part of ['0,9 %', '3,79 %', '+2,89 points']) expect(operating).toContain(part)
  })

  test('the value of a lever is written and read aloud, not only drawn', async () => {
    await openPanel()
    const price = slider(t.simulation.levers.selling_price_pct.name)
    fireEvent.change(price, { target: { value: '-7' } })
    expect(norm(price.getAttribute('aria-valuetext'))).toBe('-7 %')
    expect(norm(price.closest('.lever')?.querySelector('output')?.textContent)).toBe('-7 %')
  })

  test('a finger that scrolls the page over a slider changes nothing', async () => {
    await openPanel()
    const price = slider(t.simulation.levers.selling_price_pct.name)
    fireEvent.pointerDown(price)
    fireEvent.change(price, { target: { value: '19' } })
    fireEvent.pointerCancel(price)      // the browser takes the gesture for a scroll
    expect(price.value).toBe('0')
  })

  test('several moves in a row: one request, with the last position', async () => {
    await openPanel()
    const before = asked.length
    for (const value of ['1', '2', '3']) {
      fireEvent.change(slider(t.simulation.levers.selling_price_pct.name), { target: { value } })
      await pause(20)
    }
    await waitFor(() => expect(asked.length).toBeGreaterThan(before))
    expect(asked.slice(before)).toEqual([expect.objectContaining({ selling_price_pct: 3 })])
  })

  test('an answer that arrives late does not replace the one of the last position', async () => {
    const { table } = await openPanel()
    let late = () => {}
    reply = (levers) => levers.selling_price_pct === 3
      ? new Promise((resolve) => { late = () => resolve(json(answerTo(levers))) })
      : json(answerTo(levers))
    const price = slider(t.simulation.levers.selling_price_pct.name)
    const before = asked.length
    fireEvent.change(price, { target: { value: '3' } })
    await waitFor(() => expect(asked).toHaveLength(before + 1))
    fireEvent.change(price, { target: { value: '0' } })
    await waitFor(() => expect(asked).toHaveLength(before + 2))
    late()
    await pause(50)
    expect(norm(table.textContent)).not.toContain('7 416 000 €')
  })

  test('back to the balance sheet', async () => {
    const { user, table } = await openPanel()
    fireEvent.change(slider(t.simulation.levers.selling_price_pct.name), { target: { value: '3' } })
    await waitFor(() => expect(norm(table.textContent)).toContain('7 416 000 €'))
    await user.click(screen.getByRole('button', { name: t.simulation.reset }))
    await waitFor(() => expect(norm(table.textContent)).not.toContain('7 416 000 €'))
    expect(slider(t.simulation.levers.selling_price_pct.name).value).toBe('0')
    expect(document.activeElement).toBe(screen.getByRole('button', { name: t.simulation.reset }))      // the focus is not lost
  })
})

describe('what cannot be simulated', () => {
  test('a refusal: its reason, and no lever', async () => {
    reply = () => json({ error: { code: 'simulation_unavailable', message: 'Relancez l’analyse avec le PDF.' } }, 409)
    const user = show()
    await user.click(screen.getByText(t.simulation.open))
    expect((await screen.findByText('Relancez l’analyse avec le PDF.')).getAttribute('lang')).toBe('fr')
    expect(screen.queryAllByRole('slider')).toHaveLength(0)
  })

  test('the server stops answering: it is said, no old figure stays, and the next move tries again', async () => {
    await openPanel()
    reply = () => { throw new TypeError('Failed to fetch') }
    const price = slider(t.simulation.levers.selling_price_pct.name)
    fireEvent.change(price, { target: { value: '2' } })
    expect((await screen.findByText(t.errors.apiDown)).hasAttribute('lang')).toBe(false)
    expect(screen.queryByRole('table', { name: t.simulation.table })).toBeNull()
    reply = (levers) => json(answerTo(levers))
    fireEvent.change(price, { target: { value: '3' } })
    expect(norm((await screen.findByRole('table', { name: t.simulation.table })).textContent)).toContain('7 416 000 €')
  })

  test('a lever without its lines in the balance sheet is not offered, and it is said', async () => {
    reply = (levers) => json({ ...answerTo(levers), unavailable_levers: ['other_costs_pct'], amounts: answerTo(levers).amounts.slice(0, 3) })
    await openPanel()
    expect(screen.getAllByRole('slider')).toHaveLength(3)
    expect(screen.queryByRole('slider', { name: t.simulation.levers.other_costs_pct.name })).toBeNull()
    expect(norm(document.body.textContent)).toContain(norm(t.simulation.leverMissing))
  })

  test('without the operating income only the first margin is simulated, and it is said', async () => {
    reply = (levers) => {
      const all = answerTo(levers)
      return json({ ...all, unavailable_levers: ['other_costs_pct'], amounts: all.amounts.slice(0, 3), indicators: all.indicators.slice(0, 1) })
    }
    await openPanel()
    expect(within(screen.getByRole('list', { name: t.simulation.margins })).getAllByRole('listitem')).toHaveLength(1)
    expect(norm(document.body.textContent)).toContain(norm(t.simulation.onlyGross))
    expect(norm(document.body.textContent)).not.toContain(norm(t.simulation.leverMissing))      // one reason, not two
  })

  test('without the currency, the amounts are plain numbers', async () => {
    reply = (levers) => json({ ...answerTo(levers), currency: null })
    const { table } = await openPanel()
    expect(rowsOf(table)[1]).toBe('Ventes 7 200 000 7 200 000')
  })
})

test('in English', async () => {
  const { table } = await openPanel('en')
  expect(rowsOf(table)[1]).toBe('Sales €7,200,000 €7,200,000')
  expect(norm(document.querySelector('.simulation')?.textContent)).not.toMatch(/Ventes|bilan|Coût/)
})
