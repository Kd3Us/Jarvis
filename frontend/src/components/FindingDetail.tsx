// The detail panel of a finding (UX-03), inside the native <details> of its card: one click (or
// Enter / Space on its label) shows how to check the figure. In order: the origin badge, the
// formula (KaTeX for v2, plain text for the free formula of v1), the table of the inputs, the
// assumptions, the sources, the numbers of the sentence without source, the agent.
//
// Everything that comes from the backend is rendered as React text (escaped), in French (lang="fr");
// the only markup not written by React is KaTeX's, built as DOM nodes (katexRender.ts).
//
// UX-10: after the origin badge, the detail of the DAT-04 indicator (interface text, current
// language); the technical terms of the detail and of the assumptions open the glossary.

import { useId, type ReactNode } from 'react'
import { indicatorTexts } from '../i18n/indicators'
import { useT } from '../i18n/useT'
import { inputRow, hasFigure, unverifiedNumbers } from '../report/detail'
import { sourceLine } from '../report/format'
import type { ReportFinding, SourceRef } from '../report/model'
import { Formula } from './Formula'
import { GlossaryText } from './Glossary'
import { SourceLink } from './SourceLink'

function OriginBadge({ finding }: { finding: ReportFinding }) {
  const { t } = useT()
  const origin = finding.origin ?? 'unknown'
  const help = t.detail.originHelp[origin]
  return (
    <p className="finding-detail__origin">
      <span className={`badge-origin badge-origin--${origin}`} title={help}>{t.detail.origin[origin]}</span>
      <span className="finding-detail__origin-help">{help}</span>
    </p>
  )
}

function Inputs({ finding }: { finding: ReportFinding }) {
  const { t, lang } = useT()
  const headers = t.detail.inputsHeaders
  if (finding.inputs.length === 0) return null
  // Explicit roles: below 560 px the rows are stacked (CSS), and some browsers drop the table
  // semantics of an element whose display changes. data-label: the header shown on a stacked row.
  return (
    <table className="finding-detail__inputs" role="table">
      <caption>{t.detail.inputsCaption}</caption>
      <thead role="rowgroup">
        <tr role="row">
          <th scope="col" role="columnheader">{headers.label}</th>
          <th scope="col" role="columnheader">{headers.period}</th>
          <th scope="col" role="columnheader">{headers.value}</th>
          <th scope="col" role="columnheader">{headers.source}</th>
        </tr>
      </thead>
      <tbody role="rowgroup">
        {finding.inputs.map((input, i) => {
          const row = inputRow(input, lang)
          return (
            <tr key={i} role="row">
              <th scope="row" role="rowheader" lang="fr">{row.label}</th>
              <td role="cell" data-label={headers.period}>{row.period}</td>
              <td role="cell" data-label={headers.value} className="finding-detail__value">{row.value}</td>
              <td role="cell" data-label={headers.source} lang="fr">
                <SourceLink source={input.source} value={input.value}>{row.source}</SourceLink>
              </td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

// A list named by the short title above it (no heading: the panel would add one per card)
function NamedList({ title, className, children }: { title: string; className?: string; children: ReactNode }) {
  const id = useId()
  return (
    <div className={className}>
      <p className="finding-detail__title" id={id}>{title}</p>
      <ul className="finding-detail__list" aria-labelledby={id}>{children}</ul>
    </div>
  )
}

// A yearly total read month by month has dozens of sources: above this number, only the first ones are
// listed, and the others stay one click away (nested native <details>). None is dropped.
const MAX_SOURCES = 8
const FIRST_SOURCES = 6

function Sources({ sources }: { sources: SourceRef[] }) {
  const { t, lang } = useT()
  const shown = sources.length > MAX_SOURCES ? sources.slice(0, FIRST_SOURCES) : sources
  const others = sources.slice(shown.length)
  const line = (source: SourceRef, i: number) => (
    <li key={i} lang="fr" className={source.type === 'none' ? 'finding-detail__no-source' : undefined}>
      <SourceLink source={source}>{sourceLine(source, lang)}</SourceLink>
    </li>
  )
  return (
    <>
      <NamedList title={t.detail.sources}>{shown.map(line)}</NamedList>
      {others.length > 0 && (
        <details className="finding-detail__more">
          <summary>{t.detail.moreSources(others.length)}</summary>
          <ul className="finding-detail__list">{others.map(line)}</ul>
        </details>
      )}
    </>
  )
}

function Numbers({ finding }: { finding: ReportFinding }) {
  const { t } = useT()
  if (finding.textNumbers === null) {
    // Never checked (v1, or v2 without register): said only when the sentence has a figure
    return hasFigure(finding.text) ? <p className="finding-detail__not-checked">{t.detail.notChecked}</p> : null
  }
  const unverified = unverifiedNumbers(finding.textNumbers)
  if (unverified.length === 0) return null
  return (
    <NamedList title={t.detail.unverified} className="finding-detail__unverified">
      {unverified.map((number, i) => (
        <li key={i}>
          <span className="finding-detail__number" lang="fr">{number.text}</span>
          {' — '}
          <span className="finding-detail__status">{t.detail.status[number.status]}</span>
          {number.reason && (
            <>
              {' : '}
              <span lang="fr">{number.reason}</span>
            </>
          )}
        </li>
      ))}
    </NamedList>
  )
}

export function FindingDetail({ finding, open }: { finding: ReportFinding; open: boolean }) {
  const { t, lang } = useT()
  const plain = indicatorTexts(finding.indicatorId, lang)
  return (
    <div className="finding-detail">
      <OriginBadge finding={finding} />

      {plain && (
        <p className="finding-detail__indicator">
          <GlossaryText text={plain.detail} formsLang={lang} />
        </p>
      )}

      {finding.formula && (
        <dl className="finding__meta">
          <div>
            <dt>{t.findings.formula}</dt>
            <dd>
              {finding.formulaIsLatex
                // KaTeX is loaded only once the panel is open
                ? open && <Formula latex={finding.formula} />
                : <span className="finding__formula" lang="fr">{finding.formula}</span>}
            </dd>
          </div>
        </dl>
      )}

      <Inputs finding={finding} />

      {finding.assumptions.length > 0 && (
        <NamedList title={t.detail.assumptions}>
          {finding.assumptions.map((assumption, i) => (
            <li key={i} lang="fr"><GlossaryText text={assumption} /></li>
          ))}
        </NamedList>
      )}

      <Sources sources={finding.sources} />

      <Numbers finding={finding} />

      <dl className="finding__meta">
        <div>
          <dt>{t.detail.agent}</dt>
          <dd lang="fr">{finding.agent}</dd>
        </div>
      </dl>
    </div>
  )
}
