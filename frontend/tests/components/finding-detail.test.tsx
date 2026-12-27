// UX-03: the detail panel of a finding, in the <details> of its card. Every figure can be checked
// in one click: origin badge, formula (KaTeX, loaded on demand), table of the inputs, assumptions,
// sources, and the numbers of the sentence without source (DAT-08 `text_numbers`), never hidden.
// Written before the implementation (D13).

import { waitFor, within } from '@testing-library/react'
import { describe, expect, test } from 'vitest'
import type { FindingGroup } from '../../src/types.ts'
import {
  activeContent,
  card,
  findingOf,
  fixture,
  norm,
  open,
  panelOf,
  RAW_MARKERS,
  show,
  summaryOf,
  v1Finding,
  v1Result,
  withFinding,
} from './helpers.tsx'

const F5_TEXT = 'Les créances clients représentent 79 jours'

// text_numbers of F5 « … 79 jours de chiffre d'affaires, contre 46 en N-1. »: 79 sourced, 46 not
function f5TextNumbers(text: string, override: Record<string, unknown> = {}) {
  const at = (needle: string) => text.indexOf(needle)
  return [
    { text: '79 jours', start: at('79 jours'), end: at('79 jours') + 8, value: 79, unit: 'days',
      status: 'sourced', source_refs: [0, 1], reason: null },
    { text: '46', start: at('46'), end: at('46') + 2, value: 46, unit: null,
      status: 'no_source', source_refs: [], reason: 'Aucune donnée lue par le code ne vaut 46.', ...override },
  ]
}

function rowsOf(table: HTMLElement): string[][] {
  return within(table).getAllByRole('row').slice(1)
    .map((row) => Array.from(row.querySelectorAll('th, td')).map((cell) => norm(cell.textContent)))
}

// --- label of the panel ------------------------------------------------------------------------

describe('label of the panel', () => {
  test('a finding with a figure: « Vérifier ce chiffre »', () => {
    const { container } = show(fixture(), 'good')
    expect(norm(summaryOf(card(container, 'Le chiffre d\'affaires progresse')).textContent)).toBe('Vérifier ce chiffre')
  })

  test('a finding without any figure: « Voir le détail »', () => {
    const { container } = show(fixture(), 'action')
    expect(norm(summaryOf(card(container, 'Analyser l\'ancienneté')).textContent)).toBe('Voir le détail')
  })

  test('in English: « Check this figure » and « Show details »', () => {
    const good = show(fixture(), 'good', 'en')
    expect(norm(summaryOf(card(good.container, 'Le chiffre d\'affaires progresse')).textContent)).toBe('Check this figure')
    good.unmount()
    const action = show(fixture(), 'action', 'en')
    expect(norm(summaryOf(card(action.container, 'Analyser l\'ancienneté')).textContent)).toBe('Show details')
  })
})

// --- origin badge ------------------------------------------------------------------------------

describe('origin badge', () => {
  test.each([
    ['bad', 'Les disponibilités', 'Extrait'],
    ['good', 'Le chiffre d\'affaires progresse', 'Calculé'],
    ['bad', 'Le client principal demande', 'IA'],
    ['action', 'Faire relire cette analyse', 'IA'],
  ] as const)('%s « %s… » → %s', async (kind, fragment, label) => {
    const { container, user } = show(fixture(), kind)
    const panel = await open(user, card(container, fragment))
    expect(within(panel).getByText(label, { selector: '.badge-origin' })).toBeTruthy()
  })

  test.each([
    ['bad', 'Les disponibilités', 'Extracted'],
    ['good', 'Le chiffre d\'affaires progresse', 'Computed'],
    ['bad', 'Le client principal demande', 'AI'],
  ] as const)('in English: %s « %s… » → %s', async (kind, fragment, label) => {
    const { container, user } = show(fixture(), kind, 'en')
    const panel = await open(user, card(container, fragment))
    expect(within(panel).getByText(label, { selector: '.badge-origin' })).toBeTruthy()
  })

  test('the badge is text, not a colour alone, and has an accessible meaning', async () => {
    const { container, user } = show(fixture(), 'good')
    const panel = await open(user, card(container, 'Le chiffre d\'affaires progresse'))
    const badge = panel.querySelector('.badge-origin') as HTMLElement
    expect(norm(badge.textContent)).toContain('Calculé')
    expect(norm(badge.getAttribute('title'))).toMatch(/calculé par le code/i)
  })
})

