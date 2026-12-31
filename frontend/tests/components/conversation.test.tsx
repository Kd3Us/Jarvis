// VOI-06: the live conversation in the chat panel. The microphone, the player and the API are replaced: no sound, no network.
// The rules of the conversation are tried in tests/unit/conversation.test.ts; here, what the user sees and what leaves.
// Written before the screen (D13).

import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { Chat } from '../../src/components/Chat.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import { openMicrophone } from '../../src/voice/microphone.ts'

vi.mock('../../src/voice/microphone.ts', () => ({ openMicrophone: vi.fn() }))

const RATE = 16_000
const ANSWER = 'Votre marge brute est de 20 %. Elle baisse de cinq points.'

class FakeAudio {
  static made: FakeAudio[] = []
  src: string
  paused = true
  currentTime = 0
  onended: (() => void) | null = null
  onerror: (() => void) | null = null
  constructor(src: string) {
    this.src = src
    FakeAudio.made.push(this)
  }
  async play() {
    this.paused = false
  }
  pause() {
    this.paused = true
  }
  removeAttribute() {
    this.src = ''
  }
  load() {}
  end() {
    this.paused = true
    this.onended?.()
  }
}

let give: (samples: Float32Array) => void
let opened: number
let closed: number
let heard: string[]          // what the dictation answers, in order
let transcriptions: number
let spoken: string[]
let questions: Array<{ url: string; body: Record<string, unknown> }>
let stored: Array<{ role: string; text: string; tools?: string[] }>
let feed: ReadableStreamDefaultController<Uint8Array>
let answerQuestion: () => Response

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const streamed = () => new Response(new ReadableStream<Uint8Array>({ start: (controller) => { feed = controller } }),
  { headers: { 'Content-Type': 'text/event-stream' } })
const send = (name: string, data: unknown) =>
  act(async () => feed.enqueue(new TextEncoder().encode(`event: ${name}\ndata: ${JSON.stringify(data)}\n\n`)))

function reply(text: string) {
  stored = [...stored, { role: 'user', text: String(questions.at(-1)!.body.question) }, { role: 'assistant', text, tools: [] }]
  return { answer: stored.at(-1), messages: stored, llm_calls: 1, total_tokens: 1, spoken: true }
}

beforeEach(() => {
  FakeAudio.made = []
  opened = 0
  closed = 0
  heard = ['Quelle est ma marge ?']
  transcriptions = 0
  spoken = []
  questions = []
  stored = []
  answerQuestion = streamed
  vi.stubGlobal('Audio', FakeAudio)
  vi.mocked(openMicrophone).mockImplementation(async (onSound) => {
    give = onSound
    opened += 1
    return { rate: RATE, close: () => { closed += 1 } }
  })
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const url = String(input)
    if (url === '/api/voice/transcribe') {
      expect((init?.headers as Record<string, string>)['Content-Type']).toBe('audio/wav')
      transcriptions += 1
      return json({ text: heard.shift() ?? '', language: 'fr', duration_ms: 1000, stub: false })
    }
    if (url === '/api/voice/speak') {
      spoken.push((JSON.parse(String(init!.body)) as { text: string }).text)
      return json({ audio: 'AAAA', format: 'wav', mime_type: 'audio/wav', voice: 'ff_siwis', duration_ms: 600, timings: [], stub: false })
    }
    if (url === '/api/analysis/chat/reset') return json({ messages: (stored = []) })
    if (init?.method === 'POST') {
      questions.push({ url, body: JSON.parse(String(init.body)) as Record<string, unknown> })
      return answerQuestion()
    }
    return json({ available: true, reason: null, busy: false, document_readable: true, messages: stored, max_chars: 1000 })
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
  window.history.replaceState(null, '', '/')
})

async function openChat(lang: Lang = 'fr') {
  window.localStorage.setItem('echo.lang', lang)
  const t = DICTIONARIES[lang]
  const panel = (open: boolean, disabled = false) => (
    <LanguageProvider>
      <Chat open={open} disabled={disabled} onBusy={() => {}} onOpenChange={() => {}} />
    </LanguageProvider>
  )
  const view = render(panel(true))
  const field = await screen.findByLabelText<HTMLTextAreaElement>(t.chat.fieldLabel)
  return { t, field, user: userEvent.setup(), unmount: view.unmount,
    show: (open: boolean, disabled = false) => view.rerender(panel(open, disabled)) }
}

const button = (name: string) => screen.getByRole<HTMLButtonElement>('button', { name })

async function converse(lang: Lang = 'fr') {
  const chat = await openChat(lang)
  await chat.user.click(button(chat.t.conversation.start))
  await screen.findByText(chat.t.conversation.phase.listening)
  return chat
}

