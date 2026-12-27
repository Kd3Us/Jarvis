// UX-08: the answer appears while the model writes it. The API is replaced by a stream the test feeds piece by piece.
// What matters: the words show at once, the stored answer replaces them, and a cut connection never shows half an
// answer as if it was complete. Written before the implementation (D13).

import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { Chat } from '../../src/components/Chat.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'

const t = DICTIONARIES.fr
const QUESTION = 'Quelle est la marge ?'
const FINAL = 'La marge brute est de 20 %.\n\nDonnées fictives.'

type Message = { role: string; text: string; tools?: string[] }

let stored: Message[]
let busy: boolean
let sent: Array<{ body: Record<string, unknown>; accept: string }>
let feed: ReadableStreamDefaultController<Uint8Array>
let answerQuestion: () => Response | Promise<Response>
let busyChanges: boolean[]

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

function streamed(): Response {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      feed = controller
    },
  })
  return new Response(body, { status: 200, headers: { 'Content-Type': 'text/event-stream; charset=utf-8' } })
}

const send = (name: string, data: unknown) =>
  act(async () => feed.enqueue(new TextEncoder().encode(`event: ${name}\ndata: ${JSON.stringify(data)}\n\n`)))

const reply = (text: string, tools: string[] = []) => {
  stored = [{ role: 'user', text: QUESTION }, { role: 'assistant', text, tools }]
  return { answer: stored[1], messages: stored, llm_calls: 1, total_tokens: 1, spoken: false, first_text_ms: 5, total_ms: 9 }
}

beforeEach(() => {
  stored = []
  busy = false
  sent = []
  busyChanges = []
  answerQuestion = streamed
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (_input, init) => {
    if (init?.method === 'POST') {
      const headers = init.headers as Record<string, string>
      sent.push({ body: JSON.parse(String(init.body)) as Record<string, unknown>, accept: headers.Accept })
      return answerQuestion()
    }
    return json({ available: true, reason: null, busy, document_readable: true, messages: stored, max_chars: 1000 })
  })
})

afterEach(() => {
  vi.useRealTimers()
})

async function askQuestion() {
  const user = userEvent.setup({ advanceTimers: (ms) => vi.isFakeTimers() && vi.advanceTimersByTime(ms) })
  render(
    <LanguageProvider>
      <Chat open disabled={false} onBusy={(now) => busyChanges.push(now)} onOpenChange={() => {}} />
    </LanguageProvider>,
  )
  const field = await screen.findByLabelText<HTMLTextAreaElement>(t.chat.fieldLabel)
  await user.type(field, `${QUESTION}{Enter}`)
  await waitFor(() => expect(sent).toHaveLength(1))
  return { user, field }
}

const thread = () => screen.getByRole('log')
const bubbles = () => within(thread()).getAllByRole('listitem').filter((item) => item.className.includes('chat__message'))

