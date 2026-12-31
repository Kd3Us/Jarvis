// UX-11: the report the director prints, or saves as a PDF, to show it to his bank. It is made by the print function of
// the browser: nothing is sent, nothing is created before the approval, and the state of the approval is on every page.
// Written before the implementation (D13).

import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { LanguageToggle } from '../../src/components/LanguageToggle.tsx'
import { Results } from '../../src/components/Results.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import { toReport } from '../../src/report/model.ts'
import type { AnyResult, ResultV2 } from '../../src/types.ts'
import { activeContent, fixture, norm, v1Finding, v1Result } from './helpers.tsx'

type PendingStatusV2 = ResultV2['pending_actions'][number]['status']
type FindingOf = ResultV2['findings'][number]

const t = DICTIONARIES.fr
let print: ReturnType<typeof vi.spyOn>
let sent: ReturnType<typeof vi.spyOn>

beforeEach(() => {
  window.print = () => {}   // absent from jsdom
  print = vi.spyOn(window, 'print')
  sent = vi.spyOn(globalThis, 'fetch').mockRejectedValue(new Error('nothing may be sent'))
})

function withDecision(status: PendingStatusV2 | null): ResultV2 {
  const result = fixture()
  result.pending_actions = status === null ? [] : [{ ...result.pending_actions[0], status }]
  result.report_available = status === 'approved'
  return result
}

function ui(result: AnyResult) {
  const outcome = toReport(result)
  if (!outcome.ok) throw new Error(outcome.code)
  return (
    <LanguageProvider>
      <LanguageToggle />
      <Results report={outcome.report} result={result} tab="report" onTab={() => {}} />
    </LanguageProvider>
  )
}

function show(result: AnyResult, lang: Lang = 'fr') {
  window.localStorage.setItem('echo.lang', lang)
  return render(ui(result))
}

const button = (lang: Lang = 'fr') => screen.getByRole<HTMLButtonElement>('button', { name: DICTIONARIES[lang].bank.print })
// Only shown when the page is printed: hidden from the screen and from screen readers
const printed = () => document.querySelector<HTMLElement>('.bank-report') as HTMLElement
const running = () => norm(printed().querySelector('thead')?.textContent)
const rowsOf = () => [...printed().querySelectorAll('.bank-report__figures tbody tr')].map((row) => norm(row.textContent))
const named = (result: ResultV2, indicator: string) =>
  result.findings.find((finding) => finding.indicator_id === indicator) as FindingOf

describe('the button', () => {
  test('approved: it opens the print window of the browser, and nothing is sent', async () => {
    show(withDecision('approved'))
    await userEvent.setup().click(button())
    expect(print).toHaveBeenCalledTimes(1)
    expect(sent).not.toHaveBeenCalled()
    expect(norm(document.body.textContent)).toContain(norm(t.bank.printHelp))
  })

  test.each<[PendingStatusV2 | null, string]>([['pending', t.bank.why.waiting], ['rejected', t.bank.why.rejected],
    [null, t.bank.why.none]])('%s: no export without an approval, and the reason is written', async (status, why) => {
    show(withDecision(status))
    expect(button().disabled).toBe(true)
    expect(document.getElementById(button().getAttribute('aria-describedby') ?? '')?.textContent).toBe(why)
    await userEvent.setup().click(button())
    expect(print).not.toHaveBeenCalled()
  })

  test('the last answer counts: asked again after a refusal, it waits', () => {
    const result = withDecision('rejected')
    result.pending_actions.push({ ...result.pending_actions[0], status: 'pending' })
    show(result)
    expect(running()).toContain(t.bank.status.waiting)
    expect(button().disabled).toBe(true)
  })

  test('a request for another tool is not the request of the report', () => {
    const result = withDecision('pending')
    result.pending_actions[0].tool = 'envoyer_courriel'
    show(result)
    expect(running()).toContain(t.bank.status.none)
    expect(button().disabled).toBe(true)
  })

  test('an analysis that failed has no report, printed or not', () => {
    const failed = withDecision('approved')
    failed.error = { code: 'timeout', message: 'x' }
    show(failed)
    expect(screen.queryByRole('button', { name: t.bank.print })).toBeNull()
    expect(printed()).toBeNull()
  })
})

