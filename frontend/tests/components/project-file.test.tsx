// UX-06: the user keeps his analysis in a file and loads it again, and is warned one hour before Echo deletes it.
// `fetch` and the download of the browser are replaced: no API, no network, no file. Written before the implementation (D13).

import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import App from '../../src/App.tsx'
import { loadSaved } from '../../src/api.ts'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Dictionary, Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import type { ChatMessage, ResultV2, View } from '../../src/types.ts'
import { fixture, norm } from './helpers.tsx'

const MINUTE = 60_000
const HOUR = 60 * MINUTE
const EMPTY: View = { status: 'vide', elapsed_s: 0, document: null, progress: [], result: null, expires_at: null }
const PROJECT = '{"format": "echo-project", "version": 1}'
const OLDER = '{"format": "echo-analyse-enregistree", "version": 1}'

let view: View
let messages: ChatMessage[]
let exported: () => Response | Promise<Response>
let sent: { method: string; url: string; body: unknown }[]
let downloads: { name: string; content: Blob }[]
let blobs: Blob[]

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

beforeEach(() => {
  view = analysed(20 * HOUR)
  messages = []
  exported = () => new Response(PROJECT, { status: 200, headers: { 'Content-Type': 'application/json; charset=utf-8' } })
  sent = []
  downloads = []
  blobs = []
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const url = String(input)
    sent.push({ method: init?.method ?? 'GET', url, body: init?.body ?? null })
    if (url === '/api/privacy') return json({ retention_hours: 24, text_provider: null, voice_provider: { name: 'x', policy_url: 'https://x.test' } })
    if (url === '/api/project/export') return exported()
    if (url === '/api/analysis/chat' && init?.method === 'POST') return new Promise<Response>(() => {})   // still answering
    if (url.startsWith('/api/analysis/chat')) {
      return json({ available: true, reason: null, busy: false, document_readable: false, messages, max_chars: 1000 })
    }
    return json(view)
  })
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  // What this test browser does not have
  Object.assign(HTMLDialogElement.prototype, {
    showModal(this: HTMLDialogElement) { this.setAttribute('open', '') },
    close(this: HTMLDialogElement) { this.removeAttribute('open') },
  })
  Object.assign(URL, { createObjectURL: (blob: Blob) => `blob:echo/${blobs.push(blob) - 1}`, revokeObjectURL: () => {} })
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function click(this: HTMLAnchorElement) {
    downloads.push({ name: this.download, content: blobs[Number(this.href.split('/').pop())] })
  })
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

function analysed(expiresIn: number, result: Partial<ResultV2> = {}): View {
  return { ...EMPTY, status: 'terminee', document: { name: 'bilan.pdf' }, result: { ...fixture(), ...result },
    expires_at: new Date(Date.now() + expiresIn).toISOString() }
}

async function open(lang: Lang = 'fr') {
  window.localStorage.setItem('echo.lang', lang)
  const user = userEvent.setup({ advanceTimers: (ms) => vi.isFakeTimers() ? vi.advanceTimersByTime(ms) : undefined })
  const { container } = render(<LanguageProvider><App /></LanguageProvider>)
  const t = DICTIONARIES[lang]
  await screen.findByRole('navigation', { name: t.toolbar.label })
  return { t, user, container }
}

const toolbar = (t: Dictionary) => within(screen.getByRole('navigation', { name: t.toolbar.label }))
const calls = (method: string) => sent.filter((call) => call.method === method).map((call) => call.url)
const warning = (t: Dictionary) => screen.queryByRole('region', { name: t.expiry.label })
const findWarning = (t: Dictionary) => screen.findByRole('region', { name: t.expiry.label })

// --- 1. keeping the analysis ------------------------------------------------------------------------------

