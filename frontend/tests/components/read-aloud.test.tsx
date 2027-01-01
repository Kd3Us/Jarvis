// VOI-05: the answers of the chat read aloud. The player and the API are replaced: no sound, no network.
// What matters: « stop » is immediate, only one voice speaks, nothing speaks behind a closed panel.
// Written before the implementation (D13).

import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { Chat } from '../../src/components/Chat.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import { speechParts } from '../../src/voice/speechParts.ts'

const SHORT = 'La marge brute est de 20,00 %.'
// More than two parts
const LONG = ['Première partie.', 'Deuxième partie du texte. '.repeat(40).trim(), 'Troisième partie du texte. '.repeat(40).trim()]
  .join('\n')

class FakeAudio {
  static made: FakeAudio[] = []
  static blocked = false
  static unreadable = false
  src: string
  paused = true
  onended: (() => void) | null = null
  onerror: (() => void) | null = null
  constructor(src: string) {
    this.src = src
    FakeAudio.made.push(this)
  }
  async play() {
    if (FakeAudio.blocked) throw Object.assign(new Error('x'), { name: 'NotAllowedError' })
    if (this.src === '') return
    this.paused = false
    if (FakeAudio.unreadable) this.onerror?.()
  }
  removeAttribute() {
    this.src = ''
  }
  load() {}
  pause() {
    this.paused = true
  }
  end() {
    this.paused = true
    this.onended?.()
  }
}

const playing = () => FakeAudio.made.filter((audio) => !audio.paused)

let spoken: string[]
let asked: Array<Record<string, unknown>>
let answerSpeech: (text: string) => Promise<Response> | Response
let history: Array<{ role: string; text: string }>
let nextAnswer: string
let answerQuestion: (reply: () => Response) => Promise<Response> | Response

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const sound = (text: string, stub = false) =>
  json({ audio: btoa(unescape(encodeURIComponent(text.slice(0, 20)))), format: 'wav', mime_type: 'audio/wav',
    voice: 'ff_siwis', duration_ms: 600, timings: [], stub })
const refused = (status: number, code: string) => json({ error: { code, message: 'Message du serveur' } }, status)

beforeEach(() => {
  FakeAudio.made = []
  FakeAudio.blocked = false
  FakeAudio.unreadable = false
  spoken = []
  asked = []
  answerSpeech = (text) => sound(text)
  history = [{ role: 'user', text: 'Quelle marge ?' }, { role: 'assistant', text: SHORT }]
  nextAnswer = 'Nouvelle réponse.'
  answerQuestion = (reply) => reply()
  vi.stubGlobal('Audio', FakeAudio)
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const url = String(input)
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {}
    if (url === '/api/voice/speak') {
      spoken.push(String(body.text))
      return answerSpeech(String(body.text))
    }
    if (url === '/api/analysis/chat/reset') {
      history = []
      return json({ messages: [] })
    }
    if (init?.method === 'POST') {
      asked.push(body)
      return answerQuestion(() => {
        const answer = { role: 'assistant', text: nextAnswer }
        history = [...history, { role: 'user', text: String(body.question) }, answer]
        return json({ answer, messages: history, llm_calls: 1, total_tokens: 1, spoken: body.spoken })
      })
    }
    return json({ available: true, reason: null, busy: false, document_readable: true, messages: history, max_chars: 1000 })
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
})

async function openChat(lang: Lang = 'fr') {
  window.localStorage.setItem('echo.lang', lang)
  const t = DICTIONARIES[lang]
  const panel = (open: boolean) => (
    <LanguageProvider>
      <Chat open={open} disabled={false} onBusy={() => {}} onOpenChange={() => {}} />
    </LanguageProvider>
  )
  const view = render(panel(true))
  const field = await screen.findByLabelText<HTMLTextAreaElement>(t.chat.fieldLabel)
  return { t, field, user: userEvent.setup(), show: (open: boolean) => view.rerender(panel(open)), unmount: view.unmount }
}

const listen = (t: typeof DICTIONARIES.fr) => screen.getAllByRole('button', { name: t.readAloud.listen })
// While a voice runs there are two: under the answer, then at the bottom of the panel, always visible
const stopButtons = (t: typeof DICTIONARIES.fr) => screen.findAllByRole('button', { name: t.readAloud.stop })

