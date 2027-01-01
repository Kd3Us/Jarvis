// UX-07: on the screen, the questions suggested in the chat are those of the analysis that is shown. A click fills the
// field and sends nothing. Written before the implementation (D13).

import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test, vi } from 'vitest'
import App from '../../src/App.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import type { ChatState, ResultV2, View } from '../../src/types.ts'
import { fixture, norm, withFinding } from './helpers.tsx'

const CHAT = { available: true, reason: '', document_readable: true, max_chars: 1000, messages: [] } as unknown as ChatState
const viewOf = (result: ResultV2): View => ({ status: 'terminee', elapsed_s: 42, document: { name: 'bilan.pdf' }, progress: [], result })

// The API: the analysis on the screen, a chat without any message. `sent`: what the screen posts
function api(result: ResultV2) {
  const sent: string[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    if ((init?.method ?? 'GET') !== 'GET') sent.push(String(input))
    const body = String(input).includes('/chat') ? CHAT : viewOf(result)
    return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
  })
  return sent
}

async function openChat(result: ResultV2, lang: Lang = 'fr') {
  window.localStorage.setItem('echo.lang', lang)
  const sent = api(result)
  const user = userEvent.setup()
  render(<LanguageProvider><App /></LanguageProvider>)
  const t = DICTIONARIES[lang]
  await user.click(await screen.findByRole('button', { name: new RegExp(t.chat.open) }))
  const heading = await screen.findByText(t.chat.suggested)
  const list = within(heading.parentElement as HTMLElement).getAllByRole('button')
  return { sent, user, list, texts: list.map((button) => norm(button.textContent)) }
}

describe('the questions suggested in the chat', () => {
  test('they come from the findings, with their figures', async () => {
    const { texts } = await openChat(fixture())
    expect(texts).toHaveLength(3)
    expect(texts[0]).toBe('Mes ventes augmentent de 19,05 %, mais ma marge va mal : pourquoi ?')
    expect(texts[1]).toContain('79,06 jours')
  })

  test('another analysis: other questions', async () => {
    const { texts } = await openChat(withFinding('F3', { kind: 'bad', value: { number: -12, unit: 'percent' } }))
    expect(texts.join(' ')).not.toContain('augmentent')
  })

  test('a click fills the field, and nothing is sent', async () => {
    const { sent, user, list, texts } = await openChat(fixture())
    await user.click(list[1])
    const field = screen.getByLabelText<HTMLTextAreaElement>(DICTIONARIES.fr.chat.fieldLabel)
    expect(norm(field.value)).toBe(texts[1])
    expect(document.activeElement).toBe(field)
    expect(sent).toEqual([])
  })

  test('in English', async () => {
    const { texts } = await openChat(fixture(), 'en')
    expect(texts[0]).toBe('My sales are up 19.05%, but my margin is in trouble: why?')
  })

  test('an analysis the screen cannot read: no title above an empty list', async () => {
    window.localStorage.setItem('echo.lang', 'fr')
    api({ ...fixture(), contract_version: '9.0.0' } as unknown as ResultV2)
    const user = userEvent.setup()
    render(<LanguageProvider><App /></LanguageProvider>)
    await user.click(await screen.findByRole('button', { name: new RegExp(DICTIONARIES.fr.chat.open) }))
    await screen.findByLabelText(DICTIONARIES.fr.chat.fieldLabel)
    expect(screen.queryByText(DICTIONARIES.fr.chat.suggested)).toBeNull()
  })

  test('a sentence of the analysis stays text, never HTML', async () => {
    const result = fixture()
    result.findings = [{ ...result.findings[0], indicator_id: null, value: null, text: '<img src=x onerror=alert(1)>' }] as ResultV2['findings']
    const { list, texts } = await openChat(result)
    expect(texts[0]).toContain('<img src=x onerror=alert(1)>')
    expect(list[0].querySelector('img')).toBeNull()
  })
})
