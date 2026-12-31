// INT-01 (D36): what the real screen asks the API for, and shows of a real analysis.
// - every call that returns a View asks for the v2 contract (`?contract=2`); the API serves v1 by
//   default, for its other readers, and falls back to v1 when a result cannot be written in v2;
// - the waiting screen names the reading of the tables (progress step « extraction »);
// - a finding computed by the code shows its value, its plain label and its explanation (UX-10), and
//   its glossary opens; on the English screen its number is in the English format.
// `fetch` is replaced: no API, no network. Written before the implementation (D13).

import { render, screen, within } from '@testing-library/react'
import { describe, expect, test, vi } from 'vitest'
import { decide, getChat, getView, loadSaved, startAnalysis } from '../../src/api.ts'
import { Running } from '../../src/components/Running.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import { currentPhrase, finishedSteps } from '../../src/narration.ts'
import type { View } from '../../src/types.ts'
import { card, norm, open, show, withFinding } from './helpers.tsx'

const EMPTY_VIEW: View = { status: 'vide', elapsed_s: 0, document: null, progress: [], result: null }

// --- 1. the contract asked for ---------------------------------------------------------------------

interface Sent {
  url: string
  method: string
  headers: Record<string, string>
  body: unknown
}

function recordCalls(): Sent[] {
  const sent: Sent[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    sent.push({
      url: String(input),
      method: init?.method ?? 'GET',
      headers: { ...(init?.headers as Record<string, string> | undefined) },
      body: init?.body ?? null,
    })
    return new Response(JSON.stringify(EMPTY_VIEW), { status: 200, headers: { 'Content-Type': 'application/json' } })
  })
  return sent
}

describe('the screen asks for the v2 contract', () => {
  test('reading the state, starting, loading and deciding: the four calls that return a View', async () => {
    const sent = recordCalls()
    const pdf = new File(['%PDF-1.4'], 'bilan été.pdf', { type: 'application/pdf' })
    await getView()
    await startAnalysis(pdf, { 'X-Echo-Naf': '4639B' })
    await loadSaved(new File(['{"format": "echo"}'], 'analyse.json', { type: 'application/json' }))
    await decide(0, 'approve')
    await decide(1, 'reject')
    expect(sent.map((call) => `${call.method} ${call.url}`)).toEqual([
      'GET /api/analysis?contract=2',
      'POST /api/analysis?contract=2',
      'POST /api/analysis/saved?contract=2',
      'POST /api/analysis/pending/0/approve?contract=2',
      'POST /api/analysis/pending/1/reject?contract=2',
    ])
  })

  test('nothing else changes: headers, encoded file name, body', async () => {
    const sent = recordCalls()
    const pdf = new File(['%PDF-1.4'], 'bilan été.pdf', { type: 'application/pdf' })
    await startAnalysis(pdf, { 'X-Echo-Naf': '4639B' })
    await loadSaved(new File(['{"format": "echo"}'], 'analyse.json', { type: 'application/json' }))
    expect(sent[0].headers).toEqual({
      'X-Echo': '1',
      'Content-Type': 'application/pdf',
      'X-Echo-Filename': 'bilan%20%C3%A9t%C3%A9.pdf',
      'X-Echo-Naf': '4639B',
    })
    expect(sent[0].body).toBe(pdf)
    expect(sent[1].headers['X-Echo']).toBe('1')
    expect(sent[1].body).toBe('{"format": "echo"}')
  })

  test('the chat returns no result: its call is as before', async () => {
    const sent = recordCalls()
    await getChat()
    expect(sent[0].url).toBe('/api/analysis/chat')
  })
})

// --- 2. the waiting screen -------------------------------------------------------------------------

type Step = View['progress'][number]

const EXTRACTION: Step = { agent: 'extraction', call_number: 1 }
const EXTRACTION_AGAIN: Step = { agent: 'extraction', call_number: 2, tools: [] }
const ORCHESTRATOR: Step = { agent: 'orchestrateur', call_number: 1 }
const TO_BILAN: Step = { agent: 'orchestrateur', call_number: 1, tools: ['agent_bilan'] }
const BILAN: Step = { agent: 'bilan', call_number: 1, tools: ['calculer'] }

const EXPECTED: Record<Lang, { now: string; done: string }> = {
  fr: { now: 'Je relève les montants de votre bilan…', done: 'Relevé des montants de votre bilan' },
  en: { now: 'I’m collecting the amounts in your balance sheet…', done: 'Collecting the amounts in your balance sheet' },
}

