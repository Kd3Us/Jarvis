// UX-04: from a figure to the page of the PDF it comes from. The source of an amount of the balance sheet opens the
// PDF at its page, in a window over the report; the server highlights the line in a copy. Without the PDF (24 h, loaded
// analysis) the source stays a plain text, or the window says what to do. Written before the implementation (D13).

import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { Findings } from '../../src/components/Findings.tsx'
import { PageViewer } from '../../src/components/PageViewer.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import { toReport } from '../../src/report/model.ts'
import type { ResultV2 } from '../../src/types.ts'
import { card, fixture, norm, open, withFinding } from './helpers.tsx'

const t = DICTIONARIES.fr
const VIEW = 'page=1&navpanes=0&view=FitH,111&pagemode=none&zoom=page-width,0,731'
const RECEIVABLES = 'Les créances clients représentent 79 jours'

let asked: { url: string; headers: Record<string, string>; body: unknown }[]
let reply: () => Response | Promise<Response>
let blobs: Blob[]
let revoked: string[]

const pdf = (highlight = 'value', type = 'application/pdf') =>
  new Response('%PDF-1.4', { status: 200, headers: { 'Content-Type': type, 'X-Echo-Highlight': highlight, 'X-Echo-View': VIEW } })
const refusal = (status: number, code: string, message: string) =>
  new Response(JSON.stringify({ error: { code, message } }), { status, headers: { 'Content-Type': 'application/json' } })

beforeEach(() => {
  asked = []
  blobs = []
  revoked = []
  reply = () => pdf()
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    asked.push({ url: String(input), headers: init?.headers as Record<string, string>, body: JSON.parse(String(init?.body)) })
    return reply()
  })
  // What this test browser does not have
  Object.assign(HTMLDialogElement.prototype, {
    showModal(this: HTMLDialogElement) { this.setAttribute('open', '') },
    close(this: HTMLDialogElement) { this.removeAttribute('open') },
  })
  Object.assign(URL, {
    createObjectURL: (blob: Blob) => `blob:echo/${blobs.push(blob)}`,
    revokeObjectURL: (url: string) => { revoked.push(url) },
  })
  Object.defineProperty(navigator, 'pdfViewerEnabled', { value: true, configurable: true })
})

afterEach(() => vi.restoreAllMocks())

async function show(available = true, lang: Lang = 'fr', result: ResultV2 = fixture()) {
  window.localStorage.setItem('echo.lang', lang)
  const outcome = toReport(result)
  if (!outcome.ok) throw new Error(outcome.code)
  const user = userEvent.setup()
  const { container } = render(
    <LanguageProvider>
      <PageViewer available={available}>
        <Findings kind="bad" findings={outcome.report.findings.bad} />
      </PageViewer>
    </LanguageProvider>,
  )
  const panel = await open(user, card(container, RECEIVABLES))
  return { user, panel }
}

const links = (panel: HTMLElement) => within(panel).queryAllByRole('button').filter((b) => b.classList.contains('source-link'))
const table = (panel: HTMLElement) => within(panel).getByRole('table')

describe('the source of an amount', () => {
  test('opens the page: document, page, label and amount are sent, nothing else', async () => {
    const { user, panel } = await show()
    const [first] = links(table(panel))
    expect(norm(first.textContent)).toBe(`${t.viewer.open} bilan.pdf, p. 1 — Créances clients`)
    await user.click(first)
    expect(asked).toEqual([{
      url: '/api/analysis/document',
      headers: expect.objectContaining({ 'X-Echo': '1', 'Content-Type': 'application/json' }),
      body: { document: 'bilan.pdf', page: 1, label: 'Créances clients', value: 1083000 },
    }])
  })

  test('in the list of the sources too, without an amount', async () => {
    const { user, panel } = await show()
    const list = within(panel).getByRole('list', { name: t.detail.sources })
    expect(links(list).length).toBeGreaterThan(0)
    await user.click(links(list)[0])
    expect(asked[0].body).toEqual({ document: 'bilan.pdf', page: 1, label: 'Créances clients' })
  })

  test('without the PDF: the same text, and nothing to click', async () => {
    const { panel } = await show(false)
    expect(links(panel)).toEqual([])
    expect(norm(table(panel).textContent)).toContain('bilan.pdf, p. 1 — Créances clients')
    expect(norm(panel.textContent)).not.toContain(t.viewer.open)
  })

  test('only the balance sheet has pages: an internal file stays a text', async () => {
    const source = { type: 'internal' as const, document: 'crm_clients.csv', locator: 'client_id CL-001', fictitious: true }
    const { panel } = await show(true, 'fr', withFinding('F5', { inputs: [
      { field: 'internal.crm_clients.part_ca_n_pct', period: 'n', value: 38, source }], sources: [source] }))
    expect(links(panel)).toEqual([])
    expect(norm(panel.textContent)).toContain('crm_clients.csv')
  })
})

async function openFirst(lang: Lang = 'fr') {
  const { user, panel } = await show(true, lang)
  const link = links(table(panel))[0]
  await user.click(link)
  return { user, link, dialog: await screen.findByRole('dialog') }
}

