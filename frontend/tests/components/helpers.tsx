// Shared by the UX-03 component tests: render the findings of one tab exactly as the screen does
// (LanguageProvider + Findings), from a v1 or v2 result read by the display model.

import { render, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Findings } from '../../src/components/Findings.tsx'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import { toReport } from '../../src/report/model.ts'
import type { ReportKind } from '../../src/report/model.ts'
import type { Finding, FindingGroup, FindingV2, Result, ResultV2 } from '../../src/types.ts'
import { readFixtureV2 } from '../paths.ts'

// --- data --------------------------------------------------------------------------------------

// A fresh copy each time: a test never changes what another one reads
export function fixture(): ResultV2 {
  return readFixtureV2() as ResultV2
}

export function findingOf(result: ResultV2, id: string): FindingV2 {
  const found = result.findings.find((f) => f.id === id)
  if (!found) throw new Error(`constat ${id} absent de la fixture`)
  return found
}

// The fixture with one finding changed (the other findings stay as they are)
export function withFinding(id: string, patch: Partial<FindingV2> & Record<string, unknown>): ResultV2 {
  const result = fixture()
  result.findings = result.findings.map((f) => (f.id === id ? { ...f, ...patch } as FindingV2 : f))
  return result
}

export function v1Finding(texte: string, extra: Partial<Finding> = {}): Finding {
  return {
    texte,
    source: 'bilan.pdf p.2',
    source_affichee: 'bilan.pdf, page 2',
    chiffre: null,
    formule: null,
    agent: 'bilan',
    fictive: false,
    ...extra,
  }
}

export function v1Result(groups: FindingGroup[]): Result {
  return {
    saved: false,
    saved_notice: null,
    error: null,
    incomplete: false,
    fictitious_agents: [],
    fictitious_notice: null,
    answer: '## Ce qui va bien\n\nLe CA progresse.',
    groups,
    pending: [],
    report_available: false,
    can_save: true,
    trace: [],
    trace_problems: [],
    llm_calls: 1,
    total_tokens: 100,
    documents: [{ name: 'bilan.pdf', pages: 2 }],
  }
}

// --- rendering ---------------------------------------------------------------------------------

export function show(result: unknown, kind: ReportKind, lang: Lang = 'fr') {
  window.localStorage.setItem('echo.lang', lang)
  const outcome = toReport(result)
  if (!outcome.ok) throw new Error(`toReport a refusé le résultat : ${outcome.code}`)
  const user = userEvent.setup()
  const view = render(
    <LanguageProvider>
      <Findings kind={kind} findings={outcome.report.findings[kind]} />
    </LanguageProvider>,
  )
  return { user, ...view }
}

// Spaces as the eye reads them: Intl writes U+202F / U+00A0 in French numbers
export function norm(text: string | null | undefined): string {
  return (text ?? '').replace(/[\u00a0\u202f]/g, ' ').replace(/\s+/g, ' ').trim()
}

// The card (<li>) whose sentence contains `fragment`
export function card(container: HTMLElement, fragment: string): HTMLElement {
  const items = within(container).getAllByRole('listitem').filter((li) => li.classList.contains('finding'))
  const found = items.find((li) => norm(li.querySelector('.finding__text')?.textContent).includes(fragment))
  if (!found) throw new Error(`aucune carte ne contient « ${fragment} »`)
  return found
}

export function panelOf(item: HTMLElement): HTMLDetailsElement {
  const details = item.querySelector('details')
  if (!details) throw new Error('la carte n’a pas de panneau <details>')
  return details
}

export function summaryOf(item: HTMLElement): HTMLElement {
  const summary = panelOf(item).querySelector('summary')
  if (!summary) throw new Error('le panneau n’a pas de <summary>')
  return summary as HTMLElement
}

export async function open(user: ReturnType<typeof userEvent.setup>, item: HTMLElement): Promise<HTMLDetailsElement> {
  const details = panelOf(item)
  if (!details.open) await user.click(summaryOf(item))
  return details
}

// Nothing a model-written string could turn into active content
export function activeContent(root: HTMLElement): string[] {
  const found: string[] = []
  for (const tag of ['script', 'img', 'iframe', 'object', 'embed', 'svg image', 'style']) {
    if (root.querySelector(tag)) found.push(`<${tag}>`)
  }
  for (const element of Array.from(root.querySelectorAll('*'))) {
    for (const attribute of Array.from(element.attributes)) {
      if (attribute.name.toLowerCase().startsWith('on')) found.push(`${element.tagName} ${attribute.name}`)
      if (/^\s*javascript:/i.test(attribute.value)) found.push(`${element.tagName} ${attribute.name}=javascript:`)
    }
  }
  return found
}

// Raw ids and JSON the panel must never show (« aucune sortie brute d'outil »)
export const RAW_MARKERS = [
  'income_statement.',
  'balance_sheet.',
  'external.',
  'internal.crm',
  'n_minus_1',
  '"type"',
  '{"',
  'formula_latex',
  'source_refs',
  'no_source',
  'percent',
]