// --- formula -----------------------------------------------------------------------------------

describe('formula (v2: KaTeX, loaded on demand)', () => {
  test('KaTeX is not rendered before the panel opens', () => {
    const { container } = show(fixture(), 'good')
    expect(panelOf(card(container, 'Le chiffre d\'affaires progresse')).querySelector('.katex')).toBeNull()
  })

  test('opening the panel renders the formula with KaTeX, visual and MathML', async () => {
    const { container, user } = show(fixture(), 'good')
    const panel = await open(user, card(container, 'Le chiffre d\'affaires progresse'))
    await waitFor(() => expect(panel.querySelector('.katex')).not.toBeNull())
    expect(panel.querySelector('.katex-html')).not.toBeNull()
    expect(panel.querySelector('math')).not.toBeNull()
    expect(within(panel).getByText('Formule', { selector: 'dt, h3, h4, th, p, span' })).toBeTruthy()
  })

  test('an extracted finding has no formula section', async () => {
    const { container, user } = show(fixture(), 'bad')
    const panel = await open(user, card(container, 'Les disponibilités'))
    expect(within(panel).queryByText('Formule')).toBeNull()
    expect(panel.querySelector('.katex')).toBeNull()
  })

  test('an invalid formula: a message, the rest of the panel and of the screen stay', async () => {
    const { container, user } = show(withFinding('F3', { formula_latex: '\\frac{\\text{CA}_{N}' }), 'good')
    const item = card(container, 'Le chiffre d\'affaires progresse')
    const panel = await open(user, item)
    await waitFor(() => expect(within(panel).getByText(/Formule illisible/)).toBeTruthy())
    expect(panel.querySelector('.katex')).toBeNull()
    // Message only (decision 4): the raw LaTeX is not shown
    expect(panel.textContent).not.toContain('\\frac')
    // The inputs remain checkable
    expect(within(panel).getByRole('table', { name: 'Données utilisées' })).toBeTruthy()
    expect(norm(item.querySelector('.finding__text')?.textContent)).toContain('19,05 %')
  })

  test('an invalid formula in English', async () => {
    const { container, user } = show(withFinding('F3', { formula_latex: '\\frac{' }), 'good', 'en')
    const panel = await open(user, card(container, 'Le chiffre d\'affaires progresse'))
    await waitFor(() => expect(within(panel).getByText(/Formula could not be read/)).toBeTruthy())
  })

  test('a formula over 500 characters is not rendered', async () => {
    const long = Array.from({ length: 120 }, (_, i) => `x_{${i}}`).join('+')
    expect(long.length).toBeGreaterThan(500)
    const { container, user } = show(withFinding('F3', { formula_latex: long }), 'good')
    const panel = await open(user, card(container, 'Le chiffre d\'affaires progresse'))
    await waitFor(() => expect(within(panel).getByText(/Formule illisible/)).toBeTruthy())
    expect(panel.querySelector('.katex')).toBeNull()
  })
})

// --- inputs ------------------------------------------------------------------------------------

