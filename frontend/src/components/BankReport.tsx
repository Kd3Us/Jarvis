// The report to show to the bank (UX-11): one simple document, only shown on paper. The print function of the browser
// makes the PDF, so nothing is sent and nothing is created on the server. The button waits for the approval, like the
// download of the report; a print started before it, from the menu of the browser, only says that it is not approved.
// It sits directly in <body>, so that the layout of the screen cannot cut a page (styles/bank-report.css).

import { useCallback, useEffect, useId, useState } from 'react'
import { createPortal, flushSync } from 'react-dom'
import { FR_INDICATORS, indicatorTexts } from '../i18n/indicators'
import { useT } from '../i18n/useT'
import { formatFigure, sourceLine } from '../report/format'
import type { Report, ReportFinding } from '../report/model'
import { Answer } from './Answer'
import '../styles/bank-report.css'

type Decision = 'approved' | 'waiting' | 'rejected' | 'none'

const EXPORT_TOOL = 'exporter_rapport'

// The export of the report is the only approval there is (backend/agents/specialists/synthese.py)
function decisionOf(report: Report): Decision {
  if (report.reportAvailable) return 'approved'
  const asked = report.pending.filter((action) => action.tool === EXPORT_TOOL)
  if (asked.some((action) => action.status === 'en attente')) return 'waiting'
  return asked.some((action) => action.status === 'rejetée') ? 'rejected' : 'none'
}

export function PrintButton({ report }: { report: Report }) {
  const { t } = useT()
  const id = useId()
  const decision = decisionOf(report)
  return (
    <div className="bank-print">
      <button type="button" className="button" disabled={decision !== 'approved'} aria-describedby={id}
        onClick={() => window.print()}>
        {t.bank.print}
      </button>
      <p id={id} className="muted small">{decision === 'approved' ? t.bank.printHelp : t.bank.why[decision]}</p>
    </div>
  )
}

const two = (n: number) => String(n).padStart(2, '0')