describe('« Enregistrer l’analyse »', () => {
  test.each<[Lang, string[]]>([
    ['fr', ['montants', 'constats', 'discussion', 'PDF', 'approuver', 'image', 'SIREN', 'mot de passe']],
    ['en', ['amounts', 'findings', 'conversation', 'PDF', 'approve', 'image', 'SIREN', 'password']],
  ])('in %s: says what is in the file, what is not, and that anyone can read it, before anything is asked', async (lang, words) => {
    const { t, user } = await open(lang)
    await user.click(await toolbar(t).findByRole('button', { name: t.toolbar.save }))
    const box = screen.getByRole('dialog', { name: t.project.title })
    for (const word of words) expect(norm(box.textContent)).toContain(word)
    expect(document.activeElement).toBe(within(box).getByRole('heading', { name: t.project.title }))   // read from the top
    expect(within(box).getByRole('list', { name: t.project.inside }).children.length).toBe(3)
    expect(within(box).getByRole('list', { name: t.project.outside }).children.length).toBe(3)
    expect(calls('GET')).not.toContain('/api/project/export')
    expect(downloads).toEqual([])
  })

  test('the file is given to the browser after a click, and the window says where to look for it', async () => {
    const { t, user } = await open()
    await user.click(await toolbar(t).findByRole('button', { name: t.toolbar.save }))
    const status = within(screen.getByRole('dialog')).getByRole('status')   // there before its words: a screen reader says them
    expect(status.textContent).toBe('')
    await user.dblClick(screen.getByRole('button', { name: t.project.download }))
    await waitFor(() => expect(status.textContent).not.toBe(''))
    expect(downloads.length).toBe(1)
    expect(downloads[0].name).toMatch(/^projet_echo_\d{4}-\d\d-\d\d_\d\dh\d\d\.json$/)   // two files are told apart
    expect(status.textContent).toBe(t.project.done(downloads[0].name))
    expect(await downloads[0].content.text()).toBe(PROJECT)
    await user.click(screen.getByRole('button', { name: t.project.close }))
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  test('a window closed before the file is ready gives nothing', async () => {
    let ready: (response: Response) => void = () => {}
    exported = () => new Promise((resolve) => { ready = resolve })
    const { t, user } = await open()
    await user.click(await toolbar(t).findByRole('button', { name: t.toolbar.save }))
    await user.click(screen.getByRole('button', { name: t.project.download }))
    const button = screen.getByRole<HTMLButtonElement>('button', { name: t.project.preparing })
    expect([button.disabled, button.getAttribute('aria-disabled'), document.activeElement === button]).toEqual([false, 'true', true])
    await user.click(button)   // asks for nothing more
    expect(calls('GET').filter((url) => url === '/api/project/export').length).toBe(1)
    await user.click(screen.getByRole('button', { name: t.project.close }))
    await act(async () => ready(new Response(PROJECT)))
    expect(downloads).toEqual([])
  })

  test.each([
    ['the reason of the server, in French', () => json({ error: { code: 'nothing_to_export', message: 'Cette analyse ne peut pas être exportée.' } }, 409),
      () => 'Cette analyse ne peut pas être exportée.', 'fr'],
    ['its own words when the server is stopped', () => { throw new TypeError('stopped') }, (t: Dictionary) => t.errors.apiDown, null],
  ])('a refusal is said in the window: %s', async (_case, answer, expected, language) => {
    exported = answer
    const { t, user } = await open('en')
    await user.click(await toolbar(t).findByRole('button', { name: t.toolbar.save }))
    await user.click(screen.getByRole('button', { name: t.project.download }))
    const problem = await within(screen.getByRole('dialog')).findByRole('alert')
    expect(problem.textContent).toBe(expected(t))
    expect(problem.getAttribute('lang')).toBe(language)
    expect(downloads).toEqual([])
    expect(screen.getByRole('button', { name: t.project.download }).getAttribute('aria-disabled')).toBe('false')   // to try again
  })

  test('an analysis that is not complete cannot be kept', async () => {
    view = analysed(20 * HOUR, { incomplete: true, can_save: false })
    const { t } = await open()
    await screen.findByText(t.results.partialTitle, { selector: '.notice__title' })
    expect(toolbar(t).queryByRole('button', { name: t.toolbar.save })).toBeNull()
  })

  test('it does not wait for an answer of the chat, and says that this answer is not in the file', async () => {
    const { t, user } = await open()
    await user.click(await toolbar(t).findByRole('button', { name: t.toolbar.save }))
    expect(norm(screen.getByRole('dialog').textContent)).not.toContain(norm(t.project.answering))
    await user.click(screen.getByRole('button', { name: t.project.close }))

    await user.click(screen.getByRole('button', { name: t.chat.open }))
    await user.type(await screen.findByRole('textbox', { name: t.chat.fieldLabel }), 'Et ma trésorerie ?')
    await user.click(screen.getByRole('button', { name: t.chat.send }))
    expect(toolbar(t).getByRole<HTMLButtonElement>('button', { name: t.toolbar.load }).disabled).toBe(true)   // Echo is answering
    await user.click(toolbar(t).getByRole('button', { name: t.toolbar.save }))
    expect(norm(screen.getByRole('dialog').textContent)).toContain(norm(t.project.answering))
    await user.click(screen.getByRole('button', { name: t.project.download }))
    await waitFor(() => expect(downloads.length).toBe(1))
  })

  test('the window goes away with the analysis, and the file already asked for is given', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    let ready: (response: Response) => void = () => {}
    exported = () => new Promise((resolve) => { ready = resolve })
    view = analysed(2 * HOUR)
    const { t, user } = await open()
    await user.click(await toolbar(t).findByRole('button', { name: t.toolbar.save }))
    await user.click(screen.getByRole('button', { name: t.project.download }))
    view = EMPTY
    await act(async () => { await vi.advanceTimersByTimeAsync(2 * HOUR + 61_000) })
    expect(screen.queryByRole('dialog')).toBeNull()
    await act(async () => ready(new Response(PROJECT)))
    await waitFor(() => expect(downloads.length).toBe(1))
  })
})

// --- 2. loading it again ----------------------------------------------------------------------------------

describe('« Charger une analyse »', () => {
  test.each([
    ['a project', PROJECT, '/api/project/import?contract=2'],
    ['a project whose keys are in another order', '{"version": 1, "format": "echo-project"}', '/api/project/import?contract=2'],
    ['an older saved analysis', OLDER, '/api/analysis/saved?contract=2'],
    ['another JSON file', '["echo-project"]', '/api/analysis/saved?contract=2'],
    ['a JSON file without content', 'null', '/api/analysis/saved?contract=2'],
  ])('%s goes to the address that reads it, as it is', async (_case, content, address) => {
    await loadSaved(new File([content], 'x.json', { type: 'application/json' }))
    expect(sent).toEqual([{ method: 'POST', url: address, body: content }])
  })

  test.each<[Lang, string]>([['fr', ''], ['en', '{"format": "echo-project", "version"']])(
    'in %s: a file that cannot be read is refused on the screen, with its words, and nothing changes', async (lang, content) => {
      const { t, user } = await open(lang)
      await screen.findByText(t.report.tab.report)
      await user.upload(document.querySelector<HTMLInputElement>('input[type="file"][accept*="json"]') as HTMLInputElement,
        new File([content], 'x.json', { type: 'application/json' }))
      expect((await screen.findByRole('alert')).textContent).toContain(t.errors.notSaved)
      expect(calls('POST')).toEqual([])
      expect(screen.getByText(t.report.tab.report)).toBeTruthy()
    })

  test('the button of the bar takes both, and shows the analysis', async () => {
    view = EMPTY
    const { t, user } = await open()
    view = analysed(20 * HOUR)
    await user.upload(document.querySelector<HTMLInputElement>('input[type="file"][accept*="json"]') as HTMLInputElement,
      new File([PROJECT], 'projet_echo.json', { type: 'application/json' }))
    expect(await screen.findByText(t.report.tab.report)).toBeTruthy()
    expect(calls('POST')).toEqual(['/api/project/import?contract=2'])
  })

  test.each<[Lang]>([['fr'], ['en']])('in %s: the messages of the file are told apart, Echo does not remember them', async (lang) => {
    messages = [
      { role: 'user', text: 'Question du fichier', restored: true },
      { role: 'assistant', text: 'Réponse du fichier', restored: true },
      { role: 'user', text: 'Nouvelle question' },
      { role: 'assistant', text: 'Nouvelle réponse' },
    ]
    const { t, container } = await open(lang)
    await screen.findByText('Réponse du fichier')
    expect(screen.getByText(t.chat.restored)).toBeTruthy()
    const marked = [...container.querySelectorAll('.chat__message')].map((item) => item.classList.contains('chat__message--restored'))
    expect(marked).toEqual([true, true, false, false])
    expect(within(container.querySelector('.chat__message--restored') as HTMLElement).getByText(t.chat.fromFile, { exact: false })).toBeTruthy()
  })

  test('nothing is said of a conversation of today', async () => {
    messages = [{ role: 'user', text: 'Nouvelle question' }, { role: 'assistant', text: 'Nouvelle réponse' }]
    const { t } = await open()
    await screen.findByText('Nouvelle réponse')
    expect(screen.queryByText(t.chat.restored)).toBeNull()
  })
})

// --- 3. one hour before the deletion ------------------------------------------------------------------------

describe('the warning before the deletion', () => {
  test('comes one hour before, counts the minutes, and goes away with the analysis', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    view = analysed(3 * HOUR)
    const { t } = await open()
    await screen.findByText(t.report.tab.report)
    await act(async () => { await vi.advanceTimersByTimeAsync(2 * HOUR - 5_000) })
    expect(warning(t)).toBeNull()
    await act(async () => { await vi.advanceTimersByTimeAsync(10_000) })
    expect(norm(warning(t)?.textContent)).toContain('60 minutes')
    await act(async () => { await vi.advanceTimersByTimeAsync(30 * MINUTE) })
    expect(norm(warning(t)?.textContent)).toContain('30 minutes')
    await act(async () => { await vi.advanceTimersByTimeAsync(29 * MINUTE + 30_000) })
    expect(norm(warning(t)?.textContent)).toContain(t.expiry.left(1))
    view = EMPTY
    await act(async () => { await vi.advanceTimersByTimeAsync(2 * MINUTE) })
    expect(warning(t)).toBeNull()
    expect(screen.getByText(t.privacy.expiredTitle, { selector: '.notice__title' })).toBeTruthy()
  })

  test.each<[Lang, string[]]>([
    ['fr', ['effacée à', 'copie du PDF', 'son texte', 'l’analyse', 'la discussion', 'Vos fichiers restent', 'votre PDF']],
    ['en', ['deleted at', 'copy of the PDF', 'its text', 'the analysis', 'the conversation', 'Your files stay', 'your PDF']],
  ])('in %s: says the hour, what is deleted and what is kept', async (lang, words) => {
    view = analysed(40 * MINUTE)
    const { t } = await open(lang)
    const said = norm((await findWarning(t)).textContent)
    for (const word of words) expect(said).toContain(word)
    const hour = new Date(view.expires_at as string).toLocaleTimeString(t.locale, { hour: '2-digit', minute: '2-digit' })
    expect(said).toContain(norm(hour))
  })

  test('downloads nothing by itself: its button opens the window', async () => {
    view = analysed(40 * MINUTE)
    const { t, user } = await open()
    const box = await findWarning(t)
    expect(downloads).toEqual([])
    await user.click(within(box).getByRole('button', { name: t.toolbar.save }))
    expect(screen.getByRole('dialog', { name: t.project.title })).toBeTruthy()
    expect(downloads).toEqual([])
  })

  test('with a delay under an hour, it is there with the analysis', async () => {
    view = analysed(3 * MINUTE)   // ECHO_RETENTION_HOURS=0.05
    const { t } = await open()
    expect(norm((await findWarning(t)).textContent)).toContain(t.expiry.left(3))
  })

  test('after a sleep of the computer, it comes within a minute', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    view = analysed(5 * HOUR)
    const { t } = await open()
    await screen.findByText(t.report.tab.report)
    vi.setSystemTime(Date.now() + 4 * HOUR + 30 * MINUTE)
    await act(async () => { await vi.advanceTimersByTimeAsync(61_000) })
    expect(norm(warning(t)?.textContent)).toContain('29 minutes')
  })

  test('is announced once to screen readers, not every minute', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    view = analysed(HOUR + 2 * MINUTE)
    const { t, container } = await open()
    await screen.findByText(t.report.tab.report)
    await act(async () => { await vi.advanceTimersByTimeAsync(3 * MINUTE) })
    const live = [...container.querySelectorAll('.visually-hidden[aria-live="polite"]')].at(-1) as HTMLElement   // the one of the page
    const announced = live.textContent
    expect(announced).toContain('effacée à')
    await act(async () => { await vi.advanceTimersByTimeAsync(10 * MINUTE) })
    expect(live.textContent).toBe(announced)
    expect(warning(t)?.closest('[aria-live], [role="status"], [role="alert"]')).toBeNull()
  })

  test('of a loaded analysis, Echo has no PDF to delete', async () => {
    view = analysed(40 * MINUTE, { saved: true })
    const { t } = await open()
    const said = norm((await findWarning(t)).textContent)
    expect(said).toContain(norm(t.expiry.deletedSaved))
    expect(said).not.toContain(norm(t.expiry.deleted))
  })

  test.each([
    ['its report can still be approved', {}, true],
    ['its report was approved', { report_available: true, pending_actions: [] }, true],
    ['it has none', { pending_actions: [] }, false],
  ])('an analysis that is not complete cannot be saved: %s', async (_case, result, report) => {
    view = analysed(40 * MINUTE, { incomplete: true, can_save: false, ...result })
    const { t } = await open()
    const box = await findWarning(t)
    expect(within(box).queryByRole('button', { name: t.toolbar.save })).toBeNull()
    expect(norm(box.textContent)).toContain(norm(t.expiry.partial))
    expect(norm(box.textContent).includes(norm(t.expiry.partialReport))).toBe(report)
  })

  test('« J’ai compris » closes it for this analysis only', async () => {
    view = analysed(40 * MINUTE)
    const { t, user } = await open()
    await user.click(within(await findWarning(t)).getByRole('button', { name: t.expiry.understood }))
    expect(warning(t)).toBeNull()
    expect(document.activeElement?.tagName).toBe('MAIN')
    view = analysed(30 * MINUTE)
    await user.upload(document.querySelector<HTMLInputElement>('input[type="file"][accept*="json"]') as HTMLInputElement,
      new File([PROJECT], 'projet_echo.json', { type: 'application/json' }))
    expect(await findWarning(t)).toBeTruthy()
  })

  test('another analysis never gets the minutes of the one before', async () => {
    view = analysed(30 * MINUTE)
    const { t, user } = await open()
    await findWarning(t)
    view = analysed(24 * HOUR)
    const seen: (string | null)[] = []
    const watch = new MutationObserver(() => seen.push(warning(t)?.textContent ?? null))
    watch.observe(document.body, { childList: true, subtree: true, characterData: true })
    await user.upload(document.querySelector<HTMLInputElement>('input[type="file"][accept*="json"]') as HTMLInputElement,
      new File([PROJECT], 'projet_echo.json', { type: 'application/json' }))
    await waitFor(() => expect(warning(t)).toBeNull())
    watch.disconnect()
    const hour = new Date(view.expires_at as string).toLocaleTimeString(t.locale, { hour: '2-digit', minute: '2-digit' })
    expect(seen.filter((text) => norm(text).includes(norm(hour)))).toEqual([])
  })

  test('nothing on the welcome screen, where no analysis is shown', async () => {
    view = analysed(40 * MINUTE)
    const { t, user } = await open()
    await findWarning(t)
    await user.click(screen.getByRole('button', { name: t.toolbar.home }))
    expect(warning(t)).toBeNull()
    expect(document.body.textContent).not.toContain('effacée à')   // not said to screen readers either
    await waitFor(() => expect(screen.getByRole('region', { name: t.privacy.title })).toBeTruthy())
  })
})