describe('table of the inputs', () => {
  test('F5: one row per input, readable label, period, value, source', async () => {
    const { container, user } = show(fixture(), 'bad')
    const panel = await open(user, card(container, F5_TEXT))
    const table = within(panel).getByRole('table', { name: 'Données utilisées' })
    const headers = within(table).getAllByRole('columnheader').map((h) => norm(h.textContent))
    expect(headers).toEqual(['Donnée', 'Période', 'Valeur', 'Source'])
    expect(rowsOf(table)).toEqual([
      ['Créances clients', 'N', '1 083 000', 'bilan.pdf, p. 1 — Créances clients'],
      ['Chiffre d\'affaires net', 'N', '5 000 000', 'bilan.pdf, p. 2 — Chiffre d\'affaires net'],
      ['Créances clients', 'N-1', '527 800', 'bilan.pdf, p. 1 — Créances clients'],
      ['Chiffre d\'affaires net', 'N-1', '4 200 000', 'bilan.pdf, p. 2 — Chiffre d\'affaires net'],
    ])
  })

  test('F6: an external input gives the date of its data as period, and its provider', async () => {
    const { container, user } = show(fixture(), 'bad')
    const panel = await open(user, card(container, 'de plus que la médiane du secteur'))
    const rows = rowsOf(within(panel).getByRole('table', { name: 'Données utilisées' }))
    expect(rows).toHaveLength(3)
    const [, period, value, source] = rows[2]
    expect(period).toBe('2021')
    expect(value).toBe('58,72')
    expect(source).toContain('data.economie.gouv.fr')
  })

  test('F7: an internal input names its file and its row', async () => {
    const { container, user } = show(fixture(), 'bad')
    const panel = await open(user, card(container, 'Un seul client'))
    const rows = rowsOf(within(panel).getByRole('table', { name: 'Données utilisées' }))
    expect(rows).toHaveLength(1)
    expect(rows[0][1]).toBe('N')
    expect(rows[0][2]).toBe('38')
    expect(rows[0][3]).toContain('crm_clients.csv')
  })

  test('a finding without inputs has no table', async () => {
    const { container, user } = show(fixture(), 'action')
    const panel = await open(user, card(container, 'Analyser l\'ancienneté'))
    expect(within(panel).queryByRole('table')).toBeNull()
  })

  test('in English: caption, headers and periods', async () => {
    const { container, user } = show(fixture(), 'bad', 'en')
    const panel = await open(user, card(container, F5_TEXT))
    const table = within(panel).getByRole('table', { name: 'Inputs used' })
    expect(within(table).getAllByRole('columnheader').map((h) => norm(h.textContent)))
      .toEqual(['Item', 'Period', 'Value', 'Source'])
    expect(rowsOf(table)[2][1]).toBe('N-1')
    expect(rowsOf(table)[0][2]).toBe('1,083,000')
  })
})

// --- no raw tool output ------------------------------------------------------------------------

describe('no raw tool output', () => {
  test.each(fixture().findings.map((f) => [f.id, f.kind, f.text.slice(0, 30)] as const))(
    '%s: no field id, no JSON, no contract keyword in the panel',
    async (_id, kind, fragment) => {
      const { container, user } = show(fixture(), kind)
      const panel = await open(user, card(container, fragment))
      const text = panel.textContent ?? ''
      for (const marker of RAW_MARKERS) expect(text, marker).not.toContain(marker)
    },
  )
})

// --- assumptions and sources -------------------------------------------------------------------

describe('assumptions and sources', () => {
  test('F5: the five assumptions, in a list named « Hypothèses »', async () => {
    const { container, user } = show(fixture(), 'bad')
    const panel = await open(user, card(container, F5_TEXT))
    const list = within(panel).getByRole('list', { name: 'Hypothèses' })
    const expected = findingOf(fixture(), 'F5').assumptions
    expect(within(list).getAllByRole('listitem').map((li) => norm(li.textContent))).toEqual(expected.map(norm))
  })

  test('no assumption: no empty section', async () => {
    const { container, user } = show(fixture(), 'bad')
    const panel = await open(user, card(container, 'Les disponibilités'))
    expect(within(panel).queryByRole('list', { name: 'Hypothèses' })).toBeNull()
  })

  test('F10 without source: an explicit alert with its reason', async () => {
    const { container, user } = show(fixture(), 'action')
    const panel = await open(user, card(container, 'Faire relire cette analyse'))
    const alert = within(panel).getByText(/Aucune source/)
    expect(norm(alert.textContent)).toContain('Recommandation générale du modèle')
    expect(alert.closest('.finding-detail__no-source')).not.toBeNull()
  })

  test('F9 cites other findings: « Constat F5 », « Constat F6 »', async () => {
    const { container, user } = show(fixture(), 'action')
    const panel = await open(user, card(container, 'Analyser l\'ancienneté'))
    const text = norm(panel.textContent)
    expect(text).toContain('Constat F5')
    expect(text).toContain('Constat F6')
  })

  test('F6: every source listed, external one with its dates', async () => {
    const { container, user } = show(fixture(), 'bad')
    const panel = await open(user, card(container, 'de plus que la médiane du secteur'))
    const list = within(panel).getByRole('list', { name: 'Sources' })
    const items = within(list).getAllByRole('listitem').map((li) => norm(li.textContent))
    expect(items).toHaveLength(3)
    expect(items[2]).toContain('données 2021, lues le 2026-12-24')
  })
})

