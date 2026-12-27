// The glossary (UX-10): the technical terms of a text, found by the code, so that the screen can
// show a short definition on demand. Pure module: no React, no DOM (tests/unit/glossary.test.ts).
// The backend writes French: the screen looks for the French forms in its texts; the English forms
// serve the interface texts shown in English (the indicator details).
// The names and definitions are in the dictionary (`t.glossary.terms`, src/i18n/glossary.ts).

import type { Lang } from '../i18n/dictionary.ts'

export const GLOSSARY_TERM_IDS = [
  'revenue', 'financial_year', 'period_n', 'period_n1', 'percentage_point', 'year_end', 'balance_sheet',
  'income_statement', 'current_assets', 'fixed_assets', 'equity', 'cash', 'overdraft', 'bank_loans',
  'receivables', 'payables', 'tax_social', 'consumed_purchases', 'external_charges', 'operating_income',
  'net_income', 'vat', 'ratio', 'aggregate', 'naf', 'siren', 'sector_median',
] as const

export type GlossaryTermId = typeof GLOSSARY_TERM_IDS[number]

export interface GlossaryMatch {
  term: GlossaryTermId
  text: string
  // UTF-16 indexes of the text (JavaScript strings)
  start: number
  end: number
}

export type GlossarySegment = { kind: 'text'; text: string } | { kind: 'term'; text: string; term: GlossaryTermId }

// One form: a regular expression source; `exact` keeps the case (acronyms, N and N-1)
interface Form {
  source: string
  exact?: boolean
}

const APOSTROPHE = '[\'’]'
// After a number (« 5,36 points »): the gap between two percentages, never « point fort »
const AFTER_NUMBER = '(?<=\\d[ \\u00a0\\u202f]?)'

const FORMS: Record<Lang, Record<GlossaryTermId, Form[]>> = {
  fr: {
    revenue: [{ source: `chiffres? d${APOSTROPHE}affaires` }, { source: 'CA', exact: true }],
    financial_year: [{ source: 'exercices?' }],
    period_n: [{ source: 'N(?![-\'’])', exact: true }],
    period_n1: [{ source: 'N-1', exact: true }],
    percentage_point: [{ source: 'points? de pourcentage' }, { source: `${AFTER_NUMBER}(?:points?|pts?)` }],
    year_end: [{ source: 'clôtures?' }],
    balance_sheet: [{ source: 'bilans?' }],
    income_statement: [{ source: 'comptes? de résultat' }],
    current_assets: [{ source: 'actifs? circulants?' }],
    fixed_assets: [{ source: 'actifs? immobilisés?' }],
    equity: [{ source: 'capitaux propres' }, { source: 'fonds propres' }],
    cash: [{ source: 'trésorerie' }, { source: 'disponibilités' }],
    overdraft: [{ source: 'découverts?' }, { source: 'concours bancaires courants' }],
    bank_loans: [{ source: 'emprunts? bancaires?' }],
    receivables: [{ source: 'créances? clients?' }],
    payables: [{ source: 'dettes? fournisseurs?' }],
    tax_social: [{ source: 'dettes? fiscales? et sociales?' }],
    consumed_purchases: [{ source: 'achats? consommés?' }],
    external_charges: [{ source: 'charges? externes?' }],
    operating_income: [{ source: `résultats? d${APOSTROPHE}exploitation` }],
    net_income: [{ source: 'résultats? nets?' }],
    vat: [{ source: 'TTC', exact: true }, { source: 'HT', exact: true }],
    ratio: [{ source: 'ratios?' }],
    aggregate: [{ source: 'agrégats?' }, { source: 'agrégée?s?' }],
    naf: [{ source: 'codes? NAF' }, { source: 'NAF', exact: true }],
    siren: [{ source: 'SIRET', exact: true }, { source: 'SIREN', exact: true }],
    sector_median: [{ source: 'médianes? du secteur' }, { source: 'médianes? sectorielles?' }],
  },
  en: {
    revenue: [{ source: 'revenues?' }],
    financial_year: [{ source: 'financial years?' }],
    period_n: [{ source: 'N(?![-\'’])', exact: true }],
    period_n1: [{ source: 'N-1', exact: true }],
    percentage_point: [{ source: 'percentage points?' }, { source: `${AFTER_NUMBER}(?:points?|pts?)` }],
    year_end: [{ source: 'year-ends?' }],
    balance_sheet: [{ source: 'balance sheets?' }],
    income_statement: [{ source: 'income statements?' }],
    current_assets: [{ source: 'current assets' }],
    fixed_assets: [{ source: 'fixed assets' }],
    equity: [{ source: 'equity' }],
    cash: [{ source: 'cash' }],
    overdraft: [{ source: 'overdrafts?' }],
    bank_loans: [{ source: 'bank loans?' }],
    receivables: [{ source: '(?:trade )?receivables?' }],
    payables: [{ source: '(?:trade )?payables?' }],
    tax_social: [{ source: 'tax and social security liabilities' }],
    consumed_purchases: [{ source: 'goods consumed' }],
    external_charges: [{ source: 'external charges?' }],
    operating_income: [{ source: 'operating income' }],
    net_income: [{ source: 'net income' }],
    vat: [{ source: 'including VAT' }, { source: 'excluding VAT' }, { source: 'VAT', exact: true }],
    ratio: [{ source: 'ratios?' }],
    aggregate: [{ source: 'aggregates?' }],
    naf: [{ source: 'NAF codes?' }, { source: 'NAF', exact: true }],
    siren: [{ source: 'SIRET', exact: true }, { source: 'SIREN', exact: true }],
    sector_median: [{ source: 'sector medians?' }],
  },
}

