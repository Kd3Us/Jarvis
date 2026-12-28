// QUA-05: the user is told what happens to the balance sheet before giving it, and the screen forgets the
// analysis at the same time as the server. `fetch` is replaced: no API, no network.
// Written before the implementation (D13).

import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import App from '../../src/App.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Dictionary, Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import type { View } from '../../src/types.ts'
import { fixture } from './helpers.tsx'

const HOUR = 3_600_000
const TOGETHER = { name: 'Together AI', policy_url: 'https://docs.together.ai/docs/administration/privacy' }
const GROQ = { name: 'Groq', policy_url: 'https://console.groq.com/docs/your-data' }
const EMPTY: View = { status: 'vide', elapsed_s: 0, document: null, progress: [], result: null, expires_at: null }

let view: View
let privacy: () => Response
let views: number
let messages: { role: string; text: string }[]

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

beforeEach(() => {
  view = EMPTY
  views = 0
  messages = []
  privacy = () => json({ retention_hours: 24, text_provider: TOGETHER, voice_provider: TOGETHER })
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const url = String(input)
    if (url === '/api/privacy') return privacy()
    if (url.startsWith('/api/analysis/chat')) {
      return json({ available: true, reason: null, busy: false, document_readable: false, messages, max_chars: 1000 })
    }
    views += 1
    return json(view)
  })
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
})

afterEach(() => {
  vi.useRealTimers()
})

function open(lang: Lang = 'fr') {
  window.localStorage.setItem('echo.lang', lang)
  render(<LanguageProvider><App /></LanguageProvider>)
  return DICTIONARIES[lang]
}

const queryExpired = (t: Dictionary) => screen.queryByText(t.privacy.expiredTitle, { selector: '.notice__title' })
const expiredNotice = (t: Dictionary) => screen.getByText(t.privacy.expiredTitle, { selector: '.notice__title' })
const pdfInput = () => document.querySelector<HTMLInputElement>('input[type="file"][accept*="pdf"]') as HTMLInputElement
const newPdf = () => new File(['%PDF-1.4'], 'nouveau.pdf', { type: 'application/pdf' })

// --- before the upload ---------------------------------------------------------------------------------

describe('the upload screen says what happens to the data', () => {
  test.each<[Lang]>([['fr'], ['en']])('in %s: how long, to whom, with the rules of the service', async (lang) => {
    const t = open(lang)
    const notice = await screen.findByRole('region', { name: t.privacy.title })
    await waitFor(() => expect(notice.textContent).toContain('Together AI'))
    expect(notice.textContent).toContain('24')
    const link = within(notice).getByRole('link', { name: t.privacy.policy('Together AI') })
    expect(link.getAttribute('href')).toBe(TOGETHER.policy_url)
    expect(link.getAttribute('rel')).toContain('noopener')
  })

  test.each<[Lang, RegExp]>([['fr', /^Envoyée aussi à Together AI.*question.*photo/], ['en', /^Also sent to Together AI.*question.*photo/]])(
    'in %s: the photo attached to a question goes to the provider, and has its own line (REV-02)', async (lang, sentence) => {
      const t = open(lang)
      const notice = await screen.findByRole('region', { name: t.privacy.title })
      await userEvent.setup().click(within(notice).getByText(t.privacy.more))
      await waitFor(() => expect(within(notice).getAllByRole('listitem').some((line) => sentence.test(line.textContent ?? ''))).toBe(true))
    })

  test('the details list what is kept and what is sent', async () => {
    const t = open()
    const notice = await screen.findByRole('region', { name: t.privacy.title })
    await userEvent.setup().click(within(notice).getByText(t.privacy.more))
    expect(within(notice).getAllByRole('listitem').length).toBeGreaterThanOrEqual(4)
    expect(notice.textContent).toMatch(/SIREN/)
    expect(notice.textContent).toMatch(/voix/)
  })

  test('the service and the delay are the ones of the settings, not fixed words', async () => {
    privacy = () => json({ retention_hours: 1, text_provider: GROQ, voice_provider: TOGETHER })
    const t = open()
    const notice = await screen.findByRole('region', { name: t.privacy.title })
    await waitFor(() => expect(notice.textContent).toContain('Groq'))
    expect(notice.textContent).toContain(t.privacy.hours(1))
    expect(notice.textContent).not.toContain(t.privacy.hours(24))
    expect(notice.textContent).toContain('Together AI')   // the voice
  })

  test.each([['no answer', () => json({ error: { code: 'x', message: 'x' } }, 500)],
    ['an unknown service', () => json({ retention_hours: 24, text_provider: null, voice_provider: TOGETHER })]])(
    'with %s, it still says that the text leaves the computer', async (_case, answer) => {
      privacy = answer
      const t = open()
      const notice = await screen.findByRole('region', { name: t.privacy.title })
      expect(notice.textContent).toContain(t.privacy.anyService)
      expect(within(notice).queryByRole('link')).toBeNull()
    })
})

// --- after the delay --------------------------------------------------------------------------------------

function analysed(expiresIn: number): View {
  return { ...EMPTY, status: 'terminee', document: { name: 'bilan.pdf' }, result: fixture(),
    expires_at: new Date(Date.now() + expiresIn).toISOString() }
}