const hear = (level: number, ms: number) => act(async () => {
  for (let done = 0; done < ms; done += 20) give(new Float32Array((RATE * 20) / 1000).fill(level))
})

// Words with their short holes, then a silence. The dictation answers in between
async function say(ms: number, silence: number) {
  for (let done = 0; done < ms; done += 400) {
    await hear(0.1, 320)
    await hear(0.001, 80)
  }
  await hear(0.0005, 600)
  await act(async () => new Promise((resolve) => setTimeout(resolve, 0)))
  await hear(0.0005, silence - 600)
}

const thread = () => screen.getByRole('log')
const playing = () => FakeAudio.made.filter((audio) => !audio.paused)

describe('the conversation', () => {
  test('a click opens the microphone, and says that it stays open and that nothing is read again', async () => {
    const { t } = await openChat()
    expect(button(t.conversation.start).title).toBe(t.conversation.startNote)
    expect(opened).toBe(0)
    await userEvent.setup().click(button(t.conversation.start))
    await screen.findByText(t.conversation.phase.listening)
    expect(document.body.textContent).toContain(t.conversation.onNote)
    expect(button(t.dictation.start).disabled).toBe(true)   // one use of the microphone at a time
    expect(screen.queryByRole('switch')).toBeNull()          // every answer is spoken
  })

  test('what is said is shown, leaves alone, and the first sentence of the answer is spoken before its end', async () => {
    const { t, field } = await converse()
    await say(1200, 700)
    expect(within(thread()).getByText('Quelle est ma marge ?')).toBeTruthy()
    expect(questions).toEqual([])
    await hear(0.0005, 1000)
    expect(questions).toEqual([{ url: '/api/analysis/chat', body: { question: 'Quelle est ma marge ?', spoken: true } }])
    expect(field.value).toBe('')
    expect(within(thread()).getAllByText('Quelle est ma marge ?')).toHaveLength(1)   // no longer « being said »

    await send('delta', { text: 'Votre marge brute est de 20 %. Elle' })
    await waitFor(() => expect(spoken).toEqual(['Votre marge brute est de 20 %.']))
    await waitFor(() => expect(playing()).toHaveLength(1))
    expect(document.body.textContent).toContain(t.conversation.phase.speaking)

    await send('done', reply(ANSWER))
    await waitFor(() => expect(spoken).toEqual(['Votre marge brute est de 20 %.', 'Elle baisse de cinq points.']))
    await act(async () => FakeAudio.made[0].end())
    await waitFor(() => expect(playing()).toHaveLength(1))
    await act(async () => FakeAudio.made[1].end())
    await screen.findByText(t.conversation.phase.listening)
    expect(thread().textContent).toContain('Elle baisse de cinq points.')
  })

  test('the user speaks over Echo: silence at once, and the next question leaves with it', async () => {
    const { t } = await converse()
    await say(1200, 1700)
    await send('done', reply(ANSWER))
    await waitFor(() => expect(playing()).toHaveLength(1))
    heard = ['Et la marge nette ?']
    await hear(0.1, 400)
    expect(playing()).toEqual([])
    expect(document.body.textContent).toContain(t.conversation.phase.hearing)
    await say(800, 1700)
    expect(questions.map(({ body }) => body.question)).toEqual(['Quelle est ma marge ?', 'Et la marge nette ?'])
    expect(FakeAudio.made[0].src).toBe('')   // nobody can start it again
    expect(thread().textContent).toContain('Elle baisse de cinq points.')   // still to be read
  })

  test('a button silences Echo, for those who do not want to speak over it', async () => {
    const { t, user } = await converse()
    await say(1200, 1700)
    const hush = button(t.conversation.interrupt)   // always at the same place: nobody ends the conversation by mistake
    expect(hush.getAttribute('aria-disabled')).toBe('true')
    await send('done', reply(ANSWER))
    await screen.findByText(t.conversation.phase.speaking)
    expect(hush.getAttribute('aria-disabled')).toBe('false')
    await user.click(hush)
    expect(playing()).toEqual([])
    await screen.findByText(t.conversation.phase.listening)
    expect(document.activeElement).toBe(hush)   // the keyboard does not lose its place
  })

  test('with « Voice answers » on, an answer is not spoken twice', async () => {
    window.localStorage.setItem('echo.voiceAnswers', 'on')
    await converse()
    await say(1200, 1700)
    await send('done', reply('Une seule phrase.'))
    await waitFor(() => expect(playing()).toHaveLength(1))
    await act(async () => new Promise((resolve) => setTimeout(resolve, 20)))
    expect(spoken).toEqual(['Une seule phrase.'])
    window.localStorage.removeItem('echo.voiceAnswers')
  })

  test('a typed question is answered aloud too', async () => {
    const { user, field } = await converse()
    await user.type(field, 'Et mes ventes ?{Enter}')
    expect(questions[0].body).toEqual({ question: 'Et mes ventes ?', spoken: true })
    expect(field.value).toBe('')
    await send('done', reply('Elles montent.'))
    await waitFor(() => expect(spoken).toEqual(['Elles montent.']))
  })
})

