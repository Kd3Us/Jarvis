// The « Tableau de bord » tab (UX-02): key figures, then the charts. Every figure drawn is also written beside its
// name: the bars are hidden from screen readers, and nothing needs a mouse (the screen is shown on a projector).
// report/dashboard.ts chooses the figures; a card leads to its finding, where the proof is.

import { useId } from 'react'
import { indicatorTexts } from '../i18n/indicators'
import { useT } from '../i18n/useT'
import { barOf, scaleOf, shareOf, toDashboard, totalOf } from '../report/dashboard'
import type { Card, Chart, Part, Row } from '../report/dashboard'
import { formatFigure } from '../report/format'
import { KIND_TYPE } from '../report/model'
import type { Report, ReportKind } from '../report/model'
import type { InputV2 } from '../types'
import { FictiveBadge } from './Findings'
import { Sign } from './Sign'
import '../styles/dashboard.css'

type OpenFinding = (kind: ReportKind, id: string) => void

function KeyFigure({ card: { finding, kind }, onFinding }: { card: Card; onFinding: OpenFinding }) {
  const { t, lang } = useT()
  const plain = indicatorTexts(finding.indicatorId, lang)
  const name = plain ? plain.label : finding.text   // without a plain name, the sentence of the analysis, in French
  const nameLang = plain ? undefined : 'fr'
  return (
    <li className={`kpi kpi--${KIND_TYPE[kind]}`}>
      <p className="kpi__state"><Sign type={KIND_TYPE[kind]} /> {t.report.tab[kind]}</p>
      <p className="kpi__figure">{finding.figure && formatFigure(finding.figure, lang)}</p>
      <p className="kpi__name">
        {finding.fictitious && <FictiveBadge />}
        <span lang={nameLang}>{name}</span>
      </p>
      <button type="button" className="kpi__from" onClick={() => onFinding(kind, finding.id)}>
        {t.dashboard.from}<span className="visually-hidden" lang={nameLang}> {name}</span>
      </button>
    </li>
  )
}

// « bilan.pdf, p. 1, p. 2 »
function sourceText(inputs: InputV2[], page: (n: number) => string): string {
  const pages = new Map<string, Set<number>>()
  for (const { source } of inputs) {
    if (source.type === 'balance_sheet') pages.set(source.document, (pages.get(source.document) ?? new Set()).add(source.page))
  }
  return [...pages].map(([name, found]) => [name, ...[...found].sort((a, b) => a - b).map(page)].join(', ')).join(' ; ')
}

function BarChart({ chart }: { chart: Chart }) {
  const { t, lang } = useT()
  const id = useId()
  const scale = scaleOf(chart)
  const words = t.dashboard.charts[chart.id]
  // `count`: a plain number
  const unit = chart.unit === 'amount' ? 'count' : chart.unit
  const written = (number: number) => formatFigure({ kind: 'value', number, unit }, lang)
  const note = chart.note
    ? words.note(formatFigure({ ...chart.note, number: Math.abs(chart.note.number) }, lang), chart.note.number)
    : words.note('', 0)
  return (
    <figure className="chart" aria-labelledby={id}>
      <figcaption>
        <h3 id={id} className="chart__title">{words.title}</h3>
        <p className="chart__note">{note}</p>
      </figcaption>
      <ul className="bars">
        {chart.rows.map((row) => <BarRow key={row.key} row={row} scale={scale} written={written} />)}
      </ul>
      {chart.rows.filter((row) => row.parts.length > 1).map((row) => (
        <ul key={row.key} className="chart__legend" aria-label={t.dashboard.rows[row.key]}>
          {row.parts.map((part) => (
            <li key={part.key}>
              <span className={`bars__key part--${part.key}`} aria-hidden="true" />
              <span>{t.dashboard.parts[part.key]}</span>{' '}
              <span className="bars__value">{written(part.value)}</span>
            </li>
          ))}
        </ul>
      ))}
      <p className="chart__source">
        {t.dashboard.source(sourceText(chart.inputs, t.report.source.page))}
        {chart.unit === 'amount' && ` — ${t.dashboard.asPrinted}`}
      </p>
    </figure>
  )
}

function BarRow({ row, scale, written }: { row: Row; scale: ReturnType<typeof scaleOf>; written: (n: number) => string }) {
  const { t } = useT()
  const { left, width } = barOf(row, scale)
  const total = totalOf(row)
  return (
    <li className="bars__row">
      <span className="bars__label">{t.dashboard.rows[row.key]}</span>{' '}
      <span className="bars__value">{written(total)}</span>
      <span className="bars__track" aria-hidden="true">
        {scale.min < 0 && <span className="bars__zero" style={{ left: `${(-scale.min / (scale.max - scale.min)) * 100}%` }} />}
        {total !== 0 && (
          <span className={`bars__bar${total < 0 ? ' bars__bar--loss' : ''}`} style={{ left: `${left}%`, width: `${width}%` }}>
            {row.parts.filter((part) => part.value !== 0).map((part: Part) => (
              <span key={part.key} className={`bars__part part--${part.key}`} style={{ flexGrow: shareOf(part, row) }} />
            ))}
          </span>
        )}
      </span>
    </li>
  )
}

export function Dashboard({ report, onFinding }: { report: Report; onFinding: OpenFinding }) {
  const { t } = useT()
  const cardsId = useId()
  const { cards, hidden, charts } = toDashboard(report)
  if (cards.length === 0) return <p className="section__empty">{t.dashboard.empty}</p>
  return (
    <div className="dashboard">
      <h2 id={cardsId} className="section-title">{t.dashboard.cards}</h2>
      <ul className="kpis" aria-labelledby={cardsId}>
        {cards.map((card) => <KeyFigure key={card.finding.id} card={card} onFinding={onFinding} />)}
      </ul>
      {hidden > 0 && <p className="muted small">{t.dashboard.hidden(hidden)}</p>}
      {charts.length > 0 && (
        <>
          <h2 className="section-title">{t.dashboard.chartsTitle}</h2>
          <div className="charts">
            {charts.map((chart) => <BarChart key={chart.id} chart={chart} />)}
          </div>
        </>
      )}
      <p className="muted small">{t.dashboard.missing}</p>
    </div>
  )
}
