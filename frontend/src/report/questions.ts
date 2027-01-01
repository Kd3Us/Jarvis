// The questions suggested in the chat (UX-07), chosen by rules from the findings of the analysis: no model call. A
// question is only asked about something the report says, with its figure when there is one.
// Pure module (tests/unit/questions.test.ts); the words are in the dictionary (`t.questions`).

import type { Dictionary, Lang } from '../i18n/dictionary.ts'
import { FR_INDICATORS } from '../i18n/indicators.ts'
import type { IndicatorId } from '../i18n/indicators.ts'
import { formatFigure } from './format.ts'
import type { Figure, Report, ReportFinding } from './model.ts'

export const MAX_QUESTIONS = 3
const MAX_QUOTE = 120   // a longer sentence is not a question any more

export type Question =
  | { id: 'salesUpMarginBad'; figure: Figure }
  | { id: 'indicator'; indicator: IndicatorId; figure: Figure }
  | { id: 'explain'; text: string }
  | { id: 'sectorWorse' | 'sectorBetter' | 'sectorMixed' | 'firstAction' | 'oneAction' | 'strongPoint' | 'notChecked' | 'summary' }

const GROWTH: IndicatorId = 'growth.revenue_yoy_pct'
const MARGINS: IndicatorId[] = ['profitability.gross_margin_pct', 'profitability.operating_margin_pct', 'profitability.net_margin_pct']

// What a director can act on first: the money that waits or is missing, then what he earns, then his debts
const ORDER: IndicatorId[] = ['efficiency.receivables_days', 'liquidity.current_ratio', 'efficiency.inventory_days', ...MARGINS,
  'solvency.financial_debt_to_equity', 'liquidity.working_capital', 'solvency.equity_ratio_pct', 'liquidity.quick_ratio', GROWTH,
  'efficiency.payables_days']

const isIndicator = (id: string | null): id is IndicatorId => id !== null && Object.hasOwn(FR_INDICATORS, id)

// v1 sends the figure as text (« -4,20 % »)
const numberOf = (figure: Figure): number => figure.kind === 'value' ? figure.number
  : Number.parseFloat(figure.text.replace('−', '-').replace(/\s/g, '').replace(',', '.'))

// The figures of a finding can be those of the year before only
const ofYearBefore = (finding: ReportFinding) =>
  finding.inputs.length > 0 && finding.inputs.every((input) => input.period === 'n_minus_1')

function sectorQuestion(report: Report): Question | null {
  const [worse, better] = (['bad', 'good'] as const).map((kind) =>
    report.findings[kind].some((finding) => finding.agent === 'benchmark' && !finding.fictitious))
  if (!worse && !better) return null
  return { id: worse && better ? 'sectorMixed' : worse ? 'sectorWorse' : 'sectorBetter' }
}

export function suggestedQuestions(report: Report): Question[] {
  // The fictitious internal data are not about the company: no question on them
  const real = (kind: 'bad' | 'good') => report.findings[kind].filter((finding) => !finding.fictitious && finding.agent !== 'benchmark')
  const figureOf = (findings: ReportFinding[], id: IndicatorId): Figure | null =>
    findings.find((finding) => finding.indicatorId === id && finding.figure && !ofYearBefore(finding))?.figure ?? null
  const bad = real('bad')
  const good = real('good')

  const growth = figureOf(good, GROWTH)
  // More sales, less left. A stable year is a strong point for the code (0 %), and one margin can go well: not this story
  const story = growth !== null && numberOf(growth) > 0 && MARGINS.some((id) => figureOf(bad, id))
    && !MARGINS.some((id) => figureOf(good, id))
  const problems: Question[] = ORDER.flatMap((indicator) => {
    const figure = figureOf(bad, indicator)
    return figure && !(story && MARGINS.includes(indicator)) ? [{ id: 'indicator' as const, indicator, figure }] : []
  })
  if (story) problems.unshift({ id: 'salesUpMarginBad', figure: growth })

  const actions = report.findings.action.filter((finding) => !finding.fictitious).length
  const quote = (findings: ReportFinding[]): Question | null => {
    const found = findings.find((finding) => !isIndicator(finding.indicatorId) && finding.text.length <= MAX_QUOTE)
    return found ? { id: 'explain', text: found.text } : null
  }
  const unnamed = problems.length === 0   // no known indicator (v1): the first problem itself, or every company gets the same
  const wanted: (Question | null | false)[] = [
    ...problems.slice(0, MAX_QUESTIONS - 1),
    unnamed && quote(bad),
    sectorQuestion(report),
    actions > 0 && { id: actions > 1 ? 'firstAction' : 'oneAction' },
    ...problems.slice(MAX_QUESTIONS - 1),
    good.some((finding) => finding.figure) && { id: 'strongPoint' },
    quote(unnamed ? good : [...bad, ...good]),
    report.limits.length > 0 && { id: 'notChecked' },
    { id: 'summary' },
  ]
  return wanted.filter((question): question is Question => Boolean(question)).slice(0, MAX_QUESTIONS)
}

export function questionText(question: Question, t: Dictionary, lang: Lang): string {
  switch (question.id) {
    case 'salesUpMarginBad':
      return t.questions.salesUpMarginBad(formatFigure(question.figure, lang))
    case 'indicator': {
      const loss = numberOf(question.figure) < 0 ? t.questions.loss[question.indicator] : undefined
      return (loss ?? t.questions.indicator[question.indicator])(formatFigure(question.figure, lang))
    }
    case 'explain':
      return t.questions.explain(question.text)
    default:
      return t.questions[question.id]
  }
}