// A question whose answer comes when the test says so
function slowQuestion() {
  let release: () => void = () => {}
  answerQuestion = (reply) => new Promise((resolve) => {
    release = () => resolve(reply())
  })
  return () => act(async () => release())
}

async function ask(user: ReturnType<typeof userEvent.setup>, field: HTMLTextAreaElement, text: string) {
  await user.type(field, `${text}{Enter}`)
  await waitFor(() => expect(asked.at(-1)?.question).toBe(text))
}

// --- one answer ------------------------------------------------------------------------------------------

describe('listening to an answer', () => {
  test('a click sends its text, plays the sound, and the button comes back at the end', async () => {
    const { t, user } = await openChat()
    expect(listen(t)).toHaveLength(1)   // the answers only, not the questions
    await user.click(listen(t)[0])
    expect(await stopButtons(t)).toHaveLength(2)
    expect(spoken).toEqual([SHORT])
    expect(FakeAudio.made[0].src).toMatch(/^data:audio\/wav;base64,/)
    await waitFor(() => expect(playing()).toHaveLength(1))
    expect(screen.getByText(t.readAloud.speaking)).toBeTruthy()
    act(() => FakeAudio.made[0].end())
    await waitFor(() => expect(listen(t)).toHaveLength(1))
    expect(screen.queryByText(t.readAloud.speaking)).toBeNull()
    expect(screen.queryByText(t.readAloud.stub)).toBeNull()   // a real voice is not said to be fictitious
  })

  test('a long answer is read part by part, the next one asked in advance, in order', async () => {
    history = [{ role: 'assistant', text: LONG }]
    const parts = speechParts(LONG)
    expect(parts.length).toBeGreaterThan(2)
    const { t, user } = await openChat()
    await user.click(listen(t)[0])
    for (let i = 0; i < parts.length; i += 1) {
      await waitFor(() => expect(FakeAudio.made).toHaveLength(i + 1))
      await waitFor(() => expect(playing()).toEqual([FakeAudio.made[i]]))
      await waitFor(() => expect(spoken).toEqual(parts.slice(0, i + 2)))   // the next one is ready, not later ones
      act(() => FakeAudio.made[i].end())
    }
    await waitFor(() => expect(listen(t)).toHaveLength(1))
  })

  test('the stub is said to be a stub, and it can still be read after the short sound', async () => {
    answerSpeech = (text) => sound(text, true)
    const { t, user } = await openChat()
    await user.click(listen(t)[0])
    expect(await screen.findByText(t.readAloud.stub)).toBeTruthy()
    act(() => FakeAudio.made[0].end())
    await waitFor(() => expect(listen(t)).toHaveLength(1))
    expect(screen.getByText(t.readAloud.stub)).toBeTruthy()
  })
})

// --- stop is immediate -------------------------------------------------------------------------------------