// --- numbers of the sentence (DAT-08) ----------------------------------------------------------

describe('numbers of the sentence (text_numbers)', () => {
  const f5 = findingOf(fixture(), 'F5')

  test('a number without source is marked in the sentence and listed with its reason', async () => {
    const { container, user } = show(withFinding('F5', { text_numbers: f5TextNumbers(f5.text) }), 'bad')
    const item = card(container, F5_TEXT)
    const marks = Array.from(item.querySelectorAll('.finding__text mark'))
    expect(marks).toHaveLength(1)
    expect(norm(marks[0].textContent)).toContain('46')
    expect(norm(marks[0].textContent)).toContain('sans source')
    const panel = await open(user, item)
    const list = within(panel).getByRole('list', { name: 'Chiffres non vérifiés' })
    const entries = within(list).getAllByRole('listitem').map((li) => norm(li.textContent))
    expect(entries).toHaveLength(1)
    expect(entries[0]).toContain('46')
    expect(entries[0]).toContain('sans source')
    expect(entries[0]).toContain('Aucune donnée lue par le code ne vaut 46.')
  })

  test('the sentence stays complete around the mark', () => {
    const { container } = show(withFinding('F5', { text_numbers: f5TextNumbers(f5.text) }), 'bad')
    const sentence = card(container, F5_TEXT).querySelector('.finding__text') as HTMLElement
    // Every character of the text, in order, once the texts for screen readers are set aside
    const copy = sentence.cloneNode(true) as HTMLElement
    copy.querySelectorAll('.visually-hidden').forEach((hidden) => hidden.remove())
    expect(norm(copy.textContent)).toBe(norm(f5.text))
  })

  test('an ambiguous number is marked « ambigu », with its reason', async () => {
    const numbers = f5TextNumbers(f5.text, { status: 'ambiguous', reason: 'Deux données différentes valent 46.' })
    const { container, user } = show(withFinding('F5', { text_numbers: numbers }), 'bad')
    const item = card(container, F5_TEXT)
    expect(norm(item.querySelector('.finding__text mark')?.textContent)).toContain('ambigu')
    const panel = await open(user, item)
    const entry = norm(within(within(panel).getByRole('list', { name: 'Chiffres non vérifiés' })).getByRole('listitem').textContent)
    expect(entry).toContain('ambigu')
    expect(entry).toContain('Deux données différentes valent 46.')
  })

  test('a sourced number is not listed as unverified', async () => {
    const numbers = f5TextNumbers(f5.text).slice(0, 1)
    const { container, user } = show(withFinding('F5', { text_numbers: numbers }), 'bad')
    const item = card(container, F5_TEXT)
    expect(item.querySelector('.finding__text mark')).toBeNull()
    const panel = await open(user, item)
    expect(within(panel).queryByRole('list', { name: 'Chiffres non vérifiés' })).toBeNull()
  })

  test('offsets that do not match the text: no wrong mark, the number is still listed', async () => {
    const numbers = f5TextNumbers(f5.text, { start: 3, end: 5 })
    const { container, user } = show(withFinding('F5', { text_numbers: numbers }), 'bad')
    const item = card(container, F5_TEXT)
    expect(item.querySelector('.finding__text mark')).toBeNull()
    const panel = await open(user, item)
    const list = within(panel).getByRole('list', { name: 'Chiffres non vérifiés' })
    expect(norm(within(list).getByRole('listitem').textContent)).toContain('46')
  })

  test('offsets counted in code points (Python), with a character outside the BMP before the number', () => {
    const text = 'Repère 𝟙 : les créances clients valent 46 jours.'
    // Python counts « 𝟙 » as one character, JavaScript as two
    const start = Array.from(text).indexOf('4')
    const numbers = [{ text: '46 jours', start, end: start + 8, value: 46, unit: 'days',
      status: 'no_source', source_refs: [], reason: 'Non trouvé.' }]
    const { container } = show(withFinding('F5', { text, text_numbers: numbers }), 'bad')
    const mark = card(container, 'les créances clients valent').querySelector('.finding__text mark')
    expect(norm(mark?.textContent)).toContain('46 jours')
  })

  test('without text_numbers, a sentence with figures says the figure check is not available', async () => {
    const { container, user } = show(fixture(), 'good')
    const panel = await open(user, card(container, 'Le chiffre d\'affaires progresse'))
    expect(within(panel).getByText(/Contrôle des chiffres non disponible pour cette analyse/)).toBeTruthy()
  })

  test('in English: « Figure check not available for this analysis »', async () => {
    const { container, user } = show(fixture(), 'good', 'en')
    const panel = await open(user, card(container, 'Le chiffre d\'affaires progresse'))
    expect(within(panel).getByText('Figure check not available for this analysis')).toBeTruthy()
  })

  test('without text_numbers, a sentence without figure has no such notice', async () => {
    const { container, user } = show(fixture(), 'action')
    const panel = await open(user, card(container, 'Faire relire cette analyse'))
    expect(within(panel).queryByText(/Contrôle des chiffres non disponible/)).toBeNull()
  })

  test('in English: « Unverified figures », « no source »', async () => {
    const { container, user } = show(withFinding('F5', { text_numbers: f5TextNumbers(f5.text) }), 'bad', 'en')
    const item = card(container, F5_TEXT)
    expect(norm(item.querySelector('.finding__text mark')?.textContent)).toContain('no source')
    const panel = await open(user, item)
    const entry = norm(within(within(panel).getByRole('list', { name: 'Unverified figures' })).getByRole('listitem').textContent)
    expect(entry).toContain('no source')
  })
})