// Letter-aware edges: a term is never a piece of a longer word (`\b` does not see « é »)
const BEFORE = '(?<![\\p{L}\\p{N}_])'
const AFTER = '(?![\\p{L}\\p{N}_])'

function compile(lang: Lang): { term: GlossaryTermId; pattern: RegExp }[] {
  return GLOSSARY_TERM_IDS.flatMap((term) => FORMS[lang][term].map((form) => ({
    term,
    pattern: new RegExp(`${BEFORE}(?:${form.source})${AFTER}`, form.exact ? 'gu' : 'giu'),
  })))
}

const PATTERNS: Record<Lang, { term: GlossaryTermId; pattern: RegExp }[]> = { fr: compile('fr'), en: compile('en') }

// Every occurrence of every form, then, in the order of the text, the longest first at one place:
// a match is kept when it overlaps no kept match and its term is not kept yet.
export function findGlossaryTerms(text: string, lang: Lang): GlossaryMatch[] {
  const all: GlossaryMatch[] = []
  for (const { term, pattern } of PATTERNS[lang]) {
    pattern.lastIndex = 0
    for (const match of text.matchAll(pattern)) {
      if (match[0].length === 0) continue
      all.push({ term, text: match[0], start: match.index, end: match.index + match[0].length })
    }
  }
  all.sort((a, b) => a.start - b.start || b.end - a.end)

  const kept: GlossaryMatch[] = []
  const used = new Set<GlossaryTermId>()
  let cursor = 0
  for (const match of all) {
    if (match.start < cursor || used.has(match.term)) continue
    kept.push(match)
    used.add(match.term)
    cursor = match.end
  }
  return kept
}

// The part [from, to) of `text`, cut around the matches that lie inside it. Used for a sentence
// already cut around its unverified numbers (report/detail.ts): the matches are found on the whole
// sentence, so the first occurrence of a term stays the only one.
export function segmentRange(text: string, matches: GlossaryMatch[], from: number, to: number): GlossarySegment[] {
  const segments: GlossarySegment[] = []
  let cursor = from
  for (const match of matches) {
    if (match.start < from || match.end > to) continue
    if (match.start > cursor) segments.push({ kind: 'text', text: text.slice(cursor, match.start) })
    segments.push({ kind: 'term', text: match.text, term: match.term })
    cursor = match.end
  }
  if (cursor < to) segments.push({ kind: 'text', text: text.slice(cursor, to) })
  return segments
}

export function glossarySegments(text: string, lang: Lang): GlossarySegment[] {
  return segmentRange(text, findGlossaryTerms(text, lang), 0, text.length)
}
