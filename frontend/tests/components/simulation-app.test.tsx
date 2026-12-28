// UX-09: the panel in the whole screen. Loading another analysis replaces the page without unmounting it: nothing of the
// simulation of the previous company may stay.

import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import App from '../../src/App.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import type { View } from '../../src/types.ts'
import { fixture, norm } from './helpers.tsx'

const t = DICTIONARIES.fr
const REFUSAL = 'Simulation impossible : une analyse rechargée.'
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const viewOf = (saved: boolean): View => ({ status: 'terminee', elapsed_s: 42, document: { name: 'bilan.pdf' }, progress: [], result: { ...fixture(), saved } })

let loaded = false
beforeEach(() => {
  loaded = false
  window.localStorage.setItem('echo.lang', 'fr')
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const url = String(input)
    if (url.startsWith('/api/analysis/saved')) loaded = true
    if (url === '/api/simulate') {
      if (loaded) return json({ error: { code: 'simulation_unavailable', message: REFUSAL } }, 409)
      const levers = JSON.parse(String(init?.body))
      const up = levers.selling_price_pct === 3
      const percent = (number: number) => ({ number, unit: 'percent' })
      return json({
        simulated: true, levers, unavailable_levers: [], currency: 'EUR',
        amounts: [{ id: 'revenue', real: 7200000, simulated: up ? 7416000 : 7200000 }],
        indicators: [{ indicator_id: 'profitability.gross_margin_pct', real: percent(20), simulated: percent(up ? 22.33 : 20) }],
      })
    }
    if (url.includes('/chat')) return json({ available: false, reason: '', busy: false, document_readable: false, max_chars: 1000, messages: [] })
    return json(viewOf(loaded))
  })
})

test('another analysis is loaded while the panel is open: no figure of the previous company stays', async () => {
  const user = userEvent.setup()
  const { container } = render(<LanguageProvider><App /></LanguageProvider>)
  await user.click(await screen.findByText(t.simulation.open))
  await screen.findByRole('table', { name: t.simulation.table })
  fireEvent.change(screen.getByRole('slider', { name: t.simulation.levers.selling_price_pct.name }), { target: { value: '3' } })
  await waitFor(() => expect(norm(document.body.textContent)).toContain('7 416 000 €'))

  const input = container.querySelector<HTMLInputElement>('input[type="file"][accept*="json"]')!
  fireEvent.change(input, { target: { files: [new File(['{}'], 'autre.json', { type: 'application/json' })] } })
  await screen.findByText(t.results.savedTitle)
  expect(norm(container.querySelector('.simulation')?.textContent)).not.toMatch(/7 (200|416) 000 €/)
})