// --- v1 findings (the API today) ---------------------------------------------------------------

describe('v1 findings keep showing', () => {
  const groups: FindingGroup[] = [
    { type: 'bon', title: 'Ce qui va bien', findings: [
      v1Finding('Le CA progresse de 19,05 %.', { chiffre: '19,05 %', formule: '(CA N - CA N-1) / CA N-1 × 100' }),
    ] },
    { type: 'action', title: 'Quoi faire', findings: [v1Finding('Relancer les factures.', { agent: 'synthese' })] },
  ]

  test('text, figure, displayed source, agent, free formula as plain text (no KaTeX)', async () => {
    const { container, user } = show(v1Result(groups), 'good')
    const item = card(container, 'Le CA progresse')
    expect(norm(item.textContent)).toContain('19,05 %')
    expect(norm(summaryOf(item).textContent)).toBe('Vérifier ce chiffre')
    const panel = await open(user, item)
    const text = norm(panel.textContent)
    expect(text).toContain('bilan.pdf, page 2')
    expect(text).toContain('(CA N - CA N-1) / CA N-1 × 100')
    expect(text).toContain('bilan')
    expect(panel.querySelector('.katex')).toBeNull()
  })

  test('origin badge « Origine non précisée », never an invented origin', async () => {
    const { container, user } = show(v1Result(groups), 'good')
    const panel = await open(user, card(container, 'Le CA progresse'))
    expect(within(panel).getByText('Origine non précisée', { selector: '.badge-origin' })).toBeTruthy()
    for (const invented of ['Extrait', 'Calculé', 'IA']) {
      expect(within(panel).queryByText(invented, { selector: '.badge-origin' })).toBeNull()
    }
  })

  test('v1 without figure: « Voir le détail »; v1: figure check not available', async () => {
    const action = show(v1Result(groups), 'action')
    expect(norm(summaryOf(card(action.container, 'Relancer les factures')).textContent)).toBe('Voir le détail')
    action.unmount()
    const { container, user } = show(v1Result(groups), 'good')
    const panel = await open(user, card(container, 'Le CA progresse'))
    expect(within(panel).getByText(/Contrôle des chiffres non disponible pour cette analyse/)).toBeTruthy()
  })

  test('in English: « Origin not specified »', async () => {
    const { container, user } = show(v1Result(groups), 'good', 'en')
    const panel = await open(user, card(container, 'Le CA progresse'))
    expect(within(panel).getByText('Origin not specified', { selector: '.badge-origin' })).toBeTruthy()
  })
})