describe('the window', () => {
  test('the PDF at the cited line, in the viewer of the browser', async () => {
    const { dialog } = await openFirst()
    expect(within(dialog).getByRole('heading', { name: 'bilan.pdf, page 1' })).toBeTruthy()
    const frame = await waitFor(() => {
      const found = dialog.querySelector('iframe')
      if (!found) throw new Error('pas de cadre')
      return found
    })
    expect(frame.getAttribute('src')).toBe(`blob:echo/1#${VIEW}`)
    expect(frame.title).toBe('bilan.pdf, page 1')
    expect(norm(dialog.textContent)).toContain(norm(t.viewer.highlighted.value('Créances clients')))
    expect(norm(dialog.textContent)).toContain(norm(t.viewer.copy))
    const tab = within(dialog).getByRole('link', { name: t.viewer.newTab })
    expect([tab.getAttribute('href'), tab.getAttribute('target'), tab.getAttribute('rel')]).toEqual([frame.getAttribute('src'), '_blank', 'noopener'])
  })

  test('the line without the amount, then no line at all: what to look for is said', async () => {
    reply = () => pdf('line')
    const first = await openFirst()
    await waitFor(() => expect(norm(first.dialog.textContent)).toContain(norm(t.viewer.highlighted.line('Créances clients'))))
    await first.user.click(within(first.dialog).getByRole('button', { name: t.viewer.close }))
    reply = () => pdf('none')
    await first.user.click(first.link)
    const dialog = await screen.findByRole('dialog')
    await waitFor(() => expect(norm(dialog.textContent)).toContain(norm(t.viewer.highlighted.none('Créances clients'))))
    expect(norm(dialog.textContent)).not.toContain(norm(t.viewer.copy))      // nothing was added to the PDF
    expect(dialog.querySelector('iframe')).not.toBeNull()
  })

  test('closing it frees the PDF', async () => {
    const { user, dialog } = await openFirst()
    await waitFor(() => expect(dialog.querySelector('iframe')).not.toBeNull())
    await user.click(within(dialog).getByRole('button', { name: t.viewer.close }))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(revoked).toEqual(['blob:echo/1'])
  })

  test('the Escape key and a click outside close it', async () => {
    const { user, link, dialog } = await openFirst()
    dialog.dispatchEvent(new Event('cancel', { cancelable: true }))      // what the browser sends for Escape
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    await user.click(link)
    const again = await screen.findByRole('dialog')
    await user.click(within(again).getByRole('heading'))      // inside the window: it stays
    expect(screen.queryByRole('dialog')).toBe(again)
    await user.click(again)      // the dialog itself: its veil, not its content
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  test('a double click on a source opens the page, its second click does not close it', async () => {
    const { user, dialog } = await openFirst()
    fireEvent.click(dialog, { detail: 2 })      // the window has just opened under the pointer
    expect(screen.queryByRole('dialog')).toBe(dialog)
    await user.click(dialog)
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  test('whatever the server sends is read as a PDF, never as a page of the screen', async () => {
    reply = () => pdf('value', 'text/html')
    await openFirst()
    await waitFor(() => expect(blobs).toHaveLength(1))
    expect(blobs[0].type).toBe('application/pdf')
  })

  test('a browser without a PDF viewer (many phones): a link instead of an empty frame', async () => {
    Object.defineProperty(navigator, 'pdfViewerEnabled', { value: false, configurable: true })
    const { dialog } = await openFirst()
    const link = await within(dialog).findByRole('link', { name: t.viewer.openPdf })
    expect(link.getAttribute('href')).toBe(`blob:echo/1#${VIEW}`)
    expect(dialog.querySelector('iframe')).toBeNull()
    expect(norm(dialog.textContent)).toContain(norm(t.viewer.noViewer))
  })
})

describe('when the PDF cannot be shown', () => {
  test('Echo no longer has it: where to look in one’s own file', async () => {
    reply = () => refusal(409, 'document_unavailable', 'texte du serveur')
    const { dialog } = await openFirst()
    expect(norm((await within(dialog).findByRole('alert')).textContent)).toBe(norm(t.viewer.unavailable(1, 'Créances clients')))
    expect(dialog.querySelector('iframe')).toBeNull()
    expect(blobs).toEqual([])
  })

  test('the API does not answer; any other refusal gives its own reason, in French', async () => {
    reply = () => { throw new TypeError('Failed to fetch') }
    const first = await openFirst('en')
    expect((await within(first.dialog).findByRole('alert')).textContent).toBe(DICTIONARIES.en.errors.apiDown)
    await first.user.click(within(first.dialog).getByRole('button', { name: DICTIONARIES.en.viewer.close }))
    reply = () => refusal(409, 'analysis_running', 'Une analyse est en cours.')
    await first.user.click(first.link)
    const text = await within(await screen.findByRole('dialog')).findByText('Une analyse est en cours.')
    expect(text.getAttribute('lang')).toBe('fr')
  })
})

test('in English', async () => {
  const { dialog } = await openFirst('en')
  const en = DICTIONARIES.en.viewer
  await waitFor(() => expect(norm(dialog.textContent)).toContain(norm(en.highlighted.value('Créances clients'))))
  expect(within(dialog).getByRole('button', { name: en.close })).toBeTruthy()
  expect(norm(dialog.textContent)).not.toMatch(/surlign|Fermer|copie/)
})