// The name the browser proposes for the PDF is the title of the page
function fileTitle(prefix: string, name: string | undefined, day: Date): string {
  const document = name?.replace(/\.pdf$/i, '').replace(/[\\/:*?"<>|]+/g, ' ').trim()
  return [prefix, document, `${day.getFullYear()}-${two(day.getMonth() + 1)}-${two(day.getDate())}`].filter(Boolean).join(' - ')
}

// The day of the print, and the title of the page while the print window is open
function usePrint(titleOn: (day: Date) => string): Date {
  const [day, setDay] = useState(() => new Date())
  useEffect(() => {
    let screenTitle: string | null = null
    const prepare = () => {
      const now = new Date()
      flushSync(() => setDay(now))
      screenTitle ??= document.title
      document.title = titleOn(now)
    }
    const restore = () => {
      if (screenTitle !== null) document.title = screenTitle
      screenTitle = null
    }
    window.addEventListener('beforeprint', prepare)
    window.addEventListener('afterprint', restore)
    return () => {
      restore()
      window.removeEventListener('beforeprint', prepare)
      window.removeEventListener('afterprint', restore)
    }
  }, [titleOn])
  return day
}

// Every page says what the document is worth; its content is there only once the report is approved
export function BankReport({ report }: { report: Report }) {
  const { t } = useT()
  const name = report.documents[0]?.name
  const titleOn = useCallback((day: Date) => fileTitle(t.bank.fileName, name, day), [t, name])
  const day = usePrint(titleOn)
  if (report.error) return null

  const decision = decisionOf(report)
  const documents = report.documents.map((file) => `${file.name} (${t.results.pages(file.pages)})`).join(', ')
  return createPortal(
    <article className="bank-report">
      {/* A table only for the paper: its head is printed again at the top of every page */}
      <table role="presentation" className="bank-report__pages">
        <thead>
          <tr>
            <td>
              <p className="bank-report__running">
                <strong>{t.bank.status[decision]}</strong>
                {report.incomplete && <strong>{t.results.partialTitle}</strong>}
                {/* The findings on invented internal data are not printed (Content): they are no reason to say it */}
                {report.fictitiousDocument && <strong>{t.bank.fictitious}</strong>}
                <span>{report.documents.map((file) => file.name).join(', ')}</span>
              </p>
            </td>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>
              <h1>{t.bank.title}</h1>
              {documents && <p>{t.bank.document(documents)}</p>}
              {report.savedNotice && <p lang="fr">{report.savedNotice}</p>}
              <p>{t.bank.printedOn(day.toLocaleDateString(t.locale))}</p>
              {decision === 'approved' ? <Content report={report} /> : <p><strong>{t.bank.empty}</strong></p>}
            </td>
          </tr>
        </tbody>
      </table>
    </article>,
    document.body,
  )
}

const INDICATORS = Object.keys(FR_INDICATORS)

// A finding may be about the year before (period n_minus_1): the table only has the last year
const ofYearBefore = (finding: ReportFinding) =>
  finding.inputs.length > 0 && finding.inputs.every((input) => input.period === 'n_minus_1')

function Content({ report }: { report: Report }) {
  const { t, lang } = useT()
  const all = [...report.findings.bad, ...report.findings.good]
  // The internal data of the company (customers, contracts) are not for the bank
  const shown = all.filter((finding) => !finding.fictitious)
  const figures = shown.filter((finding) => finding.figure && indicatorTexts(finding.indicatorId, lang) && !ofYearBefore(finding))
    .filter((finding, i, list) => list.findIndex((other) => other.indicatorId === finding.indicatorId) === i)
    .sort((a, b) => INDICATORS.indexOf(a.indicatorId ?? '') - INDICATORS.indexOf(b.indicatorId ?? ''))
  const sector = shown.filter((finding) => finding.agent === 'benchmark')
  const limits = report.limits.filter((limit) => limit !== report.fictitiousLimit)
  return (
    <>
      {t.app.contentNotice && <p>{t.app.contentNotice}</p>}

      {figures.length > 0 && <Figures findings={figures} />}

      <section>
        <h2>{t.results.synthesis}</h2>
        <Answer text={report.synthesis} plain />
      </section>

      {sector.length > 0 && (
        <section>
          <h2>{t.bank.sector}</h2>
          <ul lang="fr">
            {sector.map((finding) => (
              <li key={finding.id}>
                {finding.figure?.kind === 'text' && <strong>{formatFigure(finding.figure, lang)}. </strong>}
                {finding.text}
                <small>{finding.sources.filter((source) => source.type === 'external' || source.type === 'text')
                  .map((source) => sourceLine(source, lang)).join(' ; ')}</small>
              </li>
            ))}
          </ul>
        </section>
      )}

      {limits.length > 0 && (
        <section>
          <h2>{t.report.limitsTitle}</h2>
          <ul lang="fr">{limits.map((limit, i) => <li key={i}>{limit}</li>)}</ul>
        </section>
      )}
      <p className="bank-report__method">
        {[shown.length < all.length && t.bank.leftOut, figures.length > 0 && t.bank.methodFigures, t.bank.method]
          .filter(Boolean).join(' ')}
      </p>
    </>
  )
}

// One line per indicator, in the order of the income statement and of the balance sheet, with the pages to open:
// « bilan.pdf, p. 1, p. 2 »
function Figures({ findings }: { findings: ReportFinding[] }) {
  const { t, lang } = useT()
  const pagesOf = (finding: ReportFinding) => [...new Set(finding.sources.flatMap((source) =>
    source.type === 'balance_sheet' ? [source.document, t.report.source.page(source.page)]
      : source.type === 'text' ? [source.text] : []))].join(', ')
  return (
    <section>
      <h2>{t.bank.figures}</h2>
      <table className="bank-report__figures">
        <thead>
          <tr>
            <th scope="col">{t.bank.columns.name}</th>
            <th scope="col">{t.bank.columns.value}</th>
            <th scope="col">{t.bank.columns.source}</th>
          </tr>
        </thead>
        <tbody>
          {findings.map((finding) => (
            <tr key={finding.id}>
              <th scope="row">{indicatorTexts(finding.indicatorId, lang)?.label}</th>
              <td>{finding.figure && formatFigure(finding.figure, lang)}</td>
              <td lang="fr">{pagesOf(finding)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}
