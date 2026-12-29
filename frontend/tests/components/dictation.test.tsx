// VOI-02: dictation in the chat panel. The microphone, the recorder and the API are replaced: no sound, no
// network. What matters: the text is shown and editable before it is sent, a refused microphone never blocks
// the typed chat, and the microphone is always released. Written before the implementation (D13).

import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { Chat } from '../../src/components/Chat.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'

const HEARD = 'Quel est le chiffre d’affaires de Sorvenac ?'
const READY = { available: true, reason: null, busy: false, document_readable: true, messages: [], max_chars: 1000 }

// --- the browser, replaced -------------------------------------------------------------------------

class FakeTrack {
  stopped = false
  stop() {
    this.stopped = true
  }
}

class FakeStream {
  tracks = [new FakeTrack()]
  getTracks() {
    return this.tracks
  }
}

class FakeRecorder {
  static made: FakeRecorder[] = []
  static sound = 'sound'
  static silentStop = false   // a recorder that never says it has stopped
  static broken = false       // a recorder that cannot be created
  static isTypeSupported = (type: string) => type.startsWith('audio/webm')
  state = 'inactive'
  ondataavailable: ((event: { data: Blob }) => void) | null = null
  onstop: (() => void) | null = null
  onerror: (() => void) | null = null
  readonly mimeType: string
  readonly stream: FakeStream
  constructor(stream: FakeStream, options: { mimeType: string }) {
    if (FakeRecorder.broken) throw Object.assign(new Error('x'), { name: 'NotSupportedError' })
    this.stream = stream
    this.mimeType = options.mimeType
    FakeRecorder.made.push(this)
  }
  start() {
    this.state = 'recording'
  }
  stop() {
    this.state = 'inactive'
    if (FakeRecorder.silentStop) return
    if (FakeRecorder.sound) this.ondataavailable?.({ data: new Blob([FakeRecorder.sound]) })
    this.onstop?.()
  }
}

interface Sent { url: string; type: string; body: unknown }

let streams: FakeStream[]
let microphone: ReturnType<typeof vi.fn>
let transcriptions: Sent[]
let questions: string[]
let answerTranscription: () => Promise<Response> | Response

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const heard = (text: string, stub = false) => json({ text, language: 'fr', duration_ms: 1200, stub })
const refused = (status: number, code: string) => json({ error: { code, message: 'Message du serveur' } }, status)

beforeEach(() => {
  streams = []
  transcriptions = []
  questions = []
  answerTranscription = () => heard(HEARD)
  FakeRecorder.made = []
  FakeRecorder.sound = 'sound'
  FakeRecorder.silentStop = false
  FakeRecorder.broken = false
  microphone = vi.fn(async () => {
    const stream = new FakeStream()
    streams.push(stream)
    return stream
  })
  vi.stubGlobal('MediaRecorder', FakeRecorder)
  Object.defineProperty(navigator, 'mediaDevices', { value: { getUserMedia: microphone }, configurable: true })
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const url = String(input)
    if (url === '/api/voice/transcribe') {
      const headers = init?.headers as Record<string, string>
      transcriptions.push({ url, type: headers['Content-Type'], body: init?.body })
      return answerTranscription()
    }
    if (init?.method === 'POST') {
      const { question } = JSON.parse(String(init.body)) as { question: string }
      questions.push(question)
      return json({ answer: { role: 'assistant', text: 'ok' }, messages: [{ role: 'user', text: question },
        { role: 'assistant', text: 'ok' }], llm_calls: 1, total_tokens: 1, spoken: false })
    }
    return json(READY)
  })
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  Reflect.deleteProperty(navigator, 'mediaDevices')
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
  return { t, field, user: userEvent.setup(), show: (open: boolean, disabled = false) => view.rerender(panel(open, disabled)),
    unmount: view.unmount }
}

const button = (name: string) => screen.getByRole('button', { name })

async function dictate({ t, user }: Awaited<ReturnType<typeof openChat>>) {
  await user.click(button(t.dictation.start))
  await user.click(await screen.findByRole('button', { name: t.dictation.stop }))
}

