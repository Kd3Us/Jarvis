import { useEffect, useState } from 'react'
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

// « Analyse enregistrée le … : … » under the « Analyse enregistrée » title: say it once
function savedDetail(notice: string | null): string {
  const fallback = 'Résultat rechargé, ce n’est pas une nouvelle analyse.'
  if (!notice) return fallback
  const rest = notice.replace(/^Analyse enregistrée\s+/, '')
  return rest ? rest[0].toUpperCase() + rest.slice(1) : fallback
}

function QuotaPanel({ message, canRetry, onRetry }: { message: string; canRetry: boolean; onRetry: () => void }) {
  const [left, setLeft] = useState(QUOTA_WAIT_SECONDS)
  useEffect(() => {
    if (left <= 0) return
    const timer = window.setTimeout(() => setLeft((s) => s - 1), 1000)
    return () => window.clearTimeout(timer)
  }, [left])
  return (
    <div className="notice notice--quota" role="alert">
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

interface Props {
  view: View
  result: Result
  canRetry: boolean
  onRetry: () => void
}

export function Results({ view, result, canRetry, onRetry }: Props) {
  const error = result.error
  const findingCount = result.groups.reduce((total, group) => total + group.findings.length, 0)
  return (
    <article className="results" aria-labelledby="results-title">
      <header className="results__head">
        <h2 id="results-title" className="page-title">Résultats</h2>
        <p className="results__source">
          <span className="results__source-label">Document analysé</span>
          <span className="results__source-name">{sourceLabel(view, result)}</span>
        </p>
      </header>

      {result.saved && (
        <div className="notice notice--saved" role="note">
          <p className="notice__title">Analyse enregistrée</p>
          <p>{savedDetail(result.saved_notice)} Aucun appel au modèle.</p>
        </div>
      )}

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
          <p className="specimen__title">Spécimen : données fictives</p>
          <p>{result.fictitious_notice}</p>
          <p className="small">Les constats concernés portent le badge « Fictif ».</p>
        </div>
      )}

      {/* On error the answer is the error message itself, already shown above */}
      {!error && (
        <section className="block" aria-labelledby="answer-title">
          <h2 id="answer-title" className="block__title">Synthèse et limites</h2>
          <Answer text={result.answer} />
        </section>
      )}

      {(!error || findingCount > 0) && (
        <section className="block" aria-labelledby="findings-title">
          <h2 id="findings-title" className="block__title">
            {error ? 'Constats obtenus avant l’arrêt' : 'Constats'}
          </h2>
          <Findings groups={result.groups} />
        </section>
      )}

      {result.trace_problems.length > 0 && (
        <div className="notice notice--warning" role="status">
          <p className="notice__title">Erreurs dans la trace</p>
          <ul>
            {result.trace_problems.map((problem, i) => (
              <li key={i}>{problem}</li>
            ))}
          </ul>
        </div>
      )}
      <Trace result={result} />
    </article>
  )
}