// For us, to try and to measure (D67): only with ?debug=1 in the address, like « Technical details » (D20)
describe('how long an answer took', () => {
  const debug = () => window.history.replaceState(null, '', '/?debug=1')
  const bar = (label: string) => screen.getByRole('region', { name: label }).textContent

  test.each<Lang>(['fr', 'en'])('the user never sees it: what the bar says does not change (%s)', async (lang) => {
    const { t } = await converse(lang)
    const before = bar(t.conversation.label)
    expect(before).toContain(t.conversation.onNote)
    await say(1200, 1700)
    await send('done', reply('Une seule phrase.'))
    await waitFor(() => expect(playing()).toHaveLength(1))
    expect(bar(t.conversation.label)).toBe(before!.replace(t.conversation.phase.listening, t.conversation.phase.speaking))
    expect(document.querySelector('.conversation__durations')).toBeNull()   // not even an empty line
    await act(async () => FakeAudio.made[0].end())
    await screen.findByText(t.conversation.phase.listening)
    expect(bar(t.conversation.label)).toBe(before)
  })

  test('with ?debug=1: each step, in the place of the note', async () => {
    debug()
    const { t } = await converse()
    expect(bar(t.conversation.label)).toContain(t.conversation.onNote)   // nothing to show yet
    await say(1200, 1700)
    await send('done', reply('Une seule phrase.'))
    await waitFor(() => expect(playing()).toHaveLength(1))
    expect(bar(t.conversation.label)).toMatch(
      /De la fin de la question au premier son : \d+,\d s \(avant l’envoi \d+,\d s, début de la réponse \d+,\d s, voix \d+,\d s\)\. Dictée : \d+,\d s\./)
    expect(bar(t.conversation.label)).not.toContain(t.conversation.onNote)
  })

  test('with ?debug=1, a typed question: no dictation', async () => {
    debug()
    const { t, user, field } = await converse()
    await user.type(field, 'Et mes ventes ?{Enter}')
    await send('done', reply('Elles montent.'))
    await waitFor(() => expect(bar(t.conversation.label)).toMatch(/De la fin de la question au premier son : \d+,\d s \(début/))
    expect(bar(t.conversation.label)).not.toContain('Dictée :')   // nothing was dictated
  })

  test('with ?debug=1, in English', async () => {
    debug()
    const { t } = await converse('en')
    await say(1200, 1700)
    await send('done', reply('Une phrase.'))
    await waitFor(() => expect(bar(t.conversation.label)).toMatch(/From the end of the question to the first sound: \d+\.\d s \(before/))
  })
})

describe('two clicks', () => {
  test('on « Terminer »: the microphone does not open again', async () => {
    const { t, user } = await converse()
    await user.dblClick(button(t.conversation.end))
    expect([opened, closed]).toEqual([1, 1])
  })

  test('nor with the Enter key held down; the Tab key held down goes on', async () => {
    const { t, user, field } = await converse()
    field.focus()
    await user.keyboard('{Tab>8/}')
    expect(document.activeElement).not.toBe(button(t.conversation.end))
    button(t.conversation.end).focus()
    await user.keyboard('{Enter>3/}')
    expect([opened, closed]).toEqual([1, 1])
  })

  test('on « Parler avec Echo »: the conversation starts', async () => {
    const { t, user } = await openChat()
    await user.dblClick(button(t.conversation.start))
    await screen.findByText(t.conversation.phase.listening)
    expect([opened, closed]).toEqual([1, 0])
  })
})

describe('what the screen says during the conversation', () => {
  test('a screen reader does not read the answer aloud too: it would speak over Echo, and into the microphone', async () => {
    const { t, user } = await converse()
    await say(1200, 1700)
    expect(thread().getAttribute('aria-live')).toBe('off')
    await send('done', reply(ANSWER))
    await user.click(button(t.conversation.end))
    expect(thread().getAttribute('aria-live')).toBeNull()
  })

  test('a sound refused by the browser: words that fit this mode', async () => {
    vi.spyOn(FakeAudio.prototype, 'play').mockRejectedValue(Object.assign(new Error(''), { name: 'NotAllowedError' }))
    const { t } = await converse()
    await say(1200, 1700)
    await send('done', reply('Une phrase.'))
    expect((await screen.findByRole('alert')).textContent).toBe(t.conversation.blocked)
  })
})

test('a question about an image that is being prepared waits for it', async () => {
  let ready: () => void = () => {}
  vi.stubGlobal('createImageBitmap', () => new Promise((resolve) => {
    ready = () => resolve({ width: 10, height: 10, close: () => {} })
  }))
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(
    { fillRect: () => {}, drawImage: () => {} } as unknown as CanvasRenderingContext2D as never)
  vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockReturnValue('data:image/jpeg;base64,SMALL')
  answerQuestion = () => json(reply('Le total est de 42,50 €.'))
  const { user } = await converse()
  await user.upload(document.querySelector<HTMLInputElement>('input[type=file]')!, new File(['x'], 'recu.jpg', { type: 'image/jpeg' }))
  await say(1200, 1700)
  expect(questions).toEqual([])
  await act(async () => ready())
  await waitFor(() => expect(questions.map(({ url }) => url)).toEqual(['/api/analysis/chat/image']))
  await waitFor(() => expect(spoken).toEqual(['Le total est de 42,50 €.']))
  expect(closed).toBe(0)
})

describe('the end of the conversation', () => {
  test('a click on the same button', async () => {
    const { t, user } = await converse()
    await user.click(button(t.conversation.end))
    expect(closed).toBe(1)
    expect(button(t.conversation.start)).toBe(document.activeElement)
    expect(screen.getByRole('switch')).toBeTruthy()
    await say(800, 1700)
    expect(transcriptions).toBe(0)
  })

  test('the panel closed, or the screen left', async () => {
    const { show, unmount } = await converse()
    show(false)
    expect(closed).toBe(1)
    show(true)
    await userEvent.setup().click(button(DICTIONARIES.fr.conversation.start))
    unmount()
    await waitFor(() => expect(closed).toBe(2))
  })

  test('the first question fails after another one was asked: only this one counts', async () => {
    const { field } = await converse()
    await say(1200, 1700)
    heard = ['Parle-moi de mes ventes.']
    await say(800, 1700)
    answerQuestion = () => json({ error: { code: 'provider_error', message: 'Message du serveur' } }, 502)
    await send('error', { code: 'timeout', message: 'Trop long' })
    await waitFor(() => expect(questions).toHaveLength(2))
    await waitFor(() => expect(field.value).toBe('Parle-moi de mes ventes.'))   // it fails too: it comes back, alone
    expect(closed).toBe(1)
  })

  test('no answer: the reason is on the screen, the question in the field, and the microphone is closed', async () => {
    answerQuestion = () => json({ error: { code: 'provider_error', message: 'Message du serveur' } }, 502)
    const { t, field } = await converse()
    await say(1200, 1700)
    await waitFor(() => expect(field.value).toBe('Quelle est ma marge ?'))
    expect(closed).toBe(1)
    expect(document.body.textContent).toContain(t.chat.keptInField)
  })

  test('a microphone refused by the user: its message, and the written chat still works', async () => {
    vi.mocked(openMicrophone).mockRejectedValue(new DOMException('', 'NotAllowedError'))
    const { t, user, field } = await openChat()
    await user.click(button(t.conversation.start))
    expect((await screen.findByRole('alert')).textContent).toBe(t.dictation.problems.denied)
    await user.type(field, 'Et mes ventes ?{Enter}')
    expect(questions).toHaveLength(1)
  })

  test('a browser that cannot listen says it in its own words', async () => {
    vi.mocked(openMicrophone).mockRejectedValue(new DOMException('', 'NoLiveSound'))
    const { t, user } = await openChat()
    await user.click(button(t.conversation.start))
    expect((await screen.findByRole('alert')).textContent).toBe(t.conversation.unsupported)
  })
})

test('during an approval the question waits, then leaves', async () => {
  const { show } = await converse()
  show(true, true)
  await say(1200, 1700)
  expect(questions).toEqual([])
  show(true, false)
  await waitFor(() => expect(questions).toHaveLength(1))
  expect(closed).toBe(0)
})

test('a new conversation silences Echo, and the microphone stays open', async () => {
  const { t, user } = await converse()
  await say(1200, 1700)
  await send('done', reply(ANSWER))
  await waitFor(() => expect(playing()).toHaveLength(1))
  await user.click(button(t.chat.reset))
  await waitFor(() => expect(playing()).toEqual([]))
  expect(closed).toBe(0)
})

test('the dictation is what it was outside this mode: the text goes into the field and does not leave', async () => {
  const { t } = await openChat()
  expect(button(t.dictation.start).disabled).toBe(false)
  expect(screen.getByRole('switch')).toBeTruthy()
})

test('in English, the screen asks to speak French', async () => {
  const { t } = await converse('en')
  expect(t.conversation.phase.listening).toContain('French')
  expect(document.body.textContent).toContain(t.conversation.onNote)
})