// A transcription that answers when the test says so
function slowAnswer() {
  let answer: (response: Response) => void = () => {}
  answerTranscription = () => new Promise((resolve) => {
    answer = resolve
  })
  return (text: string) => act(async () => answer(heard(text)))
}

// --- the usual path --------------------------------------------------------------------------------------

describe('dictating a question', () => {
  test('the text lands in the field, editable, and nothing is sent', async () => {
    const { t, field, user } = await openChat()
    await user.click(button(t.dictation.start))
    await user.click(await screen.findByRole('button', { name: t.dictation.stop }))
    await waitFor(() => expect(field.value).toBe(HEARD))
    expect(transcriptions).toHaveLength(1)
    expect(transcriptions[0].type).toBe('audio/webm;codecs=opus')
    expect(transcriptions[0].body).toBeInstanceOf(Blob)
    expect(questions).toEqual([])
    expect(await screen.findByText(t.dictation.added)).toBeTruthy()
    await user.type(field, ' En 2025 ?')
    await user.click(button(t.chat.send))
    expect(questions).toEqual([`${HEARD} En 2025 ?`])
  })

  test('it joins what was already typed', async () => {
    const { t, field, user } = await openChat()
    await user.type(field, 'Bonjour.')
    await user.click(button(t.dictation.start))
    await user.click(await screen.findByRole('button', { name: t.dictation.stop }))
    await waitFor(() => expect(field.value).toBe(`Bonjour. ${HEARD}`))
  })

  test('a question cannot leave while the microphone is on', async () => {
    const { t, field, user } = await openChat()
    await user.type(field, 'Bonjour')
    await user.click(button(t.dictation.start))
    await screen.findByRole('button', { name: t.dictation.stop })
    expect(button(t.chat.send)).toHaveProperty('disabled', true)
    await user.type(field, '{Enter}')
    expect(questions).toEqual([])
  })

  test('nor while the text is being written, and what is typed meanwhile is kept', async () => {
    const answer = slowAnswer()
    const chat = await openChat()
    await dictate(chat)
    await chat.user.type(chat.field, 'Bonjour{Enter}')
    expect(questions).toEqual([])
    await answer(HEARD)
    await waitFor(() => expect(chat.field.value).toBe(`Bonjour ${HEARD}`))
    expect(questions).toEqual([])
  })

  test('nor at the very moment the text appears: it could not have been read', async () => {
    const chat = await openChat()
    await dictate(chat)
    await waitFor(() => expect(chat.field.value).toBe(HEARD))
    fireEvent.keyDown(chat.field, { key: 'Enter' })                 // pressed too early
    await screen.findByText(chat.t.dictation.added)
    fireEvent.keyDown(chat.field, { key: 'Enter', repeat: true })   // a key held down
    expect(questions).toEqual([])
    fireEvent.keyDown(chat.field, { key: 'Enter' })
    await waitFor(() => expect(questions).toEqual([HEARD]))
  })

  test('once the question has left, the screen no longer asks to read it', async () => {
    const chat = await openChat()
    await dictate(chat)
    await screen.findByText(chat.t.dictation.added)
    await chat.user.click(button(chat.t.chat.send))
    await waitFor(() => expect(questions).toHaveLength(1))
    expect(screen.queryByText(chat.t.dictation.added)).toBeNull()
  })

  test('the keyboard is never lost: the button keeps the focus, « Annuler » gives it to the field', async () => {
    const { t, field, user } = await openChat()
    await user.click(button(t.dictation.start))
    expect(document.activeElement).toBe(await screen.findByRole('button', { name: t.dictation.stop }))
    await user.click(button(t.dictation.cancel))
    expect(document.activeElement).toBe(field)
  })

  test('the stub is said to be a stub', async () => {
    answerTranscription = () => heard('Transcription factice', true)
    const { t, user } = await openChat()
    await user.click(button(t.dictation.start))
    await user.click(await screen.findByRole('button', { name: t.dictation.stop }))
    expect(await screen.findByText(t.dictation.stub)).toBeTruthy()
  })

  test('on the English screen the button says that French is expected', async () => {
    const { t } = await openChat('en')
    expect(t.dictation.start).toContain('French')
    expect(button(t.dictation.start)).toBeTruthy()
  })
})

