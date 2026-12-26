// What the detail panel of a finding shows (UX-03), in the current language: the numbers of the
// sentence without source (DAT-08 `text_numbers`) and the rows of the table of the inputs.
// Pure module: no React, no DOM (tests/components/finding-detail.test.tsx drives it through the screen).

import { DICTIONARIES } from '../i18n/dictionary.ts'
import type { Lang } from '../i18n/dictionary.ts'
import type { InputV2, TextNumberV2 } from '../types.ts'
import { sourceLine } from './format.ts'

export type Unverified = TextNumberV2 & { status: 'no_source' | 'ambiguous' }

export type Segment = { kind: 'text'; text: string } | { kind: 'number'; text: string; number: Unverified }

export const isUnverified = (n: TextNumberV2): n is Unverified => n.status === 'no_source' || n.status === 'ambiguous'

// The numbers of the sentence the code could not attach to a source: always listed, never hidden
export function unverifiedNumbers(numbers: TextNumberV2[] | null): Unverified[] {
  return (numbers ?? []).filter(isUnverified)
}

// `start` / `end` count code points (Python); JavaScript strings count UTF-16 units. Returns the
// UTF-16 index of a code point index, or -1 when it is past the end of the text.
function unitIndex(text: string, codePoint: number): number {
  let units = 0
  let points = 0
  for (const char of text) {
    if (points === codePoint) return units
    units += char.length
    points += 1
  }
  return points === codePoint ? units : -1
}

// The sentence cut around its unverified numbers. A number whose offsets do not give back its text
// is not marked (a wrong mark would point at the wrong figure); it stays in unverifiedNumbers().
export function segmentText(text: string, numbers: TextNumberV2[] | null): Segment[] {
  const marks = unverifiedNumbers(numbers)
    .map((number) => ({ number, from: unitIndex(text, number.start), to: unitIndex(text, number.end) }))
    .filter(({ number, from, to }) => from >= 0 && to > from && text.slice(from, to) === number.text)
    .sort((a, b) => a.from - b.from)

  const segments: Segment[] = []
  let cursor = 0
  for (const { number, from, to } of marks) {
    if (from < cursor) continue // overlapping: the first one wins, the other stays listed
    if (from > cursor) segments.push({ kind: 'text', text: text.slice(cursor, from) })
    segments.push({ kind: 'number', text: text.slice(from, to), number })
    cursor = to
  }
  if (cursor < text.length) segments.push({ kind: 'text', text: text.slice(cursor) })
  return segments
}

// A figure in the sentence (a digit) while no check was run: the panel says so
export function hasFigure(text: string): boolean {
  return /\d/.test(text)
}

export interface InputRow {
  label: string
  period: string
  value: string
  source: string
}

// One row of the table of the inputs. Never a raw field id nor a raw period: the label written in
// the document (balance sheet) or the locator of the row (internal file, dataset).
export function inputRow(input: InputV2, lang: Lang): InputRow {
  const t = DICTIONARIES[lang]
  const value = new Intl.NumberFormat(t.locale, { maximumFractionDigits: 2 }).format(input.value)
  const period = input.period === 'n' ? t.detail.periodN
    : input.period === 'n_minus_1' ? t.detail.periodN1
      : input.source.type === 'external' ? input.source.data_date : ''
  const { source } = input
  switch (source.type) {
    case 'balance_sheet':
      return { label: source.label, period, value, source: sourceLine(source, lang) }
    case 'internal':
      return { label: source.locator, period, value, source: source.document }
    case 'external':
      return {
        label: source.locator,
        period,
        value,
        source: `${source.provider} · ${source.dataset} (${t.report.source.dates(source.data_date, source.retrieved_at)})`,
      }
  }
}
