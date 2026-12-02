import { useEffect, useState, type ReactNode } from 'react'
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
  // The « Interroger Jarvis » button is placed here by the chat (a portal)
  aside: ReactNode
}

export function ResultsHero({ view, result, aside }: HeroProps) {
  const error = result.error
  const count = findingCount(result)
  const title = !error ? headline(result.groups)
    : error.code === 'RATE_LIMIT' ? 'Quota Groq atteint' : 'Analyse arrêtée'
  return (
    <div className="hero">
      <p className="hero__meta">
        {result.saved && (
          <span>
            <strong>Analyse enregistrée</strong> {savedDetail(result.saved_notice)}. Aucun appel au modèle.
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
      <div className="hero__aside">{aside}</div>
    </div>
  )
}

// --- Alerts: first lines of the note, so they are seen without scrolling -----------------------

function QuotaPanel({ message, canRetry, onRetry }: { message: string; canRetry: boolean; onRetry: () => void }) {
  const [left, setLeft] = useState(QUOTA_WAIT_SECONDS)
  useEffect(() => {
    if (left <= 0) return
    const timer = window.setTimeout(() => setLeft((s) => s - 1), 1000)
    return () => window.clearTimeout(timer)
  }, [left])
  return (
    <div className="notice notice--warning" role="alert">
      <h2 className="notice__title">Quota Groq atteint</h2>
      <p>{message}</p>
      <div className="notice__actions">
        <button type="button" className="button button--primary" disabled={left > 0 || !canRetry} onClick={onRetry}>
          {left > 0 ? `Relancer possible dans ${left} s` : "Relancer l'analyse"}
        </button>
        {!canRetry && left <= 0 && <span className="muted small">Redéposez le PDF pour relancer.</span>}
      </div>
    </div>
  )
}

interface AlertProps {
  view: View
  result: Result
  canRetry: boolean
  onRetry: () => void
}

export function ResultsAlerts({ view, result, canRetry, onRetry }: AlertProps) {
  const error = result.error
  return (
    <>
      {error && error.code === 'RATE_LIMIT' && (
        <QuotaPanel key={view.elapsed_s} message={error.message} canRetry={canRetry} onRetry={onRetry} />
      )}
      {error && error.code !== 'RATE_LIMIT' && (
        <div className="notice notice--error" role="alert">
          <h2 className="notice__title">Analyse arrêtée</h2>
          <p>{error.message}</p>
        </div>
      )}
      {!error && result.incomplete && (
        <div className="notice notice--warning" role="status">
          <p className="notice__title">Analyse incomplète</p>
          <p>Un agent n’a pas terminé. Les constats affichés restent sourcés.</p>
        </div>
      )}
      {result.fictitious_notice && (
        <div className="specimen" role="note">
          <p className="specimen__title">Données fictives</p>
          <div>
            <p>{result.fictitious_notice}</p>
            <p className="small">Les constats concernés portent le badge « Fictif ».</p>
          </div>
        </div>
      )}
      {result.trace_problems.length > 0 && (
        <div className="notice notice--warning" role="status">
          <p className="notice__title">Erreurs dans la trace</p>
          <ul>
            {result.trace_problems.map((problem, i) => (
              <li key={i}>{problem}</li>
            ))}
          </ul>
          <p className="small">Le détail est dans la trace des agents et des outils, en bas de la note.</p>
        </div>
      )}
    </>
  )
}

// --- Body: the three sections, the synthesis, the trace ---------------------------------------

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

      <Trace result={result} />
    </>
  )
}