// --- the microphone is always released --------------------------------------------------------------------

describe('the microphone', () => {
  test('is released after the recording', async () => {
    const { t, user } = await openChat()
    await user.click(button(t.dictation.start))
    await user.click(await screen.findByRole('button', { name: t.dictation.stop }))
    await waitFor(() => expect(transcriptions).toHaveLength(1))
    expect(streams[0].tracks[0].stopped).toBe(true)
  })

  test('is released at the click, even when the recorder never says it has stopped', async () => {
    FakeRecorder.silentStop = true
    await dictate(await openChat())
    expect(streams[0].tracks[0].stopped).toBe(true)
  })

  test('two quick clicks open one microphone only', async () => {
    const { t } = await openChat()
    const mic = button(t.dictation.start)
    act(() => {
      mic.click()
      mic.click()
    })
    await screen.findByRole('button', { name: t.dictation.stop })
    expect(microphone).toHaveBeenCalledTimes(1)
  })

  test('is released when the recorder fails or cannot be created', async () => {
    const { t, user } = await openChat()
    await user.click(button(t.dictation.start))
    await screen.findByRole('button', { name: t.dictation.stop })
    act(() => {
      FakeRecorder.made[0].onerror?.()
      FakeRecorder.made[0].stop()
    })
    expect(await screen.findByText(t.dictation.problems.failed)).toBeTruthy()
    FakeRecorder.broken = true
    await user.click(button(t.dictation.start))
    await waitFor(() => expect(streams).toHaveLength(2))
    expect(await screen.findByText(t.dictation.problems.failed)).toBeTruthy()
    expect(streams.map((stream) => stream.tracks[0].stopped)).toEqual([true, true])
    expect(transcriptions).toEqual([])
  })

  test('is released by « Annuler », and nothing is sent to the service', async () => {
    const { t, field, user } = await openChat()
    await user.click(button(t.dictation.start))
    await user.click(await screen.findByRole('button', { name: t.dictation.cancel }))
    expect(streams[0].tracks[0].stopped).toBe(true)
    expect(transcriptions).toEqual([])
    expect(field.value).toBe('')
    expect(button(t.dictation.start)).toHaveProperty('disabled', false)
  })

  test.each([['the panel is closed', false, false], ['the chat is locked', true, true]])(
    'is released when %s', async (_when, open, disabled) => {
      const { t, user, show } = await openChat()
      await user.click(button(t.dictation.start))
      await screen.findByRole('button', { name: t.dictation.stop })
      show(open, disabled)
      expect(streams[0].tracks[0].stopped).toBe(true)
      expect(transcriptions).toEqual([])
    })

  test('is released when the screen goes away', async () => {
    const { t, user, unmount } = await openChat()
    await user.click(button(t.dictation.start))
    await screen.findByRole('button', { name: t.dictation.stop })
    unmount()
    expect(streams[0].tracks[0].stopped).toBe(true)
  })

  test('is released when the permission comes after « Annuler »', async () => {
    let allow: (stream: FakeStream) => void = () => {}
    microphone.mockImplementation(() => new Promise((resolve) => {
      allow = resolve
    }))
    const { t, user } = await openChat()
    await user.click(button(t.dictation.start))
    expect(screen.getByText(t.dictation.asking)).toBeTruthy()
    await user.click(button(t.dictation.cancel))
    const late = new FakeStream()
    await act(async () => allow(late))
    expect(late.tracks[0].stopped).toBe(true)
    expect(FakeRecorder.made).toEqual([])
  })

  test('stops by itself before the limit of the API, and the text is still written', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const { t, field } = await openChat()
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    await user.click(button(t.dictation.start))
    await screen.findByRole('button', { name: t.dictation.stop })
    await act(async () => vi.advanceTimersByTime(30_000))
    expect(screen.getByText(/30 s/)).toBeTruthy()
    expect(transcriptions).toEqual([])
    await act(async () => vi.advanceTimersByTime(31_000))
    await waitFor(() => expect(field.value).toBe(HEARD))
    expect(streams[0].tracks[0].stopped).toBe(true)
  })

  test('a second recording counts from zero', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const { t } = await openChat()
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    await user.click(button(t.dictation.start))
    await screen.findByRole('button', { name: t.dictation.stop })
    await act(async () => vi.advanceTimersByTime(40_000))
    await user.click(button(t.dictation.cancel))
    await user.click(button(t.dictation.start))
    await screen.findByRole('button', { name: t.dictation.stop })
    expect(screen.getByText(new RegExp(`^${t.dictation.time(0, 59)}`))).toBeTruthy()
  })
})

