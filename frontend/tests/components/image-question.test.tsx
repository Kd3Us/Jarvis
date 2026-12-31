// REV-02: a question about an image in the chat panel. The drawing of the browser and the API are replaced. What
// matters: the user always knows whether a question is about the image or about the analysis, the next questions are
// about the same image, and an image that cannot be opened never blocks the chat. Written before the screen (D13).

import { createEvent, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { Chat } from '../../src/components/Chat.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'

const READY = { available: true, reason: null, busy: false, document_readable: true, messages: [], max_chars: 1000 }
const fr = DICTIONARIES.fr
const PHOTO = new File(['x'], 'recu.jpg', { type: 'image/jpeg' })
const SEEN = 'Le total est de 42,50 €.'

interface Sent { url: string; body: Record<string, unknown> }

let sent: Sent[]
let drawn: { width: number; height: number; background: string }[]
let picture: () => Promise<{ width: number; height: number; close: () => void }>
let answerImage: () => Response | Promise<Response>
let busy: boolean[]

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const answered = (question: string, text: string, tools: string[]) => {
  const messages = [{ role: 'user', text: question }, { role: 'assistant', text, tools }]
  return json({ answer: messages[1], messages, llm_calls: 1, total_tokens: 10 })
}

beforeEach(() => {
  sent = []
  drawn = []
  busy = []
  picture = async () => ({ width: 4032, height: 3024, close: () => undefined })
  answerImage = () => answered(String(sent.at(-1)?.body.question), SEEN, ['image'])
  vi.stubGlobal('createImageBitmap', vi.fn(() => picture()))
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(function (this: HTMLCanvasElement) {
    const pen = {
      fillStyle: '',
      imageSmoothingQuality: 'low',
      fillRect: () => undefined,
      drawImage: () => drawn.push({ width: this.width, height: this.height, background: pen.fillStyle }),
    }
    return pen as unknown as CanvasRenderingContext2D
  } as unknown as HTMLCanvasElement['getContext'])
  vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockImplementation((type) => `data:${type};base64,SMALL`)
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const url = String(input)
    if (init?.method !== 'POST') return json(READY)
    sent.push({ url, body: init.body ? JSON.parse(String(init.body)) as Record<string, unknown> : {} })
    if (url.endsWith('/chat/image')) return answerImage()
    if (url.endsWith('/chat/reset')) return json({ messages: [] })
    return answered(String(sent.at(-1)?.body.question), 'Réponse.', [])
  })
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

async function openChat(lang: Lang = 'fr') {
  window.localStorage.setItem('echo.lang', lang)
  const user = userEvent.setup()
  const chat = (open: boolean) => (
    <LanguageProvider>
      <Chat disabled={false} onBusy={(now) => busy.push(now)} open={open} onOpenChange={() => undefined} />
    </LanguageProvider>
  )
  const { rerender } = render(chat(true))
  const field = await screen.findByRole('textbox')
  return { user, field, close: () => rerender(chat(false)) }
}

const fileInput = () => document.querySelector<HTMLInputElement>('input[type=file]')!
const questions = () => sent.filter((s) => !s.url.endsWith('/reset'))

async function attach(user: ReturnType<typeof userEvent.setup>, file: File = PHOTO) {
  await user.upload(fileInput(), file)
}

describe('a question about an image', () => {
  test('the image is made smaller, shown, and sent with the question', async () => {
    const { user, field } = await openChat()
    expect(screen.getByRole('button', { name: fr.image.attach })).toBeTruthy()
    await attach(user)
    expect(await screen.findByText(fr.image.attached('recu.jpg'))).toBeTruthy()
    expect(screen.getByText(fr.image.scope)).toBeTruthy()
    expect(screen.getByText(fr.image.note)).toBeTruthy()
    expect(field.getAttribute('placeholder')).toBe(fr.image.placeholder)
    const described = field.getAttribute('aria-describedby')!.split(' ').map((id) => document.getElementById(id)?.textContent)
    expect(described).toContain(fr.image.scope)   // also said to who does not see the image
    expect(drawn).toEqual([{ width: 2048, height: 1536, background: '#ffffff' }])

    await user.type(field, 'Quel est le total ?{Enter}')
    expect(await screen.findByText(SEEN)).toBeTruthy()
    expect(questions()).toEqual([{ url: '/api/analysis/chat/image',
      body: { question: 'Quel est le total ?', image: 'data:image/jpeg;base64,SMALL' } }])
    const thread = within(screen.getByRole('log'))
    expect(thread.getByText(new RegExp(fr.chat.toolLabel.image))).toBeTruthy()
    expect(busy).toEqual([true, false])   // the other buttons of the page wait, then come back
    await waitFor(() => expect(document.activeElement).toBe(field))
  })

  test('the panel says what it answers from: the analysis, or the image', async () => {
    const { user } = await openChat()
    expect(screen.getByText(fr.chat.subtitle)).toBeTruthy()
    await attach(user)
    expect(await screen.findByText(fr.image.subtitle)).toBeTruthy()
    expect(screen.queryByText(fr.chat.subtitle)).toBeNull()
  })

  test('an answer that comes while the panel is closed is announced on the button', async () => {
    let release: () => void = () => undefined
    answerImage = () => new Promise((resolve) => {
      release = () => resolve(answered('Quel est le total ?', SEEN, ['image']))
    })
    const { user, field, close } = await openChat()
    await attach(user)
    await screen.findByText(fr.image.attached('recu.jpg'))
    await user.type(field, 'Quel est le total ?{Enter}')
    await waitFor(() => expect(busy).toEqual([true]))
    close()
    release()
    expect(await screen.findByText(fr.chat.ready)).toBeTruthy()
  })

  test('the next question is about the same image, until it is removed', async () => {
    const { user, field } = await openChat()
    await attach(user)
    await screen.findByText(fr.image.attached('recu.jpg'))
    await user.type(field, 'Quel est le total ?{Enter}')
    await waitFor(() => expect((field as HTMLTextAreaElement).value).toBe(''))
    await user.type(field, 'Et la TVA ?{Enter}')
    await waitFor(() => expect(questions()).toHaveLength(2))
    expect(questions()[1].body.image).toBe('data:image/jpeg;base64,SMALL')

    await waitFor(() => expect(screen.getByRole<HTMLButtonElement>('button', { name: fr.image.remove }).disabled).toBe(false))
    await user.click(screen.getByRole('button', { name: fr.image.remove }))
    expect(screen.queryByText(fr.image.scope)).toBeNull()
    expect(document.activeElement).toBe(field)
    expect(field.getAttribute('placeholder')).toBe(fr.chat.placeholder)
    await user.type(field, 'Et mon chiffre d’affaires ?{Enter}')
    await waitFor(() => expect(questions()).toHaveLength(3))
    expect(questions()[2].url).toBe('/api/analysis/chat')
    expect(questions()[2].body.image).toBeUndefined()
  })

  test('« Nouvelle conversation » also removes the image', async () => {
    const { user, field } = await openChat()
    await attach(user)
    await screen.findByText(fr.image.attached('recu.jpg'))
    await user.type(field, 'Quel est le total ?{Enter}')
    await screen.findByText(SEEN)
    await waitFor(() => expect(screen.getByRole<HTMLButtonElement>('button', { name: fr.chat.reset }).disabled).toBe(false))
    await user.click(screen.getByRole('button', { name: fr.chat.reset }))
    await waitFor(() => expect(screen.queryByText(fr.image.scope)).toBeNull())
  })

  test('a question sent while the image is being prepared never goes to the analysis', async () => {
    let ready: () => void = () => undefined
    picture = () => new Promise((resolve) => {
      ready = () => resolve({ width: 10, height: 10, close: () => undefined })
    })
    const { user, field } = await openChat()
    await attach(user)
    expect(await screen.findByText(fr.image.preparing)).toBeTruthy()
    await user.type(field, 'Quel est le total ?{Enter}')
    expect(sent).toEqual([])
    expect((field as HTMLTextAreaElement).value).toBe('Quel est le total ?')
    ready()
    await screen.findByText(fr.image.attached('recu.jpg'))
    await user.type(field, '{Enter}')
    await waitFor(() => expect(questions().map((s) => s.url)).toEqual(['/api/analysis/chat/image']))
  })

  test('only the last file chosen counts', async () => {
    const waiting: (() => void)[] = []
    picture = () => new Promise((resolve) => {
      waiting.push(() => resolve({ width: 10, height: 10, close: () => undefined }))
    })
    const { user } = await openChat()
    await attach(user)
    await attach(user, new File(['y'], 'facture.png', { type: 'image/png' }))
    waiting[1]()
    await screen.findByText(fr.image.attached('facture.png'))
    waiting[0]()
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect(screen.queryByText(fr.image.attached('recu.jpg'))).toBeNull()
    expect(screen.getByText(fr.image.attached('facture.png'))).toBeTruthy()
  })
})

// UX-12: the clipboard as a browser gives it. True when the browser is left to paste the text itself
function paste(target: Element, files: File[], text = '') {
  const event = createEvent.paste(target, { clipboardData: { files, getData: (type: string) => (type === 'text/plain' ? text : '') } })
  fireEvent(target, event)
  return !event.defaultPrevented
}

describe('an image pasted with Ctrl+V', () => {
  const CAPTURE = new File(['x'], 'image.png', { type: 'image/png' })

  test('it is attached like the image of the button: smaller, shown, sent with the question', async () => {
    const { user, field } = await openChat()
    expect(paste(field, [CAPTURE])).toBe(false)
    expect(await screen.findByText(fr.image.attached('image.png'))).toBeTruthy()
    expect(screen.getByText(fr.image.scope)).toBeTruthy()
    expect(screen.getByText(fr.image.note)).toBeTruthy()
    expect(drawn).toEqual([{ width: 2048, height: 1536, background: '#ffffff' }])
    expect(sent).toEqual([])   // nothing leaves before the question
    await user.type(field, 'Quel est le total ?{Enter}')
    expect(await screen.findByText(SEEN)).toBeTruthy()
    expect(questions()).toEqual([{ url: '/api/analysis/chat/image',
      body: { question: 'Quel est le total ?', image: 'data:image/jpeg;base64,SMALL' } }])
  })

  test('it can be removed before the question is sent', async () => {
    const { user, field } = await openChat()
    paste(field, [CAPTURE])
    await user.click(await screen.findByRole('button', { name: fr.image.remove }))
    await user.type(field, 'Et ma trésorerie ?{Enter}')
    await waitFor(() => expect(questions().map((s) => s.url)).toEqual(['/api/analysis/chat']))
  })

  test('a text stays a text, even with its picture beside it, as a spreadsheet gives its cells', async () => {
    const { field } = await openChat()
    expect(paste(field, [], 'Quelle est ma marge ?')).toBe(true)
    expect(paste(field, [CAPTURE], 'Ventes\t7 200 000')).toBe(true)
    expect(createImageBitmap).not.toHaveBeenCalled()
  })

  test('the name of a copied file is not a text', async () => {
    const { field } = await openChat()
    expect(paste(field, [new File(['x'], 'facture.png', { type: 'image/png' })], 'facture.png')).toBe(false)
    expect(await screen.findByText(fr.image.attached('facture.png'))).toBeTruthy()
  })

  test('anywhere in the panel: the field then takes the keyboard', async () => {
    const { field } = await openChat()
    const title = screen.getByRole('heading', { name: fr.chat.title })
    ;(document.activeElement as HTMLElement).blur()
    paste(title, [CAPTURE])
    await screen.findByText(fr.image.attached('image.png'))
    expect(document.activeElement).toBe(field)
  })

  test('a file that is not an image is left to the browser', async () => {
    const { field } = await openChat()
    expect(paste(field, [new File(['%PDF'], 'bilan.pdf', { type: 'application/pdf' })])).toBe(true)
    expect(createImageBitmap).not.toHaveBeenCalled()
  })

  test('not while an answer is on its way, like the button', async () => {
    answerImage = () => new Promise(() => undefined)
    const { user, field } = await openChat()
    paste(field, [CAPTURE])
    await screen.findByText(fr.image.attached('image.png'))
    await user.type(field, 'Quel est le total ?{Enter}')
    await waitFor(() => expect(busy).toEqual([true]))
    paste(screen.getByRole('heading', { name: fr.chat.title }), [new File(['y'], 'autre.png', { type: 'image/png' })])
    expect(screen.queryByText(fr.image.preparing)).toBeNull()
    expect(screen.getByText(fr.image.attached('image.png'))).toBeTruthy()
  })

  test('the button says that it is possible', async () => {
    await openChat()
    expect(screen.getByRole('button', { name: fr.image.attach }).title).toBe(fr.image.attachHint)
    expect(fr.image.attachHint).toContain('Ctrl+V')
    expect(DICTIONARIES.en.image.attachHint).toContain('Ctrl+V')
  })
})

describe('an image that cannot be used', () => {
  test('a file the browser cannot open is explained, and the chat still works', async () => {
    picture = () => Promise.reject(new Error('The source image could not be decoded.'))
    const { user, field } = await openChat()
    await attach(user)
    expect((await screen.findByRole('alert')).textContent).toBe(fr.image.problems.unreadable)
    expect(screen.queryByText(fr.image.scope)).toBeNull()
    await user.type(field, 'Quelle est ma trésorerie ?{Enter}')
    expect(await screen.findByText('Réponse.')).toBeTruthy()
  })

  test('the same with a pasted image', async () => {
    picture = () => Promise.reject(new Error('The source image could not be decoded.'))
    const { field } = await openChat()
    paste(field, [new File(['x'], 'image.bmp', { type: 'image/bmp' })])
    expect((await screen.findByRole('alert')).textContent).toBe(fr.image.problems.unreadable)
  })

  test('a file over 30 MB is refused before it is opened', async () => {
    const heavy = new File(['x'], 'scan.png', { type: 'image/png' })
    Object.defineProperty(heavy, 'size', { value: 30 * 1024 * 1024 + 1 })
    const { user } = await openChat()
    await attach(user, heavy)
    expect((await screen.findByRole('alert')).textContent).toBe(fr.image.problems.too_heavy)
    expect(createImageBitmap).not.toHaveBeenCalled()
  })

  test('an image refused by the model has a clear message; the question and the image stay', async () => {
    answerImage = () => json({ error: { code: 'image_refused', message: 'Message du serveur' } }, 502)
    const { user, field } = await openChat()
    await attach(user)
    await screen.findByText(fr.image.attached('recu.jpg'))
    await user.type(field, 'Quel est le total ?{Enter}')
    expect((await screen.findByRole('alert')).textContent).toContain(fr.image.refused)
    expect((field as HTMLTextAreaElement).value).toBe('Quel est le total ?')
    expect(screen.getByText(fr.image.scope)).toBeTruthy()

    // Another image: the error was about the first one
    await attach(user, new File(['y'], 'facture.png', { type: 'image/png' }))
    await screen.findByText(fr.image.attached('facture.png'))
    expect(screen.queryByRole('alert')).toBeNull()
  })

  test('after too many requests, the wait is shown and stays with another image', async () => {
    answerImage = () => json({ error: { code: 'rate_limited', message: 'Message du serveur' } }, 429)
    const { user, field } = await openChat()
    await attach(user)
    await screen.findByText(fr.image.attached('recu.jpg'))
    await user.type(field, 'Quel est le total ?{Enter}')
    await screen.findByText(fr.errors.chatRateTitle)
    expect(screen.getByRole('button', { name: /60 s/ })).toBeTruthy()
    await attach(user, new File(['y'], 'facture.png', { type: 'image/png' }))
    await screen.findByText(fr.image.attached('facture.png'))
    expect(screen.getByText(fr.errors.chatRateTitle)).toBeTruthy()
  })
})

test('the same in English', async () => {
  const en = DICTIONARIES.en
  const { user } = await openChat('en')
  await attach(user)
  expect(await screen.findByText(en.image.attached('recu.jpg'))).toBeTruthy()
  expect(screen.getByText(en.image.scope)).toBeTruthy()
  expect(screen.getByRole('button', { name: en.image.remove })).toBeTruthy()
})