function renderRunning(progress: Step[], lang: Lang) {
  window.localStorage.setItem('echo.lang', lang)
  const view: View = { status: 'en_cours', elapsed_s: 12, document: { name: 'bilan.pdf' }, progress, result: null }
  return render(<LanguageProvider><Running view={view} /></LanguageProvider>)
}

describe.each<Lang>(['fr', 'en'])('the reading of the tables on the waiting screen (%s)', (lang) => {
  const t = DICTIONARIES[lang]

  test('said while it runs, not listed as finished', () => {
    for (const progress of [[EXTRACTION], [EXTRACTION, EXTRACTION_AGAIN]]) {
      expect(currentPhrase(progress, t)).toBe(EXPECTED[lang].now)
      expect(finishedSteps(progress, t)).toEqual([])
    }
  })

  test('finished, first of the list, as soon as the analysis itself starts', () => {
    expect(finishedSteps([EXTRACTION, ORCHESTRATOR], t)).toEqual([EXPECTED[lang].done])
    expect(finishedSteps([EXTRACTION, TO_BILAN, BILAN, ORCHESTRATOR], t))
      .toEqual([EXPECTED[lang].done, t.narration.doneLabel.bilan])
  })

  test('it is not a specialist: the orchestrator is still preparing, not reviewing', () => {
    expect(currentPhrase([EXTRACTION, ORCHESTRATOR], t)).toBe(t.narration.start)
    expect(currentPhrase([EXTRACTION, TO_BILAN], t)).toBe(t.narration.read)
    expect(currentPhrase([EXTRACTION, TO_BILAN, BILAN, ORCHESTRATOR], t)).toBe(t.narration.review)
  })

  test('without extraction, the screen is as before', () => {
    expect(currentPhrase([ORCHESTRATOR], t)).toBe(t.narration.start)
    expect(finishedSteps([TO_BILAN, BILAN, ORCHESTRATOR], t)).toEqual([t.narration.doneLabel.bilan])
  })

  test('on the page: the phrase, then the finished step', () => {
    const { unmount } = renderRunning([EXTRACTION], lang)
    expect(norm(screen.getByText(EXPECTED[lang].now).textContent)).toBe(norm(EXPECTED[lang].now))
    expect(screen.queryByRole('list')).toBeNull()
    unmount()
    renderRunning([EXTRACTION, TO_BILAN, BILAN], lang)
    const items = within(screen.getByRole('list')).getAllByRole('listitem')
    expect(items).toHaveLength(1)
    expect(norm(items[0].textContent)).toContain(norm(EXPECTED[lang].done))
  })
})

// --- 3. a finding computed by the code -------------------------------------------------------------

const GROSS_MARGIN = "Le taux de marge brute est de 20,50 % cette année, contre 25,00 % l'année précédente : "
  + 'baisse de 4,50 points.'

// F4 of the fixture is a computed net margin: here with the gross margin, as the API sends it
const computed = () => withFinding('F4', {
  indicator_id: 'profitability.gross_margin_pct',
  text: GROSS_MARGIN,
  value: { number: 20.5, unit: 'percent' },
  text_numbers: [],
})

describe.each<Lang>(['fr', 'en'])('card of a computed finding (%s)', (lang) => {
  test('its label and its explanation, in the language of the screen', () => {
    const { container } = show(computed(), 'bad', lang)
    const item = card(container, 'taux de marge brute')
    const { label, explanation } = DICTIONARIES[lang].indicators['profitability.gross_margin_pct']
    expect(norm(item.querySelector('.finding__label')?.textContent)).toBe(norm(label))
    expect(norm(item.querySelector('.finding__explanation')?.textContent)).toBe(norm(explanation))
  })

  test('its number in the format of the screen', async () => {
    const { container, user } = show(computed(), 'bad', lang)
    const item = card(container, 'taux de marge brute')
    const figure = item.querySelector('.finding__figure') as HTMLElement
    expect(norm(figure.textContent)).toContain(lang === 'fr' ? '20,5 %' : '20.5%')
    expect(figure.querySelector('[lang="fr"]')).toBeNull()
    // The panel says where it comes from: computed by the code
    const panel = await open(user, item)
    expect(norm(panel.textContent)).toContain(norm(DICTIONARIES[lang].detail.origin.computed))
  })

  test('its glossary opens, in the language of the screen', async () => {
    const { container, user } = show(computed(), 'bad', lang)
    const item = card(container, 'taux de marge brute')
    const term = Array.from(item.querySelectorAll<HTMLButtonElement>('button.glossary-term'))
      .find((button) => norm(button.textContent) === 'points')
    if (!term) throw new Error('« points » n’est pas un terme du glossaire')
    expect(term.getAttribute('aria-expanded')).toBe('false')
    await user.click(term)
    expect(term.getAttribute('aria-expanded')).toBe('true')
    expect(norm(item.querySelector('.glossary-definition')?.textContent))
      .toContain(norm(DICTIONARIES[lang].glossary.terms.percentage_point.definition))
  })
})