// --- what can go wrong --------------------------------------------------------------------------------------

const denied = Object.assign(new Error('x'), { name: 'NotAllowedError' })
const absent = Object.assign(new Error('x'), { name: 'NotFoundError' })

describe('when dictation is not possible', () => {
  test.each<[string, Error, 'denied' | 'noMicrophone']>([['refused', denied, 'denied'], ['absent', absent, 'noMicrophone']])(
    'a %s microphone is explained and the typed chat still works', async (_case, error, problem) => {
      microphone.mockRejectedValue(error)
      const { t, field, user } = await openChat()
      await user.click(button(t.dictation.start))
      const alert = await screen.findByRole('alert')
      expect(within(alert).getByText(t.dictation.problems[problem])).toBeTruthy()
      await user.type(field, 'Quelle marge ?')
      await user.click(button(t.chat.send))
      expect(questions).toEqual(['Quelle marge ?'])
      await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())   // the old message goes away
    })

  test('a browser without recorder is explained', async () => {
    vi.stubGlobal('MediaRecorder', undefined)
    const { t, user } = await openChat()
    await user.click(button(t.dictation.start))
    expect(await screen.findByText(t.dictation.problems.unsupported)).toBeTruthy()
    expect(microphone).not.toHaveBeenCalled()
  })

  test.each<[string, () => Response, keyof typeof DICTIONARIES.fr.dictation.problems]>([
    ['no provider', () => refused(501, 'not_implemented'), 'notAvailable'],
    ['too many requests', () => refused(429, 'rate_limited'), 'rateLimited'],
    ['a provider error', () => refused(502, 'provider_error'), 'failed'],
    ['nothing heard', () => heard('  '), 'silent'],
  ])('%s: a message of the screen, never the one of the server, and the draft stays', async (_case, answer, problem) => {
    answerTranscription = answer
    const { t, field, user } = await openChat('en')
    await user.type(field, 'Bonjour')
    await user.click(button(t.dictation.start))
    await user.click(await screen.findByRole('button', { name: t.dictation.stop }))
    expect(await screen.findByText(t.dictation.problems[problem])).toBeTruthy()
    expect(screen.queryByText('Message du serveur')).toBeNull()
    expect(field.value).toBe('Bonjour')
  })

  test('an empty recording is not sent', async () => {
    FakeRecorder.sound = ''
    const { t, user } = await openChat()
    await user.click(button(t.dictation.start))
    await user.click(await screen.findByRole('button', { name: t.dictation.stop }))
    expect(await screen.findByText(t.dictation.problems.silent)).toBeTruthy()
    expect(transcriptions).toEqual([])
  })

  test('a text that comes back after « Annuler » is dropped', async () => {
    let answer: (response: Response) => void = () => {}
    answerTranscription = () => new Promise((resolve) => {
      answer = resolve
    })
    const { t, field, user } = await openChat()
    await user.click(button(t.dictation.start))
    await user.click(await screen.findByRole('button', { name: t.dictation.stop }))
    expect(await screen.findByText(t.dictation.transcribing)).toBeTruthy()
    await user.click(button(t.dictation.cancel))
    await act(async () => answer(heard(HEARD)))
    expect(field.value).toBe('')
  })

  test('the next try removes the old message', async () => {
    microphone.mockRejectedValueOnce(denied)
    const { t, user } = await openChat()
    await user.click(button(t.dictation.start))
    await screen.findByRole('alert')
    await user.click(button(t.dictation.start))
    await screen.findByRole('button', { name: t.dictation.stop })
    expect(screen.queryByRole('alert')).toBeNull()
  })
})