describe('while the model writes', () => {
  test('the question and the first words are on the screen before the end', async () => {
    const { field } = await askQuestion()
    expect(sent[0].accept).toBe('text/event-stream')
    expect(bubbles()[0].textContent).toContain(QUESTION)
    await send('delta', { text: 'La marge ' })
    expect(bubbles()[1].textContent).toContain('La marge')
    await send('delta', { text: 'brute est' })
    expect(bubbles()[1].textContent).toContain('La marge brute est')
    expect(thread().getAttribute('aria-busy')).toBe('true')   // read aloud once, when it is complete
    expect(field.disabled).toBe(true)
    expect(busyChanges).toEqual([true])
  })

  test('the stored answer replaces the words, and the field is free again', async () => {
    const { field } = await askQuestion()
    await send('delta', { text: 'La marge' })
    await send('done', reply(FINAL, ['calculer']))
    await waitFor(() => expect(field.disabled).toBe(false))
    expect(bubbles()).toHaveLength(2)
    expect(bubbles()[1].textContent).toContain('Données fictives.')
    expect(bubbles()[1].textContent).toContain(t.chat.toolLabel.calculer)
    expect(field.value).toBe('')
    expect(thread().getAttribute('aria-busy')).toBe('false')
    expect(busyChanges).toEqual([true, false])
  })

  test('a tool takes back the words and says what Echo is doing', async () => {
    await askQuestion()
    await send('delta', { text: 'Je vais relire le bilan.' })
    await send('restart', { tools: ['lire_document'] })
    expect(thread().textContent).not.toContain('Je vais relire')
    expect(bubbles()[1].textContent).toContain(t.chat.toolLabel.lire_document)
    await send('delta', { text: 'La marge' })
    expect(bubbles()[1].textContent).toContain('La marge')
    expect(bubbles()[1].textContent).not.toContain(t.chat.toolLabel.lire_document)
  })

  test('a tool of an unknown name is not shown', async () => {
    await askQuestion()
    await send('restart', { tools: ['effacer_tout'] })
    expect(document.body.textContent).not.toContain('effacer_tout')
  })

  test('half a figure is never shown', async () => {
    await askQuestion()
    await send('delta', { text: 'Le chiffre est de 7 200' })
    expect(bubbles()[1].textContent).toContain('Le chiffre est de')
    expect(bubbles()[1].textContent).not.toContain('7')
    await send('delta', { text: ' 000 €' })
    expect(bubbles()[1].textContent).toContain('7 200 000 €')
  })

  test('nothing the model writes becomes HTML', async () => {
    await askQuestion()
    await send('delta', { text: '<img src=x onerror=alert(1)> <b>gras</b>' })
    expect(thread().querySelector('img, b, script')).toBeNull()
    expect(bubbles()[1].textContent).toContain('<b>gras</b>')
  })
})

describe('when it goes wrong', () => {
  test('a failure in the middle removes the words and keeps the question in the field', async () => {
    const { field } = await askQuestion()
    await send('delta', { text: 'La marge' })
    await send('error', { code: 'timeout', message: 'Le service met trop de temps à répondre, réessayez.' })
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(document.body.textContent).toContain('Le service met trop de temps')
    expect(screen.queryByText('La marge')).toBeNull()
    expect(field.value).toBe(QUESTION)
    expect(busyChanges).toEqual([true, false])
  })

  test('a failure before the first word is an ordinary error', async () => {
    answerQuestion = () => json({ error: { code: 'provider_error', message: 'x' } }, 502)
    const { field } = await askQuestion()
    expect(await screen.findByText(t.errors.chatProvider)).toBeTruthy()
    expect(field.value).toBe(QUESTION)
  })

  test('an API without streaming still answers', async () => {
    answerQuestion = () => json(reply(FINAL))
    await askQuestion()
    await waitFor(() => expect(bubbles()).toHaveLength(2))
    expect(bubbles()[1].textContent).toContain('Données fictives.')
  })

  test('the connection is cut and Echo finishes alone: its whole answer is shown, never the half', async () => {
    const { field } = await askQuestion()
    await send('delta', { text: 'La mar' })
    busy = true
    await act(async () => feed.error(new TypeError('network')))
    expect(await screen.findByText(t.chat.reconnecting)).toBeTruthy()
    expect(screen.queryByText('La mar')).toBeNull()
    expect(sent).toHaveLength(1)
    reply(FINAL)
    busy = false
    await waitFor(() => expect(bubbles()[1].textContent).toContain('Données fictives.'), { timeout: 4000 })
    expect(bubbles()).toHaveLength(2)
    await waitFor(() => expect(field.value).toBe(''))
    expect(screen.queryByRole('alert')).toBeNull()
    expect(sent).toHaveLength(1)   // the question is never sent a second time
  })

  test('the connection is cut and nothing was stored: an error, and the question stays', async () => {
    const { field } = await askQuestion()
    await send('delta', { text: 'La mar' })
    await act(async () => feed.close())   // the end without « done » is a cut as well
    expect(await screen.findByText(t.chat.cut)).toBeTruthy()
    expect(field.value).toBe(QUESTION)
    expect(busyChanges).toEqual([true, false])
  })

  test('the same question asked twice: an older identical answer is not taken for the new one', async () => {
    reply('Ancienne réponse.')
    const { field } = await askQuestion()
    await act(async () => feed.close())
    expect(await screen.findByText(t.chat.cut)).toBeTruthy()
    expect(field.value).toBe(QUESTION)
  })
})