// --- injection ---------------------------------------------------------------------------------

// The document as rendered: without the MathML <annotation> where KaTeX copies the LaTeX source as
// inert text (never displayed, never an attribute nor a style)
function renderedHtml(root: HTMLElement): string {
  const copy = root.cloneNode(true) as HTMLElement
  copy.querySelectorAll('annotation').forEach((annotation) => annotation.remove())
  return copy.innerHTML
}

describe('no HTML injection from model or file content', () => {
  const HTML = '<img src=x onerror=alert(1)><script>alert(2)</script>'

  test('in the text, an assumption, a source label, an input locator and a reason', async () => {
    const f5 = findingOf(fixture(), 'F5')
    const label = `Créances ${HTML}`
    const result = withFinding('F5', {
      text: `${f5.text} ${HTML}`,
      assumptions: [`Base ${HTML}`],
      sources: [{ type: 'balance_sheet', document: 'bilan.pdf', page: 1, label, fictitious: false }],
      inputs: [{ field: 'balance_sheet.assets.trade_receivables', period: 'n', value: 1, source:
        { type: 'internal', document: 'x.csv', locator: `ligne ${HTML}`, fictitious: false } }],
    })
    const { container, user } = show(result, 'bad')
    const item = card(container, F5_TEXT)
    await open(user, item)
    expect(activeContent(container)).toEqual([])
    expect(norm(item.textContent)).toContain('<img src=x onerror=alert(1)>')
  })

  test('in the reason of a « none » source and of a number without source', async () => {
    const f10 = findingOf(fixture(), 'F10')
    const result = withFinding('F10', {
      sources: [{ type: 'none', reason: HTML }],
      text: `${f10.text} 12 %`,
      text_numbers: [{ text: '12 %', start: f10.text.length + 1, end: f10.text.length + 5, value: 12,
        unit: 'percent', status: 'no_source', source_refs: [], reason: HTML }],
    })
    const { container, user } = show(result, 'action')
    await open(user, card(container, 'Faire relire cette analyse'))
    expect(activeContent(container)).toEqual([])
  })

  test.each([
    ['\\href{javascript:alert(1)}{x}'],
    ['\\url{javascript:alert(1)}'],
    ['\\htmlClass{pwned}{x}'],
    ['\\htmlId{pwned}{x}'],
    ['\\htmlStyle{background:url(https://example.invalid/x)}{x}'],
    ['\\htmlData{onclick=alert(1)}{x}'],
    ['\\includegraphics{https://example.invalid/x.png}'],
    ['<img src=x onerror=alert(1)>'],
  ])('formula %s: no active content, no trusted command', async (latex) => {
    const { container, user } = show(withFinding('F3', { formula_latex: latex }), 'good')
    const panel = await open(user, card(container, 'Le chiffre d\'affaires progresse'))
    await waitFor(() => expect(panel.querySelector('.katex') ?? within(panel).queryByText(/Formule illisible/)).toBeTruthy())
    expect(activeContent(container)).toEqual([])
    expect(container.querySelector('.pwned, #pwned')).toBeNull()
    expect(renderedHtml(container)).not.toMatch(/url\(https:\/\/example\.invalid/)
  })

  test('an infinite macro does not freeze nor break the screen', async () => {
    const { container, user } = show(withFinding('F3', { formula_latex: '\\def\\a{\\a}\\a' }), 'good')
    const panel = await open(user, card(container, 'Le chiffre d\'affaires progresse'))
    await waitFor(() => expect(within(panel).getByText(/Formule illisible/)).toBeTruthy())
  })

  test('a huge size is capped', async () => {
    const { container, user } = show(withFinding('F3', { formula_latex: '\\rule{1000em}{1000em}' }), 'good')
    const panel = await open(user, card(container, 'Le chiffre d\'affaires progresse'))
    await waitFor(() => expect(panel.querySelector('.katex') ?? within(panel).queryByText(/Formule illisible/)).toBeTruthy())
    expect(renderedHtml(container)).not.toContain('1000em')
  })
})

// --- keyboard ----------------------------------------------------------------------------------

describe('keyboard', () => {
  // UX-10 (approved): the glossary terms of the first sentence are buttons, met before the label
  test('Tab reaches the panel of the first card, only glossary buttons before it', async () => {
    const { container, user } = show(fixture(), 'bad')
    const label = summaryOf(card(container, 'Les disponibilités'))
    const before: Element[] = []
    for (let i = 0; i < 20 && document.activeElement !== label; i++) {
      await user.tab()
      if (document.activeElement !== label && document.activeElement) before.push(document.activeElement)
    }
    expect(document.activeElement).toBe(label)
    for (const element of before) {
      expect(element.tagName).toBe('BUTTON')
      expect(element.classList.contains('glossary-term')).toBe(true)
    }
  })

  // jsdom does not run the activation behaviour of <summary> for Enter and Space (checked: a bare
  // <details> stays closed), while every browser does. So the tests below guarantee what makes the
  // browser handle the keyboard: a native <summary>, first child of its <details>, reachable with
  // Tab, with no key handler nor tabindex of ours that could break it. Enter and Space themselves
  // are checked in a real browser (D27).
  test('the label is a native <summary>, first child of the panel, with no handler of ours', () => {
    const { container } = show(fixture(), 'bad')
    for (const item of Array.from(container.querySelectorAll('li.finding')) as HTMLElement[]) {
      const details = panelOf(item)
      const summary = summaryOf(item)
      expect(details.firstElementChild).toBe(summary)
      expect(summary.hasAttribute('tabindex')).toBe(false)
      expect(summary.getAttribute('role')).toBeNull()
      expect(summary.querySelector('button, a, [tabindex]')).toBeNull()
    }
  })

  // UX-10 (D2, approved): the glossary terms of the next card's sentence are buttons, met on the way
  test('Tab goes from one panel label to the next one, only glossary buttons between them', async () => {
    const { container, user } = show(fixture(), 'bad')
    const first = summaryOf(card(container, 'Les disponibilités'))
    const next = summaryOf(card(container, 'Les concours bancaires'))
    first.focus()
    const between: Element[] = []
    for (let i = 0; i < 20 && document.activeElement !== next; i++) {
      await user.tab()
      if (document.activeElement !== next && document.activeElement) between.push(document.activeElement)
    }
    expect(document.activeElement).toBe(next)
    for (const element of between) {
      expect(element.tagName).toBe('BUTTON')
      expect(element.classList.contains('glossary-term')).toBe(true)
    }
  })

  test('opening and closing keeps the focus on the label; the formula appears once open', async () => {
    const { container, user } = show(fixture(), 'good')
    const item = card(container, 'Le chiffre d\'affaires progresse')
    await user.click(summaryOf(item))
    expect(panelOf(item).open).toBe(true)
    expect(document.activeElement).toBe(summaryOf(item))
    await waitFor(() => expect(panelOf(item).querySelector('.katex')).not.toBeNull())
    await user.click(summaryOf(item))
    expect(panelOf(item).open).toBe(false)
    expect(document.activeElement).toBe(summaryOf(item))
  })
})