describe('at the hour of the deletion', () => {
  test('the screen forgets the analysis too, and says why', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    view = analysed(2 * HOUR)
    const t = open()
    expect(await screen.findByText(t.report.tab.report)).toBeTruthy()
    view = EMPTY   // what the server answers after the deletion
    await act(async () => vi.advanceTimersByTime(2 * HOUR - 5000))
    expect(screen.queryByText(t.report.tab.report)).toBeTruthy()
    await act(async () => vi.advanceTimersByTime(10_000))
    await waitFor(() => expect(screen.queryByText(t.report.tab.report)).toBeNull())
    expect(expiredNotice(t)).toBeTruthy()
  })

  test('a server whose clock is late is asked again, not in a loop', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    view = analysed(-1000)   // already over for this screen, the server still has it
    const t = open()
    expect(await screen.findByText(t.report.tab.report)).toBeTruthy()
    const first = views
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000) })
    expect(views - first).toBeLessThanOrEqual(2)
    view = EMPTY
    await act(async () => vi.advanceTimersByTime(61_000))
    await waitFor(() => expect(expiredNotice(t)).toBeTruthy())
  })

  test('after a sleep of the computer, the timers are late but not the date: forgotten within a minute', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    view = analysed(2 * HOUR)
    const t = open()
    expect(await screen.findByText(t.report.tab.report)).toBeTruthy()
    await act(async () => { await vi.advanceTimersByTimeAsync(90_000) })
    view = EMPTY
    vi.setSystemTime(Date.now() + 10 * HOUR)
    await act(async () => { await vi.advanceTimersByTimeAsync(61_000) })
    expect(screen.queryByText(t.report.tab.report)).toBeNull()
  })

  test('a date set back by a month makes no loop of requests', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    view = analysed(30 * 24 * HOUR)
    const t = open()
    expect(await screen.findByText(t.report.tab.report)).toBeTruthy()
    const first = views
    for (let i = 0; i < 20; i++) await act(async () => { await vi.advanceTimersByTimeAsync(5) })
    expect(views - first).toBeLessThanOrEqual(1)
  })

  test('with the server stopped, the screen forgets the analysis all the same', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    view = analysed(2 * HOUR)
    const t = open()
    expect(await screen.findByText(t.report.tab.report)).toBeTruthy()
    await act(async () => { await vi.advanceTimersByTimeAsync(100) })
    vi.mocked(globalThis.fetch).mockRejectedValue(new TypeError('stopped'))
    await act(async () => { await vi.advanceTimersByTimeAsync(2 * HOUR + 61_000) })
    expect(screen.queryByText(t.report.tab.report)).toBeNull()
    expect(expiredNotice(t)).toBeTruthy()
  })

  test('it is announced to screen readers', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    view = analysed(HOUR)
    const t = open()
    expect(await screen.findByText(t.report.tab.report)).toBeTruthy()
    view = EMPTY
    await act(async () => { await vi.advanceTimersByTimeAsync(HOUR + 61_000) })
    expect(screen.getByText(t.privacy.expiredTitle, { selector: '[aria-live="polite"]' })).toBeTruthy()
  })

  test('the PDF and the SIREN of the deleted analysis are forgotten too', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const user = userEvent.setup({ advanceTimers: (ms) => vi.advanceTimersByTime(ms) })
    const t = open()
    await user.type(await screen.findByLabelText(t.company.sirenLabel), '732829320')
    await user.upload(pdfInput(), newPdf())
    view = analysed(2 * HOUR)
    await user.click(screen.getAllByRole('button', { name: t.common.launch })[0])
    expect(await screen.findByText(t.report.tab.report)).toBeTruthy()
    view = EMPTY
    await act(async () => { await vi.advanceTimersByTimeAsync(2 * HOUR + 61_000) })
    expect(expiredNotice(t)).toBeTruthy()
    expect(document.body.textContent).not.toContain('nouveau.pdf')
    expect(screen.getByLabelText<HTMLInputElement>(t.company.sirenLabel).value).toBe('')
  })

  test('what is being prepared for the next analysis stays', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const user = userEvent.setup({ advanceTimers: (ms) => vi.advanceTimersByTime(ms) })
    view = analysed(2 * HOUR)
    const t = open()
    await user.click(await screen.findByRole('button', { name: t.toolbar.home }))
    await user.type(await screen.findByLabelText(t.company.sirenLabel), '732829320')
    await user.upload(pdfInput(), newPdf())
    view = EMPTY
    await act(async () => { await vi.advanceTimersByTimeAsync(2 * HOUR + 61_000) })
    expect(expiredNotice(t)).toBeTruthy()
    expect(document.body.textContent).toContain('nouveau.pdf')
    expect(screen.getByLabelText<HTMLInputElement>(t.company.sirenLabel).value).toBe('732829320')
  })

  test('another analysis sent from another tab does not keep the old conversation', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    view = analysed(2 * HOUR)
    messages = [{ role: 'user', text: 'Question sur le premier bilan' }]
    const t = open()
    expect(await screen.findByText('Question sur le premier bilan')).toBeTruthy()
    await act(async () => { await vi.advanceTimersByTimeAsync(100) })
    view = analysed(22 * HOUR)
    messages = []
    await act(async () => { await vi.advanceTimersByTimeAsync(2 * HOUR + 61_000) })
    expect(screen.queryByText(t.report.tab.report)).toBeTruthy()
    expect(screen.queryByText('Question sur le premier bilan')).toBeNull()
    expect(queryExpired(t)).toBeNull()
  })

  test('an empty screen that was never full does not speak of a deletion', async () => {
    const t = open()
    await screen.findByRole('region', { name: t.privacy.title })
    expect(queryExpired(t)).toBeNull()
  })
})
