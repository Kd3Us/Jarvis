// What a finding card shows (UX-01), in the current language. v1 figures and sources are server
// text, kept as is; v2 values (CTR-02 « Value ») and typed sources are formatted here.
// Pure module (tests/unit/report-format.test.ts).

import { DICTIONARIES } from '../i18n/dictionary.ts'
import type { Lang } from '../i18n/dictionary.ts'
import type { Figure, SourceRef } from './model.ts'

const CURRENCY = /^[A-Z]{3}$/

// The figures of the findings, of their detail and of the simulation. In French, Intl puts U+202F between the thousands, a thin
// space that none of our fonts has: the browser takes it from another one, where « 395 500 » reads « 395500 » (UX-13)
export function numberText(value: number, locale: string, options: Intl.NumberFormatOptions = {}): string {
  return new Intl.NumberFormat(locale, { maximumFractionDigits: 2, ...options }).format(value).replace(/\u202f/g, '\u00a0')
}

export function formatFigure(figure: Figure, lang: Lang): string {
  if (figure.kind === 'text') return figure.text
  const t = DICTIONARIES[lang]
  const { number, unit } = figure
  if (CURRENCY.test(unit)) {
    return numberText(number, t.locale, {
      style: 'currency',
      currency: unit,
      // « $ » rather than « US$ » in en-GB; « € » is the same either way
      currencyDisplay: 'narrowSymbol',
      minimumFractionDigits: 0,
    })
  }
  const text = numberText(number, t.locale)
  const many = t.report.isPluralValue(number)
  if (unit === 'percent') return t.report.units.percent(text)
  if (unit === 'days') return t.report.units.days(text, many)
  if (unit === 'months') return t.report.units.months(text, many)
  if (unit === 'ratio' || unit === 'count') return text
  // A unit the contract does not list: shown next to the number rather than dropped
  return `${text} ${unit}`
}

// UX-14: a comparison comes as one text, « 0,44 % contre une médiane de 3,13 % (exercice 2021), écart … ». Two parts, which
// make the whole text together: the value, then what it is compared with. The second one is empty when there is no
// « contre », or no number before it (« assurance contre les impayés : 0,3 % »).
export function splitComparison(text: string): [value: string, compared: string] {
  const against = text.search(/(?<![Pp]ar)[\s(]contre\s/) + 1
  // In « -5 points (20 % contre 25 %) », the second part is the whole parenthesis
  const open = text.lastIndexOf('(', against)
  const start = open > text.lastIndexOf(')', against) ? open : against
  return /\d/.test(text.slice(0, start)) ? [text.slice(0, start), text.slice(start)] : [text, '']
}

export function sourceLine(source: SourceRef, lang: Lang): string {
  const words = DICTIONARIES[lang].report.source
  switch (source.type) {
    case 'text':
      return source.text
    case 'balance_sheet':
      return `${source.document}, ${words.page(source.page)} — ${source.label}`
    case 'internal':
      return `${source.document} — ${source.locator}`
    case 'external':
      return `${source.provider} · ${source.dataset} — ${source.locator} `
        + `(${words.dates(source.data_date, source.retrieved_at)})`
    case 'finding':
      return words.finding(source.finding_id)
    case 'none':
      return words.none(source.reason)
  }
}