describe('stopping', () => {
  test.each([['under the answer', 0], ['at the bottom of the panel', 1]])(
    '%s: silences the player during the click itself, and no other part follows', async (_where, place) => {
      history = [{ role: 'assistant', text: LONG }]
      const { t, user } = await openChat()
      await user.click(listen(t)[0])
      await waitFor(() => expect(playing()).toHaveLength(1))
      const button = (await stopButtons(t))[place]
      act(() => button.click())   // nothing awaited: the sound must be off when the click returns
      expect(playing()).toEqual([])
      await act(async () => {})
      expect(FakeAudio.made).toHaveLength(1)
      expect(listen(t)).toHaveLength(1)
      await FakeAudio.made[0].play()   // the « play » key of the keyboard
      expect(playing()).toEqual([])
    })

  test('while the voice is being prepared, the late sound is never played', async () => {
    let answer: (response: Response) => void = () => {}
    answerSpeech = () => new Promise((resolve) => {
      answer = resolve
    })
    const { t, user } = await openChat()
    await user.click(listen(t)[0])
    expect(await screen.findByText(t.readAloud.preparing)).toBeTruthy()
    await user.click((await stopButtons(t))[0])
    await act(async () => answer(sound('x')))
    expect(FakeAudio.made).toEqual([])
  })

  test('another answer replaces the one that speaks', async () => {
    history = [{ role: 'assistant', text: 'Un.' }, { role: 'assistant', text: 'Deux.' }]
    const { t, user } = await openChat()
    await user.click(listen(t)[0])
    await waitFor(() => expect(playing()).toHaveLength(1))
    await user.click(listen(t)[0])   // the only one left with « listen »: the second answer
    await waitFor(() => expect(FakeAudio.made).toHaveLength(2))
    expect(FakeAudio.made[0].paused).toBe(true)
    expect(playing()).toEqual([FakeAudio.made[1]])
    expect(spoken).toEqual(['Un.', 'Deux.'])
  })

  test.each(['closing the panel', 'leaving the screen', 'asking a question', 'starting a new conversation'])(
    '%s stops the voice', async (action) => {
      slowQuestion()   // no answer: the question alone must stop the voice
      const { t, field, user, show, unmount } = await openChat()
      await user.click(listen(t)[0])
      await waitFor(() => expect(playing()).toHaveLength(1))
      if (action === 'closing the panel') show(false)
      else if (action === 'leaving the screen') unmount()
      else if (action === 'asking a question') await ask(user, field, 'Et la trésorerie ?')
      else await user.click(screen.getByRole('button', { name: t.chat.reset }))
      await waitFor(() => expect(playing()).toEqual([]))
    })

  test('closing the panel stops an older answer listened to while a question runs', async () => {
    slowQuestion()
    const { t, field, user, show } = await openChat()
    await ask(user, field, 'Et la trésorerie ?')
    await user.click(listen(t)[0])
    await waitFor(() => expect(playing()).toHaveLength(1))
    show(false)
    expect(playing()).toEqual([])
  })

  test('an answer that arrives behind a closed panel is not read', async () => {
    const release = slowQuestion()
    const { t, field, user, show } = await openChat()
    await user.click(screen.getByRole('switch', { name: t.readAloud.toggle }))
    await ask(user, field, 'Et la trésorerie ?')
    show(false)
    await release()
    await act(async () => new Promise((done) => setTimeout(done, 20)))   // a reading starts just after the answer
    expect(spoken).toEqual([])
  })

  test('after an answer the keyboard is back in the field, so that « Escape » closes the panel', async () => {
    const release = slowQuestion()
    const { t, field, user } = await openChat()
    await ask(user, field, 'Et la trésorerie ?')
    const elsewhere = listen(t)[0]
    act(() => {
      elsewhere.focus()
      elsewhere.blur()   // nothing has the keyboard: what a real browser does when the field is disabled
    })
    expect(document.activeElement).toBe(document.body)
    await release()
    await waitFor(() => expect(document.activeElement).toBe(field))
  })

  test('the keyboard is not taken back from a user who went elsewhere', async () => {
    const release = slowQuestion()
    const { t, field, user } = await openChat()
    await ask(user, field, 'Et la trésorerie ?')
    act(() => listen(t)[0].focus())
    await release()
    await screen.findByText('Nouvelle réponse.')
    expect(document.activeElement).toBe(listen(t)[0])
  })
})

// --- voice answers ------------------------------------------------------------------------------------------

describe('« voice answers »', () => {
  test('off by default: a new answer is not read and the question is not marked as spoken', async () => {
    const { t, field, user } = await openChat()
    expect(screen.getByRole('switch', { name: t.readAloud.toggle })).toHaveProperty('checked', false)
    await ask(user, field, 'Et la trésorerie ?')
    await screen.findByText('Nouvelle réponse.')
    expect(spoken).toEqual([])
    expect(asked[0].spoken).toBe(false)
  })

  test('on: the new answer is asked as a spoken one and read; the old ones are not', async () => {
    const { t, field, user } = await openChat()
    await user.click(screen.getByRole('switch', { name: t.readAloud.toggle }))
    expect(spoken).toEqual([])
    await ask(user, field, 'Et la trésorerie ?')
    await waitFor(() => expect(spoken).toEqual(['Nouvelle réponse.']))
    expect(asked[0].spoken).toBe(true)
    await waitFor(() => expect(playing()).toHaveLength(1))
  })

  test('the choice is kept for the next visit, where nothing speaks by itself', async () => {
    const first = await openChat()
    await first.user.click(screen.getByRole('switch', { name: first.t.readAloud.toggle }))
    first.unmount()
    const { t } = await openChat()
    expect(screen.getByRole('switch', { name: t.readAloud.toggle })).toHaveProperty('checked', true)
    await act(async () => {})
    expect(spoken).toEqual([])
  })

  test('switching it off silences the voice at once', async () => {
    const { t, field, user } = await openChat()
    const toggle = screen.getByRole('switch', { name: t.readAloud.toggle })
    await user.click(toggle)
    await ask(user, field, 'Et la trésorerie ?')
    await waitFor(() => expect(playing()).toHaveLength(1))
    act(() => toggle.click())
    expect(playing()).toEqual([])
  })
})

