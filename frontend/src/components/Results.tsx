import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { analysisError } from '../errors'
import { headline, inReadingOrder, sectionId } from '../format'
import { SECTION_TITLE } from '../labels'
import type { Result, View } from '../types'
import { Answer } from './Answer'
import { Findings } from './Findings'
import { Trace } from './Trace'

const QUOTA_WAIT_SECONDS = 60

function sourceLabel(view: View, result: Result): string {
  const names = result.documents.map((d) => `${d.name} (${d.pages} page${d.pages > 1 ? 's' : ''})`)
  if (names.length > 0) return names.join(', ')
  if (view.document) return view.document.name
  return result.saved ? 'analyse enregistrée, sans document joint' : 'aucun document'
}

// « Analyse enregistrée le … : … »: the band already says « Analyse enregistrée », keep the rest
function savedDetail(notice: string | null): string {
  const fallback = 'résultat rechargé, ce n’est pas une nouvelle analyse'
  if (!notice) return fallback
  return notice.replace(/^Analyse enregistrée\s+/, '').replace(/\.\s*$/, '') || fallback
}

function findingCount(result: Result): number {
  return result.groups.reduce((total, group) => total + group.findings.length, 0)
}

// --- Band: what the analysis is, its counts, the way to each section ---------------------------

interface HeroProps {
  view: View
  result: Result
}

export function ResultsHero({ view, result }: HeroProps) {
  const error = result.error
  const count = findingCount(result)
  const title = error ? analysisError(error.code, error.message).title : headline(result.groups)
  return (
    <div className="hero">
      <p className="hero__meta">
        {result.saved && (
          <span>
            <strong>Analyse enregistrée</strong> {savedDetail(result.saved_notice)}. Résultat rechargé tel quel.
          </span>
        )}
        <span>
          Document analysé : <strong>{sourceLabel(view, result)}</strong>
        </span>
      </p>
      <h1 className="hero__title">{title}</h1>
      {error && count > 0 && <p className="hero__lead">Avant l’arrêt : {headline(result.groups).toLowerCase()}</p>}
      {(!error || count > 0) && (
        <ul className="toc" aria-label="Aller à une section">
          {inReadingOrder(result.groups).map((group) => (
            <li key={group.type}>
              <a href={`#${sectionId(group.type)}`} className={`toc__link toc__link--${group.type}`}>
                <b>{group.findings.length}</b> {SECTION_TITLE[group.type]}
              </a>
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
  const text = analysisError(code, message)
  const warning = text.retry === 'countdown'
  const retryButton = (left: number) => (
    <>
      <button type="button" className="button button--primary" disabled={left > 0 || !canRetry} onClick={onRetry}>
        {left > 0 ? `Relancer possible dans ${left} s` : 'Relancer l’analyse'}
      </button>
      {!canRetry && left <= 0 && <span className="muted small">Redéposez le PDF pour relancer.</span>}
    </>
  )
  return (
    <div className={`notice ${warning ? 'notice--warning' : 'notice--error'}`} role="alert">
      <h2 className="notice__title">{text.title}</h2>
      <p>{text.message}</p>
      {text.help && <p>{text.help}</p>}
      {(text.retry !== 'none' || text.offerSaved) && (
        <div className="notice__actions">
          {text.retry === 'countdown' && <Countdown seconds={QUOTA_WAIT_SECONDS}>{retryButton}</Countdown>}
          {text.retry === 'now' && retryButton(0)}
          {text.offerSaved && (
            <button type="button" className="button" onClick={onPickSaved}>
              Ouvrir une analyse enregistrée
            </button>
          )}
        </div>
      )}
    </div>
  )
}

interface AlertProps {
  view: View
  result: Result
  canRetry: boolean
  onRetry: () => void
  onPickSaved: () => void
}

// Tool errors the agents got past are not alerts: they stay in « Détails techniques ».
export function ResultsAlerts({ view, result, canRetry, onRetry, onPickSaved }: AlertProps) {
  const error = result.error
  return (
    <>
      {error && (
        <ErrorPanel key={view.elapsed_s} code={error.code} message={error.message} canRetry={canRetry}
          onRetry={onRetry} onPickSaved={onPickSaved} />
      )}
      {!error && result.incomplete && (
        <div className="notice notice--warning" role="status">
          <p className="notice__title">Analyse partielle</p>
          <p>
            Une partie de l’analyse n’a pas pu aller au bout. Les constats affichés restent sourcés ;
            d’autres peuvent manquer. Vous pouvez relancer l’analyse.
          </p>
        </div>
      )}
    </>
  )
}

// --- Body: the three sections, the synthesis, the trace ---------------------------------------

// « Détails techniques » only with ?debug=1 in the address (support, technical demo).
// Without it nothing is rendered: no block, no empty space, no mention.
function debugMode(): boolean {
  return new URLSearchParams(window.location.search).get('debug') === '1'
}

export function Results({ result }: { result: Result }) {
  const error = result.error
  const count = findingCount(result)
  return (
    <>
      {(!error || count > 0) && <Findings groups={result.groups} />}

      {/* On error the answer is the error message itself, already shown above */}
      {!error && (
        <section className="synthesis" aria-labelledby="synthesis-title">
          <h2 id="synthesis-title" className="section-title">Synthèse et limites</h2>
          <Answer text={result.answer} />
        </section>
      )}

      {debugMode() && <Trace result={result} />}
    </>
  )
}