describe('the pages', () => {
  // The menu of the browser can print at any moment
  test.each<[PendingStatusV2 | null, string]>([['approved', t.bank.status.approved], ['pending', t.bank.status.waiting],
    ['rejected', t.bank.status.rejected], [null, t.bank.status.none]])(
    '%s: the state of the approval is at the top of every page', (status, words) => {
      show(withDecision(status))
      expect(running()).toContain(norm(words))
      expect(running()).toContain('bilan.pdf')
    })

  test.each<PendingStatusV2 | null>(['pending', 'rejected', null])(
    '%s: nothing of the analysis is printed without the approval, and the paper says why it is empty', (status) => {
      const result = withDecision(status)
      show(result)
      const text = norm(printed().textContent)
      expect(text).toContain(norm(t.bank.empty))
      expect(printed().querySelectorAll('h2, li, .bank-report__figures')).toHaveLength(0)
      for (const finding of result.findings) expect(text).not.toContain(norm(finding.text))
    })

  test('a partial analysis says so at the top of every page', () => {
    show({ ...withDecision('approved'), incomplete: true })
    expect(running()).toContain(norm(t.results.partialTitle))
  })

  // DAT-13: the findings on the invented internal data are not printed, so the paper does not say that it holds some
  test.each<[string, (result: ResultV2) => void]>([
    ['the internal findings of the demo', () => {}],
    ['an agent on demo data, without any finding of its own', (r) => { r.findings = r.findings.filter((f) => !f.fictitious) }],
    ['a fictitious finding, no agent named', (r) => { r.fictitious_agents = [] }],
  ])('nothing invented is printed, and nothing says that there is: %s', (_name, change) => {
    const result = withDecision('approved')
    change(result)
    const sentence = result.limits.find((limit) => limit.code === 'fictitious_data')?.text
    expect(sentence).toMatch(/^Données fictives : /)
    show(result)
    expect(running()).not.toContain(norm(t.bank.fictitious))
    expect(norm(printed().textContent)).not.toContain(norm(sentence))
    expect(norm(document.querySelector('.limits')?.textContent)).toContain(norm(sentence))   // the screen shows them
  })

  test('a document that says itself that its company is invented: announced at the top of every page', () => {
    const result = withDecision('approved')
    result.findings = result.findings.filter((finding) => !finding.fictitious)
    result.fictitious_agents = []
    result.limits = [{ code: 'fictitious_document', text: 'Document fictif.' }]
    show(result)
    expect(running()).toContain(norm(t.bank.fictitious))
    expect(norm(printed().textContent)).toContain('Document fictif.')
  })

  test('nothing fictitious at all: no mention, and the paper does not say that some findings are left out', () => {
    const real = withDecision('approved')
    real.findings = real.findings.filter((finding) => !finding.fictitious)
    real.fictitious_agents = []
    show(real)
    expect(running()).not.toContain(norm(t.bank.fictitious))
    expect(norm(printed().textContent)).not.toContain(norm(t.bank.leftOut))
  })

  test('the key figures, each with its page in the balance sheet', () => {
    show(withDecision('approved'))
    const rows = rowsOf()
    expect(rows[0]).toContain(norm(t.indicators['growth.revenue_yoy_pct'].label))
    expect(rows[0]).toContain('19,05 %')
    expect(rows[0]).toContain('bilan.pdf, p. 2')
    expect(rows).toHaveLength(3)   // sales, net margin, receivables
    expect(rows[2]).toContain('bilan.pdf, p. 1, p. 2')
  })

  test('a figure of the year before is never in the column of the last year, and an indicator has one line', () => {
    const result = withDecision('approved')
    const net = named(result, 'profitability.net_margin_pct')
    result.findings.unshift({ ...net, id: 'F90', value: { number: 77.77, unit: 'percent' },
      inputs: net.inputs.map((input) => ({ ...input, period: 'n_minus_1' })) } as FindingOf)
    result.findings.push({ ...net, id: 'F91', text: 'La marge nette reste faible.' })
    show(result)
    expect(rowsOf().join()).not.toContain('77,77')
    expect(rowsOf().filter((row) => row.includes(norm(t.indicators['profitability.net_margin_pct'].label)))).toHaveLength(1)
  })

  test('the internal data of the company are not shown to the bank', () => {
    show(withDecision('approved'))
    const internal = fixture().findings.filter((finding) => finding.fictitious)
    expect(internal.length).toBeGreaterThan(0)
    for (const finding of internal) expect(norm(printed().textContent)).not.toContain(norm(finding.text))
    expect(norm(printed().textContent)).toContain(norm(t.bank.leftOut))
  })

  test('nor as a figure or a comparison with the sector, whoever recorded them', () => {
    const result = withDecision('approved')
    const net = named(result, 'profitability.net_margin_pct')
    const sector = result.findings.find((finding) => finding.agent === 'benchmark') as FindingOf
    result.findings.push(
      { ...net, id: 'F92', indicator_id: 'liquidity.quick_ratio', value: { number: 88.88, unit: 'ratio' }, fictitious: true },
      { ...sector, id: 'F93', text: 'Comparaison inventée.', fictitious: true })
    show(result)
    expect(norm(printed().textContent)).not.toContain('88,88')
    expect(norm(printed().textContent)).not.toContain('Comparaison inventée')
  })

  test('the summary, the comparison with the sector and the limits', () => {
    const result = withDecision('approved')
    show(result)
    const text = norm(printed().textContent)
    expect(text).toContain(norm(result.answer.split('\n').find((line) => line.trim() && !line.startsWith('#'))))
    expect(text).toContain(norm(result.findings.find((finding) => finding.agent === 'benchmark')?.text))
    const limits = result.limits.filter((limit) => limit.code !== 'fictitious_data')   // DAT-13, above
    expect(limits).toHaveLength(2)
    for (const limit of limits) expect(text).toContain(norm(limit.text))
    expect(text).toContain(norm(t.bank.methodFigures))
    expect(text).toContain(norm(t.bank.method))
  })

  test('the document, the saved file, and the source of the comparison with the sector', () => {
    const result = { ...withDecision('approved'), saved: true, saved_notice: 'Analyse enregistrée le 27/12/2026 22:30.' }
    show(result)
    const text = norm(printed().textContent)
    expect(text).toContain(norm(t.bank.document(`bilan.pdf (${t.results.pages(result.documents[0].pages)})`)))
    expect(text).toContain('Analyse enregistrée le 27/12/2026')
    expect(norm(printed().querySelector('small')?.textContent)).toContain('data.economie.gouv.fr')
  })

  test('it sits directly in <body>: the styles for paper hide everything else there', () => {
    show(withDecision('approved'))
    expect(printed().parentElement).toBe(document.body)
  })

  test('paper has no button, no link and nothing to open', () => {
    show(withDecision('approved'))
    expect(printed().querySelectorAll('button, a, details, input')).toHaveLength(0)
  })

  test('a text of the analysis is printed as text, never as HTML', () => {
    const result = withDecision('approved')
    result.answer = '## Ce qui va bien\n<img src=x onerror=alert(1)> [lien](https://exemple.invalid)'
    show(result)
    expect(printed().textContent).toContain('<img src=x onerror=alert(1)> [lien](https://exemple.invalid)')
    expect(activeContent(printed())).toEqual([])
  })

  test('the date is the one of the day of the print, not of the day the page was opened', () => {
    vi.useFakeTimers({ now: new Date(2027, 0, 11, 9, 0) })
    show(withDecision('approved'))
    vi.setSystemTime(new Date(2027, 0, 12, 10, 30))
    vi.spyOn(console, 'error').mockImplementation(() => {})   // React asks for act(): the browser has none
    window.dispatchEvent(new Event('beforeprint'))              // the browser lays the page out just after this event
    expect(norm(printed().textContent)).toContain('12/01/2027')
    act(() => { window.dispatchEvent(new Event('afterprint')) })
    vi.useRealTimers()
  })

  test('the PDF gets a name of its own, then the page takes its title back', () => {
    document.title = 'Echo, analyse de bilan'
    show(withDecision('approved'))
    fireEvent(window, new Event('beforeprint'))
    expect(document.title).toMatch(/^Rapport Echo - bilan - \d{4}-\d{2}-\d{2}$/)
    fireEvent(window, new Event('afterprint'))
    expect(document.title).toBe('Echo, analyse de bilan')
  })

  test('the name follows the document and the language, never those of the report before', async () => {
    const titleOfPdf = () => {
      fireEvent(window, new Event('beforeprint'))
      const title = document.title
      fireEvent(window, new Event('afterprint'))
      return title
    }
    const about = (name: string) => ui({ ...withDecision('approved'), documents: [{ name, pages: 2 }] })
    const { rerender } = render(about('Bilan_Dupont.pdf'))
    expect(titleOfPdf()).toContain('Bilan_Dupont')
    rerender(about('Bilan: Martin / 2025.PDF'))
    expect(titleOfPdf()).toMatch(/^Rapport Echo - Bilan Martin 2025 - /)   // no character that a file name refuses
    await userEvent.setup().click(screen.getByRole('button', { name: /english/i }))
    expect(titleOfPdf()).toMatch(/^Echo report - Bilan Martin 2025 - /)
  })

  test('the window opened twice, then the report leaves the page: the title comes back', () => {
    document.title = 'Echo, analyse de bilan'
    const { unmount } = show(withDecision('approved'))
    fireEvent(window, new Event('beforeprint'))
    fireEvent(window, new Event('beforeprint'))
    unmount()
    expect(document.title).toBe('Echo, analyse de bilan')
  })

  test('a v1 result can be printed too', () => {
    const old = v1Result([{ type: 'bon', title: '', findings: [v1Finding('Le CA progresse.', { chiffre: '19,05 %' })] }])
    show({ ...old, report_available: true })
    expect(button().disabled).toBe(false)
    expect(norm(printed().textContent)).toContain('Le CA progresse.')
    // No indicator is named: no table, and no sentence about figures computed by a program
    expect(printed().querySelector('.bank-report__figures')).toBeNull()
    expect(norm(printed().textContent)).not.toContain(norm(t.bank.methodFigures))
  })

  test('a v1 result has the same limits on paper: all but the one on the internal findings', () => {
    const old = v1Result([])
    const sentence = "Données fictives : les constats des agents interne viennent de données de démonstration."
    old.answer += `\n\n## Limites\n\nCode NAF non officiel.\n\n${sentence}`
    old.fictitious_agents = ['interne']
    show({ ...old, report_available: true })
    expect(norm(printed().textContent)).toContain('Code NAF non officiel.')
    expect(norm(printed().textContent)).not.toContain('Données fictives')
    expect(running()).not.toContain(norm(t.bank.fictitious))
  })

  test('nor does a v1 result forget that the document says that its company is invented', () => {
    const old = v1Result([])
    old.answer += "\n\n## Limites\n\nDocument déclaré fictif : aucune donnée Sirene n'a été rattachée à cette analyse."
    show({ ...old, report_available: true })
    expect(running()).toContain(norm(t.bank.fictitious))
  })

  test('the limits disappear from the paper when there was only that one', () => {
    const result = withDecision('approved')
    result.limits = result.limits.filter((limit) => limit.code === 'fictitious_data')
    show(result)
    expect([...printed().querySelectorAll('h2')].map((title) => title.textContent)).not.toContain(t.report.limitsTitle)
  })

  test('in English, the texts of the analysis stay in French and say so', () => {
    const en = DICTIONARIES.en
    show(withDecision('approved'), 'en')
    const text = norm(printed().textContent)
    expect(text).toContain(norm(en.bank.title))
    expect(text).toContain('19.05%')
    expect(text).toContain(norm(en.app.contentNotice))
    expect(printed().querySelectorAll('li').length).toBeGreaterThan(0)
    for (const item of printed().querySelectorAll('li')) expect(item.closest('[lang="fr"]')).not.toBeNull()
    expect(text).not.toContain(norm(t.bank.method))
  })
})
