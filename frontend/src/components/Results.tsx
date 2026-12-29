import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { analysisError } from '../errors'
import { headline } from '../format'
import type { Dictionary } from '../i18n/dictionary'
import { useT } from '../i18n/useT'
import { KIND_TYPE, findingCount } from '../report/model'
import type { Report } from '../report/model'
import { TAB_ORDER, isKind, tabId } from '../report/tabs'
import type { TabId } from '../report/tabs'
import type { AnyResult, FindingType, View } from '../types'
import { BankReport } from './BankReport'
import { Limits } from './Limits'
import { ReportTabs } from './ReportTabs'
import { Simulation } from './Simulation'
import { Trace } from './Trace'

const QUOTA_WAIT_SECONDS = 60

function sourceLabel(view: View, report: Report, t: Dictionary): string {
  const names = report.documents.map((d) => `${d.name} (${t.results.pages(d.pages)})`)
  if (names.length > 0) return names.join(', ')
  if (view.document) return view.document.name
  return report.saved ? t.results.savedNoDocument : t.results.noDocument
}

// « Analyse enregistrée le … : … » (server text, French): the band already says « Saved analysis »,
// keep the rest
function savedDetail(notice: string | null, t: Dictionary): { text: string; fromServer: boolean } {
  const fallback = { text: t.results.savedFallback, fromServer: false }
  if (!notice) return fallback
  const detail = notice.replace(/^Analyse enregistrée\s+/, '').replace(/\.\s*$/, '')
  return detail ? { text: detail, fromServer: true } : fallback
}

function counts(report: Report): Record<FindingType, number> {
  return {
    mauvais: report.findings.bad.length,
    bon: report.findings.good.length,
    action: report.findings.action.length,
  }
}

// --- Band: what the analysis is, its counts, the way to each tab -------------------------------

interface HeroProps {
  view: View
  report: Report
  onTab: (tab: TabId) => void
}

export function ResultsHero({ view, report, onTab }: HeroProps) {
  const { t } = useT()
  const error = report.error
  const count = findingCount(report)
  const title = error ? analysisError(error.code, error.message, t).title : headline(counts(report), t)
  const saved = savedDetail(report.savedNotice, t)
  // A count of the band opens its tab and puts the focus on it, as the tab list would
  const open = (tab: TabId) => {
    onTab(tab)
    document.getElementById(tabId(tab))?.focus()
  }
  return (
    <div className="hero">
      <p className="hero__meta">
        {report.saved && (
          <span>
            <strong>{t.results.savedTitle}</strong>{' '}
            <span lang={saved.fromServer ? 'fr' : undefined}>{saved.text}</span>. {t.results.savedTail}
          </span>
        )}
        <span>
          {t.results.analysedDocument} <strong>{sourceLabel(view, report, t)}</strong>
        </span>
      </p>
      <h1 className="hero__title">{title}</h1>
      {error && count > 0 && (
        <p className="hero__lead">{t.results.beforeStop} {headline(counts(report), t).toLowerCase()}</p>
      )}
      {(!error || count > 0) && (
        <ul className="toc" aria-label={t.results.tocLabel}>
          {TAB_ORDER.map((tab) => isKind(tab) && (
            <li key={tab}>
              <button type="button" className={`toc__link toc__link--${KIND_TYPE[tab]}`} onClick={() => open(tab)}>
                <b>{report.findings[tab].length}</b> {t.report.tab[tab]}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

// --- Alerts: first lines of the note, so they are seen without scrolling -----------------------

function Countdown({ seconds, children }: { seconds: number; children: (left: number) => ReactNode }) {
  const [left, setLeft] = useState(seconds)
  useEffect(() => {
    if (left <= 0) return
    const timer = window.setTimeout(() => setLeft((s) => s - 1), 1000)
    return () => window.clearTimeout(timer)
  }, [left])
  return <>{children(left)}</>
}

interface ErrorPanelProps {
  code: string
  message: string
  canRetry: boolean
  onRetry: () => void
  onPickSaved: () => void
}

// One panel per error code (errors.ts): a readable title, what happened, what to do
function ErrorPanel({ code, message, canRetry, onRetry, onPickSaved }: ErrorPanelProps) {
  const { t } = useT()
  const text = analysisError(code, message, t)
  const warning = text.retry === 'countdown'
  const retryButton = (left: number) => (
    <>
      <button type="button" className="button button--primary" disabled={left > 0 || !canRetry} onClick={onRetry}>
        {left > 0 ? t.results.retryIn(left) : t.results.retry}
      </button>
      {!canRetry && left <= 0 && <span className="muted small">{t.results.dropAgain}</span>}
    </>
  )
  return (
    <div className={`notice ${warning ? 'notice--warning' : 'notice--error'}`} role="alert">
      <h2 className="notice__title">{text.title}</h2>
      <p lang={text.fromServer ? 'fr' : undefined}>{text.message}</p>
      {text.help && <p>{text.help}</p>}
      {(text.retry !== 'none' || text.offerSaved) && (
        <div className="notice__actions">
          {text.retry === 'countdown' && <Countdown seconds={QUOTA_WAIT_SECONDS}>{retryButton}</Countdown>}
          {text.retry === 'now' && retryButton(0)}
          {text.offerSaved && (
            <button type="button" className="button" onClick={onPickSaved}>
              {t.results.openSaved}
            </button>
          )}
        </div>
      )}
    </div>
  )
}

interface AlertProps {
  view: View
  report: Report
  canRetry: boolean
  onRetry: () => void
  onPickSaved: () => void
}

// Tool errors the agents got past are not alerts: they stay in « Technical details ».
export function ResultsAlerts({ view, report, canRetry, onRetry, onPickSaved }: AlertProps) {
  const { t } = useT()
  const error = report.error
  return (
    <>
      {error && (
        <ErrorPanel key={view.elapsed_s} code={error.code} message={error.message} canRetry={canRetry}
          onRetry={onRetry} onPickSaved={onPickSaved} />
      )}
      {!error && report.incomplete && (
        <div className="notice notice--warning" role="status">
          <p className="notice__title">{t.results.partialTitle}</p>
          <p>{t.results.partialText}</p>
        </div>
      )}
    </>
  )
}

// --- Body: the tabs, the limits, the trace -----------------------------------------------------

// « Technical details » only with ?debug=1 in the address (support, technical demo).
// Without it nothing is rendered: no block, no empty space, no mention.
function debugMode(): boolean {
  return new URLSearchParams(window.location.search).get('debug') === '1'
}

interface ResultsProps {
  report: Report
  // The result as received: the trace reads its own fields (same in v1 and v2)
  result: AnyResult
  tab: TabId
  onTab: (tab: TabId) => void
}

export function Results({ report, result, tab, onTab }: ResultsProps) {
  // Stopped before any finding: the error panel above says it all
  const showTabs = !report.error || findingCount(report) > 0
  return (
    <>
      {showTabs && <ReportTabs report={report} tab={tab} onTab={onTab} />}
      {/* The key: loading another analysis replaces the report without unmounting it, and the simulation of the previous
          company must not stay */}
      {!report.error && <Simulation key={`${report.saved} ${report.synthesis}`} />}
      <Limits limits={report.limits} />
      <BankReport report={report} />
      {debugMode() && <Trace result={result} />}
    </>
  )
}