// --- 4. a figure read in many lines of a file ------------------------------------------------------

// A yearly total has one source per month: 52 lines on a real analysis
const monthly = (count: number) => Array.from({ length: count }, (_, i) => ({
  type: 'internal' as const, document: 'ventes_mensuelles.csv', locator: `ligne ${i + 1}`, fictitious: true,
}))

const OTHERS: Record<Lang, string> = { fr: 'Voir les 46 autres sources', en: 'Show the 46 other sources' }

describe.each<Lang>(['fr', 'en'])('the sources of a finding (%s)', (lang) => {
  const panelWith = async (count: number) => {
    const { container, user } = show(withFinding('F8', { sources: monthly(count) }), 'bad', lang)
    return { user, panel: await open(user, card(container, 'Le client principal demande')) }
  }
  const lines = (list: Element) => Array.from(list.querySelectorAll('li')).map((li) => li.textContent)

  test('up to eight: all in one list', async () => {
    const { panel } = await panelWith(8)
    const list = within(panel).getByRole('list', { name: DICTIONARIES[lang].detail.sources })
    expect(lines(list)).toHaveLength(8)
    expect(panel.querySelector('details')).toBeNull()
  })

  test('more: the first six, then the others behind one button, none lost', async () => {
    const { user, panel } = await panelWith(52)
    const first = within(panel).getByRole('list', { name: DICTIONARIES[lang].detail.sources })
    expect(lines(first)).toHaveLength(6)
    const others = panel.querySelector('details') as HTMLDetailsElement
    expect(others.open).toBe(false)
    const summary = others.querySelector('summary') as HTMLElement
    expect(norm(summary.textContent)).toBe(OTHERS[lang])
    await user.click(summary)
    expect(others.open).toBe(true)
    expect([...lines(first), ...lines(others)].map((line) => line?.split(' — ')[1]))
      .toEqual(monthly(52).map((source) => source.locator))
  })
})

// --- 5. a figure without structured value ----------------------------------------------------------

describe('card of a figure sent as text (figure_text)', () => {
  test('shown as sent, marked as French on the English screen', () => {
    const text = '20,00 % contre une médiane de 20,44 % (exercice 2021), écart -0,44 points'
    const { container } = show(withFinding('F8', { figure_text: text }), 'bad', 'en')
    const figure = card(container, 'Le client principal demande').querySelector('.finding__figure') as HTMLElement
    expect(norm(figure.textContent)).toContain(text)
    expect(norm(figure.querySelector('[lang="fr"]')?.textContent)).toBe(text)
  })

  // UX-14: only the value keeps the large letters of the other cards
  test('a comparison: what the value is compared with is apart, right after it', () => {
    const text = '0,44 % contre une médiane de 3,13 % (exercice 2021), écart -2,69 points, soit 1 234 € de moins'
    const { container } = show(withFinding('F8', { figure_text: text }), 'bad', 'en')
    const figure = card(container, 'Le client principal demande').querySelector('.figure [lang="fr"]') as HTMLElement
    expect(figure.childNodes).toHaveLength(2)
    expect(figure.firstChild?.textContent).toBe('0,44 % ')
    // A line never ends between a number and its unit
    expect(figure.querySelector('.figure__compared')?.textContent)
      .toBe('contre une médiane de 3,13\u00a0% (exercice 2021), écart -2,69\u00a0points, soit 1\u00a0234\u00a0€ de moins')
    expect(norm(figure.textContent)).toBe(text)
  })

  test('a single value, sent as a text or computed: nothing apart', () => {
    const { container } = show(withFinding('F8', { figure_text: '38 %' }), 'bad')
    expect(norm(card(container, 'Le client principal demande').querySelector('.figure')?.textContent)).toContain('38 %')
    expect(container.querySelectorAll('.figure').length).toBeGreaterThan(1)
    expect(container.querySelector('.figure__compared')).toBeNull()
  })
})