// --- what can go wrong -----------------------------------------------------------------------------------------

describe('when the voice is not possible', () => {
  test.each<[string, () => Response, keyof typeof DICTIONARIES.fr.readAloud.problems]>([
    ['no provider', () => refused(501, 'not_implemented'), 'notAvailable'],
    ['too many requests', () => refused(429, 'rate_limited'), 'rateLimited'],
    ['a provider error', () => refused(502, 'provider_error'), 'failed'],
  ])('%s: a message of the screen, and the written answer stays', async (_case, answer, problem) => {
    answerSpeech = answer
    const { t, user } = await openChat('en')
    await user.click(listen(t)[0])
    expect(await screen.findByText(t.readAloud.problems[problem])).toBeTruthy()
    expect(screen.queryByText('Message du serveur')).toBeNull()
    expect(screen.getByText(SHORT)).toBeTruthy()
    expect(listen(t)).toHaveLength(1)
  })

  test('a failure in the middle keeps what was said and tells it', async () => {
    history = [{ role: 'assistant', text: LONG }]
    answerSpeech = (text) => (text.startsWith('Première') ? sound(text) : refused(503, 'provider_unavailable'))
    const { t, user } = await openChat()
    await user.click(listen(t)[0])
    await waitFor(() => expect(playing()).toHaveLength(1))
    expect(screen.queryByRole('alert')).toBeNull()   // the first part is still speaking
    act(() => FakeAudio.made[0].end())
    expect(await screen.findByText(t.readAloud.problems.failed)).toBeTruthy()
  })

  test('a sound that cannot be played is said', async () => {
    FakeAudio.unreadable = true
    const { t, user } = await openChat()
    await user.click(listen(t)[0])
    expect(await screen.findByText(t.readAloud.problems.failed)).toBeTruthy()
  })

  test('the message goes away with the answer it was about', async () => {
    answerSpeech = () => refused(501, 'not_implemented')
    const { t, field, user } = await openChat()
    await user.click(listen(t)[0])
    await screen.findByText(t.readAloud.problems.notAvailable)
    await user.click(screen.getByRole('button', { name: t.chat.reset }))
    await waitFor(() => expect(screen.queryByText(t.readAloud.problems.notAvailable)).toBeNull())
    await ask(user, field, 'Et la trésorerie ?')
    await screen.findByText('Nouvelle réponse.')
    expect(screen.queryByText(t.readAloud.problems.notAvailable)).toBeNull()
  })

  test('a browser that refuses to keep the choice: it still works for this visit', async () => {
    const refuse = () => {
      throw new DOMException('x', 'SecurityError')
    }
    const { t, field, user } = await openChat()
    const get = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(refuse)
    const set = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(refuse)
    await user.click(screen.getByRole('switch', { name: t.readAloud.toggle }))
    await ask(user, field, 'Et la trésorerie ?')
    expect(asked[0].spoken).toBe(true)
    get.mockRestore()
    set.mockRestore()
    await user.click(screen.getByRole('switch', { name: t.readAloud.toggle }))   // off again for the next test
  })

  test('a browser that blocks the sound is explained', async () => {
    FakeAudio.blocked = true
    const { t, user } = await openChat()
    await user.click(listen(t)[0])
    expect(await screen.findByText(t.readAloud.problems.blocked)).toBeTruthy()
  })
})
